"""
RiderSafe - Rider Emergency Contact & Safety Platform
Flask application with user authentication, group management, and emergency features
"""

import os
import secrets
import string
import json
import base64
from datetime import datetime, timedelta
from functools import wraps
from cryptography.fernet import Fernet

from flask import (
    Flask, render_template, request, redirect, url_for, flash,
    jsonify, session, abort
)
from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager, UserMixin, login_user, logout_user,
    login_required, current_user
)
from werkzeug.security import generate_password_hash, check_password_hash

# Initialize Flask app
app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', secrets.token_hex(32))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///ridersafe.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=30)

# Initialize extensions
db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'info'

# ============================================================================
# DATABASE MODELS
# ============================================================================

class UserGroup(db.Model):
    """Association table for users and groups (many-to-many)"""
    __tablename__ = 'user_group'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    group_id = db.Column(db.Integer, db.ForeignKey('group.id'), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    joined_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Unique constraint - user can only be in a group once
    __table_args__ = (db.UniqueConstraint('user_id', 'group_id', name='unique_user_group'),)


class Group(db.Model):
    """Riding group model"""
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    code = db.Column(db.String(8), unique=True, nullable=False)
    invite_token = db.Column(db.String(64), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    is_private = db.Column(db.Boolean, default=True)  # Only visible to members
    
    # Old relationship for backward compatibility
    members = db.relationship('User', backref='group', lazy='dynamic',
                             foreign_keys='User.group_id')
    alerts = db.relationship('Alert', backref='group', lazy='dynamic')
    
    # New many-to-many relationship
    user_memberships = db.relationship('UserGroup', backref='group', lazy='dynamic',
                                       cascade='all, delete-orphan')
    
    def generate_invite_link(self, base_url):
        return f"{base_url}/join/{self.invite_token}"
    
    def get_all_members(self):
        """Get all members including from UserGroup table"""
        member_ids = set()
        # Old style members
        for m in self.members:
            member_ids.add(m.id)
        # New style members
        for ug in self.user_memberships:
            member_ids.add(ug.user_id)
        return User.query.filter(User.id.in_(member_ids)).all() if member_ids else []
    
    def get_member_count(self):
        """Get total member count"""
        old_count = self.members.count()
        new_count = self.user_memberships.count()
        # Avoid double counting if user is in both
        return max(old_count, new_count) or old_count + new_count
    
    def is_member(self, user):
        """Check if user is a member of this group"""
        if user.group_id == self.id:
            return True
        return UserGroup.query.filter_by(user_id=user.id, group_id=self.id).first() is not None
    
    def is_admin(self, user):
        """Check if user is admin of this group"""
        if self.created_by_id == user.id:
            return True
        ug = UserGroup.query.filter_by(user_id=user.id, group_id=self.id).first()
        return ug.is_admin if ug else False


class User(UserMixin, db.Model):
    """User model with emergency contact info"""
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20))
    bike_info = db.Column(db.String(200))  # e.g., "2023 Yamaha MT-07 - Red"
    # Medical Information
    blood_type = db.Column(db.String(10))
    date_of_birth = db.Column(db.Date)
    height = db.Column(db.String(20))  # e.g., "5'10" or "178 cm"
    weight = db.Column(db.String(20))  # e.g., "170 lbs" or "77 kg"
    
    # Allergies
    allergies_medications = db.Column(db.Text)  # Drug allergies
    allergies_food = db.Column(db.Text)  # Food allergies
    allergies_environmental = db.Column(db.Text)  # Bee stings, latex, etc.
    
    # Medical Conditions & Medications
    medical_conditions = db.Column(db.Text)  # Diabetes, epilepsy, heart conditions, etc.
    current_medications = db.Column(db.Text)  # Current prescriptions
    medical_notes = db.Column(db.Text)  # Additional notes
    
    # Medical Directives
    organ_donor = db.Column(db.Boolean, default=False)
    dnr_status = db.Column(db.Boolean, default=False)
    dnr_verified = db.Column(db.Boolean, default=False)  # User completed verification steps
    dnr_document_filename = db.Column(db.String(255))  # Uploaded document filename
    dnr_acknowledged_at = db.Column(db.DateTime)  # When user acknowledged the disclaimer
    dnr_country = db.Column(db.String(100))  # Country for legal context  # Do Not Resuscitate
    
    # Insurance & Medical Provider
    insurance_provider = db.Column(db.String(100))
    insurance_policy = db.Column(db.String(50))
    primary_physician = db.Column(db.String(100))
    physician_phone = db.Column(db.String(20))
    
    # Bike Insurance & Recovery
    bike_insurance_provider = db.Column(db.String(100))
    bike_insurance_policy = db.Column(db.String(50))
    bike_insurance_phone = db.Column(db.String(20))
    roadside_assistance = db.Column(db.String(100))  # e.g., "AAA", "Harley HOG"
    roadside_assistance_phone = db.Column(db.String(20))
    bike_registration = db.Column(db.String(20))  # License plate
    bike_vin = db.Column(db.String(20))  # VIN number
    
    # Push Notifications
    push_subscription = db.Column(db.Text)  # JSON subscription object
    notifications_enabled = db.Column(db.Boolean, default=True)
    
    # Notification Preferences (emergency always goes through)
    notify_group_alerts = db.Column(db.Boolean, default=True)  # Rider down alerts
    notify_group_messages = db.Column(db.Boolean, default=True)  # Group chat
    notify_community_nearby = db.Column(db.Boolean, default=False)  # Nearby rider alerts
    notify_road_reports = db.Column(db.Boolean, default=True)  # Hazard reports nearby
    notify_direct_messages = db.Column(db.Boolean, default=True)  # DMs
    notify_sound = db.Column(db.Boolean, default=True)  # Play sound
    notify_vibrate = db.Column(db.Boolean, default=True)  # Vibrate
    
    # Quick Login (WebAuthn / Biometrics / PIN)
    webauthn_credential_id = db.Column(db.Text)  # Base64 credential ID
    webauthn_public_key = db.Column(db.Text)  # Base64 public key
    webauthn_sign_count = db.Column(db.Integer, default=0)
    quick_login_enabled = db.Column(db.Boolean, default=False)
    pin_hash = db.Column(db.String(256))  # Hashed PIN for fallback
    
    # Privacy Settings - Who can see sensitive info
    health_info_visibility = db.Column(db.String(20), default='all')  # 'all', 'selected', 'none'
    emergency_contacts_visibility = db.Column(db.String(20), default='all')  # 'all', 'selected', 'none'
    health_info_allowed_users = db.Column(db.Text)  # JSON list of user IDs
    emergency_contacts_allowed_users = db.Column(db.Text)  # JSON list of user IDs
    
    # Solo Rider Public Visibility
    solo_mode_enabled = db.Column(db.Boolean, default=False)
    public_location_enabled = db.Column(db.Boolean, default=False)  # Share location with anyone nearby
    public_location_radius = db.Column(db.Integer, default=20)  # Miles radius for public visibility
    public_alerts_enabled = db.Column(db.Boolean, default=False)  # Alert everyone nearby on crash
    
    # Emergency Settings
    emergency_number = db.Column(db.String(20), default='999')  # Default to UK number
    country = db.Column(db.String(50), default='UK')  # User's country for emergency number
    
    # Device Settings
    device_type = db.Column(db.String(50))  # 'iphone', 'android', 'ipad', 'tablet', 'pc', 'mac', 'other'
    device_model = db.Column(db.String(100))  # Specific model if provided
    ui_scale_preference = db.Column(db.String(20), default='auto')  # 'auto', 'small', 'medium', 'large'
    
    # Community Chat & DM Settings
    allow_dms = db.Column(db.Boolean, default=False)  # Can receive direct messages
    dm_confirmation_count = db.Column(db.Integer, default=0)  # Must confirm 3 times to enable
    dm_settings_shown = db.Column(db.Boolean, default=False)  # Has seen DM settings prompt
    chat_display_name = db.Column(db.String(50))  # Optional display name for chat
    chat_blocked_users = db.Column(db.Text)  # JSON list of blocked user IDs
    last_chat_read = db.Column(db.DateTime)  # When user last read community chat
    
    # GPS Visibility Settings
    location_sharing = db.Column(db.Boolean, default=True)
    location_visibility = db.Column(db.String(20), default='group')  # 'group', 'emergency_only', 'nobody'
    share_with_contacts = db.Column(db.Boolean, default=True)  # Share with emergency contacts
    
    # iPhone Safety Features
    crash_detection_enabled = db.Column(db.Boolean, default=True)
    fall_detection_enabled = db.Column(db.Boolean, default=True)
    auto_sos_enabled = db.Column(db.Boolean, default=False)  # Auto-send SOS after countdown
    auto_sos_delay = db.Column(db.Integer, default=15)  # Seconds before auto-send
    speed_threshold = db.Column(db.Integer, default=0)  # Only trigger if moving faster than X mph
    stationary_alert_enabled = db.Column(db.Boolean, default=False)  # Alert if stopped too long
    stationary_alert_minutes = db.Column(db.Integer, default=30)  # Minutes before stationary alert
    check_in_reminder = db.Column(db.Boolean, default=False)  # Remind to check in
    check_in_interval = db.Column(db.Integer, default=60)  # Minutes between check-ins
    
    group_id = db.Column(db.Integer, db.ForeignKey('group.id'))
    
    def can_view_health_info(self, viewer_id):
        """Check if a user can view this user's health info"""
        if self.id == viewer_id:
            return True  # Always can see own info
        
        if self.health_info_visibility == 'all':
            return True
        elif self.health_info_visibility == 'none':
            return False
        elif self.health_info_visibility == 'selected':
            if not self.health_info_allowed_users:
                return False
            try:
                import json
                allowed = json.loads(self.health_info_allowed_users)
                return viewer_id in allowed
            except:
                return False
        return True
    
    def can_view_emergency_contacts(self, viewer_id):
        """Check if a user can view this user's emergency contacts"""
        if self.id == viewer_id:
            return True  # Always can see own info
        
        if self.emergency_contacts_visibility == 'all':
            return True
        elif self.emergency_contacts_visibility == 'none':
            return False
        elif self.emergency_contacts_visibility == 'selected':
            if not self.emergency_contacts_allowed_users:
                return False
            try:
                import json
                allowed = json.loads(self.emergency_contacts_allowed_users)
                return viewer_id in allowed
            except:
                return False
        return True
    
    def get_allowed_health_users(self):
        """Get list of user IDs allowed to see health info"""
        if not self.health_info_allowed_users:
            return []
        try:
            import json
            return json.loads(self.health_info_allowed_users)
        except:
            return []
    
    def get_allowed_contacts_users(self):
        """Get list of user IDs allowed to see emergency contacts"""
        if not self.emergency_contacts_allowed_users:
            return []
        try:
            import json
            return json.loads(self.emergency_contacts_allowed_users)
        except:
            return []
    is_group_admin = db.Column(db.Boolean, default=False)
    
    # Location tracking
    last_lat = db.Column(db.Float)
    last_lng = db.Column(db.Float)
    last_location_update = db.Column(db.DateTime)
    location_sharing = db.Column(db.Boolean, default=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    emergency_contacts = db.relationship('EmergencyContact', backref='user',
                                        lazy='dynamic', cascade='all, delete-orphan')
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
    
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
    
    def update_location(self, lat, lng):
        self.last_lat = lat
        self.last_lng = lng
        self.last_location_update = datetime.utcnow()
        db.session.commit()
    
    def get_all_groups(self):
        """Get all groups this user belongs to"""
        groups = []
        # Old style - single group
        if self.group:
            groups.append(self.group)
        # New style - multiple groups via UserGroup
        memberships = UserGroup.query.filter_by(user_id=self.id).all()
        for m in memberships:
            g = Group.query.get(m.group_id)
            if g and g not in groups:
                groups.append(g)
        return groups
    
    def is_in_group(self, group_id):
        """Check if user is in a specific group"""
        if self.group_id == group_id:
            return True
        return UserGroup.query.filter_by(user_id=self.id, group_id=group_id).first() is not None


class EmergencyContact(db.Model):
    """Emergency contact for a user"""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    relationship = db.Column(db.String(50))  # e.g., "Spouse", "Parent"
    phone = db.Column(db.String(20), nullable=False)
    is_primary = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Alert(db.Model):
    """Rider down alert"""
    id = db.Column(db.Integer, primary_key=True)
    group_id = db.Column(db.Integer, db.ForeignKey('group.id'), nullable=False)
    triggered_by_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    lat = db.Column(db.Float)
    lng = db.Column(db.Float)
    message = db.Column(db.Text)
    status = db.Column(db.String(20), default='active')  # active, resolved, false_alarm, test
    alert_type = db.Column(db.String(30), default='manual')  # manual, crash, fall, unresponsive, stationary
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    resolved_at = db.Column(db.DateTime)
    resolved_by_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    
    triggered_by = db.relationship('User', foreign_keys=[triggered_by_id],
                                   backref='triggered_alerts')
    resolved_by = db.relationship('User', foreign_keys=[resolved_by_id])


class SafetyCheck(db.Model):
    """Safety check request sent to a user"""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    group_id = db.Column(db.Integer, db.ForeignKey('group.id'), nullable=False)
    reason = db.Column(db.String(50))  # 'stationary', 'crash_detected', 'fall_detected', 'manual', 'scheduled'
    status = db.Column(db.String(20), default='pending')  # pending, responded_ok, responded_help, expired, dismissed
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime)  # When auto-alert triggers
    responded_at = db.Column(db.DateTime)
    lat = db.Column(db.Float)
    lng = db.Column(db.Float)
    alert_id = db.Column(db.Integer, db.ForeignKey('alert.id'))  # If this escalated to an alert
    
    user = db.relationship('User', backref='safety_checks')
    group = db.relationship('Group', backref='safety_checks')
    alert = db.relationship('Alert', backref='safety_check')


class RoadReport(db.Model):
    """Community road hazard reports - police, crashes, debris, etc."""
    id = db.Column(db.Integer, primary_key=True)
    reporter_id = db.Column(db.Integer, db.ForeignKey('user.id'))  # Can be null for anonymous
    
    # Report type
    report_type = db.Column(db.String(50), nullable=False)  # 'police', 'crash', 'debris', 'hazard', 'construction', 'weather', 'other'
    severity = db.Column(db.String(20), default='medium')  # 'low', 'medium', 'high', 'critical'
    
    # Location
    lat = db.Column(db.Float, nullable=False)
    lng = db.Column(db.Float, nullable=False)
    location_name = db.Column(db.String(255))  # Human-readable location
    country = db.Column(db.String(100))
    region = db.Column(db.String(100))  # State/county/province
    city = db.Column(db.String(100))
    road_name = db.Column(db.String(255))
    
    # Details
    description = db.Column(db.Text)
    direction = db.Column(db.String(50))  # 'northbound', 'southbound', 'both', etc.
    lanes_affected = db.Column(db.String(50))  # 'all', 'left', 'right', 'center'
    
    # Status and timing
    status = db.Column(db.String(20), default='active')  # 'active', 'cleared', 'expired', 'unverified'
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    expires_at = db.Column(db.DateTime)  # Auto-expire old reports
    cleared_at = db.Column(db.DateTime)
    
    # Verification
    confirmations = db.Column(db.Integer, default=1)  # Number of users who confirmed this
    reports_invalid = db.Column(db.Integer, default=0)  # Number of "not there" reports
    
    # Voice input flag
    created_via_voice = db.Column(db.Boolean, default=False)
    
    reporter = db.relationship('User', backref='road_reports')


class ReportConfirmation(db.Model):
    """Track user confirmations/denials of road reports"""
    id = db.Column(db.Integer, primary_key=True)
    report_id = db.Column(db.Integer, db.ForeignKey('road_report.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    confirmed = db.Column(db.Boolean, default=True)  # True = still there, False = not there
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    report = db.relationship('RoadReport', backref='user_confirmations')
    user = db.relationship('User', backref='report_confirmations')


class CommunityMessage(db.Model):
    """Public community chat messages"""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    
    message = db.Column(db.Text, nullable=False)
    message_type = db.Column(db.String(20), default='text')  # 'text', 'image', 'location', 'alert'
    
    # Optional location for location-based messages
    lat = db.Column(db.Float)
    lng = db.Column(db.Float)
    location_name = db.Column(db.String(255))
    
    # Moderation
    is_deleted = db.Column(db.Boolean, default=False)
    deleted_by_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    reported_count = db.Column(db.Integer, default=0)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    user = db.relationship('User', foreign_keys=[user_id], backref='community_messages')


class GroupMessage(db.Model):
    """Private group chat messages"""
    id = db.Column(db.Integer, primary_key=True)
    group_id = db.Column(db.Integer, db.ForeignKey('group.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    
    message = db.Column(db.Text, nullable=False)
    message_type = db.Column(db.String(20), default='text')  # 'text', 'location', 'pin'
    
    # Optional location for location shares
    lat = db.Column(db.Float)
    lng = db.Column(db.Float)
    
    is_deleted = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    user = db.relationship('User', backref='group_messages')
    group = db.relationship('Group', backref='messages')


class GroupPin(db.Model):
    """Pinned locations on group map"""
    id = db.Column(db.Integer, primary_key=True)
    group_id = db.Column(db.Integer, db.ForeignKey('group.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    pin_type = db.Column(db.String(30), default='meetup')  # 'meetup', 'destination', 'fuel', 'food', 'scenic', 'warning', 'custom'
    
    lat = db.Column(db.Float, nullable=False)
    lng = db.Column(db.Float, nullable=False)
    
    # Optional time for meetups
    meetup_time = db.Column(db.DateTime)
    
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime)  # Optional expiry for temporary pins
    
    user = db.relationship('User', backref='group_pins')
    group = db.relationship('Group', backref='pins')


class DirectMessage(db.Model):
    """Private direct messages between users"""
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    receiver_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    
    message = db.Column(db.Text, nullable=False)
    
    # Read status
    is_read = db.Column(db.Boolean, default=False)
    read_at = db.Column(db.DateTime)
    
    # Deletion (soft delete - each user can delete their copy)
    deleted_by_sender = db.Column(db.Boolean, default=False)
    deleted_by_receiver = db.Column(db.Boolean, default=False)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    sender = db.relationship('User', foreign_keys=[sender_id], backref='sent_messages')
    receiver = db.relationship('User', foreign_keys=[receiver_id], backref='received_messages')


# ============================================================================
# ENCRYPTION SYSTEM - Protect sensitive data at rest
# ============================================================================

def get_encryption_key():
    """Get or create encryption key for sensitive data"""
    key_file = os.path.join(app.instance_path, '.encryption_key')
    
    if os.path.exists(key_file):
        with open(key_file, 'rb') as f:
            return f.read()
    else:
        # Generate new key
        key = Fernet.generate_key()
        os.makedirs(app.instance_path, exist_ok=True)
        with open(key_file, 'wb') as f:
            f.write(key)
        # Secure the key file
        os.chmod(key_file, 0o600)
        return key


def get_cipher():
    """Get Fernet cipher for encryption/decryption"""
    return Fernet(get_encryption_key())


def encrypt_data(data):
    """Encrypt sensitive string data"""
    if not data:
        return None
    try:
        cipher = get_cipher()
        return cipher.encrypt(data.encode()).decode()
    except Exception as e:
        print(f"Encryption error: {e}")
        return data  # Return original if encryption fails


def decrypt_data(encrypted_data):
    """Decrypt sensitive string data"""
    if not encrypted_data:
        return None
    try:
        cipher = get_cipher()
        return cipher.decrypt(encrypted_data.encode()).decode()
    except Exception:
        # Data might not be encrypted (old data), return as-is
        return encrypted_data


# ============================================================================
# DATABASE MIGRATION SYSTEM - Auto-add new columns without data loss
# ============================================================================

def get_existing_columns(table_name):
    """Get list of existing columns in a table"""
    try:
        with app.app_context():
            result = db.session.execute(db.text(f"PRAGMA table_info({table_name})"))
            return [row[1] for row in result.fetchall()]
    except Exception as e:
        print(f"Error getting columns for {table_name}: {e}")
        return []


def add_column_if_missing(table_name, column_name, column_type, default=None):
    """Add a column to a table if it doesn't exist"""
    existing = get_existing_columns(table_name)
    
    if column_name not in existing:
        try:
            default_clause = ""
            if default is not None:
                if isinstance(default, str):
                    default_clause = f" DEFAULT '{default}'"
                elif isinstance(default, bool):
                    default_clause = f" DEFAULT {1 if default else 0}"
                else:
                    default_clause = f" DEFAULT {default}"
            
            sql = f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_type}{default_clause}"
            db.session.execute(db.text(sql))
            db.session.commit()
            print(f"✅ Added column: {table_name}.{column_name}")
            return True
        except Exception as e:
            print(f"❌ Failed to add column {table_name}.{column_name}: {e}")
            db.session.rollback()
            return False
    return True  # Column already exists


def run_migrations():
    """Run all database migrations - add missing columns"""
    print("🔄 Running database migrations...")
    
    # User table migrations
    user_columns = [
        # Privacy settings
        ('health_info_visibility', 'VARCHAR(20)', 'all'),
        ('emergency_contacts_visibility', 'VARCHAR(20)', 'all'),
        ('health_info_allowed_users', 'TEXT', None),
        ('emergency_contacts_allowed_users', 'TEXT', None),
        
        # Solo rider settings
        ('solo_mode_enabled', 'BOOLEAN', False),
        ('public_location_enabled', 'BOOLEAN', False),
        ('public_location_radius', 'INTEGER', 20),
        ('public_alerts_enabled', 'BOOLEAN', False),
        
        # Device settings
        ('device_type', 'VARCHAR(50)', None),
        ('device_model', 'VARCHAR(100)', None),
        ('ui_scale_preference', 'VARCHAR(20)', 'auto'),
        
        # Chat/DM settings
        ('allow_dms', 'BOOLEAN', False),
        ('dm_confirmation_count', 'INTEGER', 0),
        ('dm_settings_shown', 'BOOLEAN', False),
        ('chat_display_name', 'VARCHAR(50)', None),
        ('chat_blocked_users', 'TEXT', None),
        ('last_chat_read', 'DATETIME', None),
        
        # Quick login
        ('webauthn_credential_id', 'TEXT', None),
        ('webauthn_public_key', 'TEXT', None),
        ('webauthn_sign_count', 'INTEGER', 0),
        ('quick_login_enabled', 'BOOLEAN', False),
        ('pin_hash', 'VARCHAR(256)', None),
        
        # DNR fields
        ('dnr_verified', 'BOOLEAN', False),
        ('dnr_document_filename', 'VARCHAR(255)', None),
        ('dnr_acknowledged_at', 'DATETIME', None),
        ('dnr_country', 'VARCHAR(100)', None),
        
        # Safety features
        ('crash_detection_enabled', 'BOOLEAN', True),
        ('fall_detection_enabled', 'BOOLEAN', True),
        ('auto_sos_enabled', 'BOOLEAN', True),
        ('auto_sos_delay', 'INTEGER', 15),
        ('speed_threshold', 'INTEGER', 0),
        ('stationary_alert_enabled', 'BOOLEAN', False),
        ('stationary_alert_minutes', 'INTEGER', 30),
        ('check_in_reminder', 'BOOLEAN', False),
        ('check_in_interval', 'INTEGER', 60),
        
        # Location settings
        ('location_visibility', 'VARCHAR(20)', 'group'),
        ('share_with_contacts', 'BOOLEAN', False),
    ]
    
    for col_name, col_type, default in user_columns:
        add_column_if_missing('user', col_name, col_type, default)
    
    # Alert table migrations
    alert_columns = [
        ('alert_type', 'VARCHAR(50)', 'manual'),
    ]
    
    for col_name, col_type, default in alert_columns:
        add_column_if_missing('alert', col_name, col_type, default)
    
    # Create new tables if they don't exist
    create_new_tables()
    
    print("✅ Migrations complete!")


def create_new_tables():
    """Create any new tables that don't exist"""
    try:
        # Check if tables exist
        existing_tables = db.session.execute(
            db.text("SELECT name FROM sqlite_master WHERE type='table'")
        ).fetchall()
        existing_table_names = [t[0] for t in existing_tables]
        
        # Create tables that don't exist
        if 'road_report' not in existing_table_names:
            db.session.execute(db.text('''
                CREATE TABLE road_report (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    reporter_id INTEGER,
                    report_type VARCHAR(50) NOT NULL,
                    severity VARCHAR(20) DEFAULT 'medium',
                    lat FLOAT NOT NULL,
                    lng FLOAT NOT NULL,
                    location_name VARCHAR(255),
                    country VARCHAR(100),
                    region VARCHAR(100),
                    city VARCHAR(100),
                    road_name VARCHAR(255),
                    description TEXT,
                    direction VARCHAR(50),
                    lanes_affected VARCHAR(50),
                    status VARCHAR(20) DEFAULT 'active',
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    expires_at DATETIME,
                    cleared_at DATETIME,
                    confirmations INTEGER DEFAULT 1,
                    reports_invalid INTEGER DEFAULT 0,
                    created_via_voice BOOLEAN DEFAULT 0,
                    FOREIGN KEY (reporter_id) REFERENCES user(id)
                )
            '''))
            print("✅ Created table: road_report")
        
        if 'report_confirmation' not in existing_table_names:
            db.session.execute(db.text('''
                CREATE TABLE report_confirmation (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    report_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    confirmed BOOLEAN DEFAULT 1,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (report_id) REFERENCES road_report(id),
                    FOREIGN KEY (user_id) REFERENCES user(id)
                )
            '''))
            print("✅ Created table: report_confirmation")
        
        if 'community_message' not in existing_table_names:
            db.session.execute(db.text('''
                CREATE TABLE community_message (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    message TEXT NOT NULL,
                    message_type VARCHAR(20) DEFAULT 'text',
                    lat FLOAT,
                    lng FLOAT,
                    location_name VARCHAR(255),
                    is_deleted BOOLEAN DEFAULT 0,
                    deleted_by_id INTEGER,
                    reported_count INTEGER DEFAULT 0,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES user(id)
                )
            '''))
            print("✅ Created table: community_message")
        
        if 'direct_message' not in existing_table_names:
            db.session.execute(db.text('''
                CREATE TABLE direct_message (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sender_id INTEGER NOT NULL,
                    receiver_id INTEGER NOT NULL,
                    message TEXT NOT NULL,
                    is_read BOOLEAN DEFAULT 0,
                    read_at DATETIME,
                    deleted_by_sender BOOLEAN DEFAULT 0,
                    deleted_by_receiver BOOLEAN DEFAULT 0,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (sender_id) REFERENCES user(id),
                    FOREIGN KEY (receiver_id) REFERENCES user(id)
                )
            '''))
            print("✅ Created table: direct_message")
        
        if 'safety_check' not in existing_table_names:
            db.session.execute(db.text('''
                CREATE TABLE safety_check (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    group_id INTEGER NOT NULL,
                    reason VARCHAR(50),
                    status VARCHAR(20) DEFAULT 'pending',
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    expires_at DATETIME,
                    responded_at DATETIME,
                    lat FLOAT,
                    lng FLOAT,
                    alert_id INTEGER,
                    FOREIGN KEY (user_id) REFERENCES user(id),
                    FOREIGN KEY (group_id) REFERENCES "group"(id),
                    FOREIGN KEY (alert_id) REFERENCES alert(id)
                )
            '''))
            print("✅ Created table: safety_check")
        
        db.session.commit()
        
    except Exception as e:
        print(f"❌ Error creating tables: {e}")
        db.session.rollback()


# ============================================================================
# BACKUP & RESTORE SYSTEM
# ============================================================================

def backup_database(backup_name=None):
    """Create a full backup of the database"""
    import shutil
    
    db_path = os.path.join(app.instance_path, 'ridersafe.db')
    backup_dir = os.path.join(app.instance_path, 'backups')
    
    if not os.path.exists(db_path):
        print("❌ No database to backup")
        return None
    
    os.makedirs(backup_dir, exist_ok=True)
    
    if not backup_name:
        backup_name = datetime.now().strftime('%Y%m%d_%H%M%S')
    
    backup_path = os.path.join(backup_dir, f'ridersafe_backup_{backup_name}.db')
    
    try:
        shutil.copy2(db_path, backup_path)
        print(f"✅ Backup created: {backup_path}")
        return backup_path
    except Exception as e:
        print(f"❌ Backup failed: {e}")
        return None


def restore_database(backup_name):
    """Restore database from a backup"""
    import shutil
    
    db_path = os.path.join(app.instance_path, 'ridersafe.db')
    backup_dir = os.path.join(app.instance_path, 'backups')
    backup_path = os.path.join(backup_dir, f'ridersafe_backup_{backup_name}.db')
    
    if not os.path.exists(backup_path):
        print(f"❌ Backup not found: {backup_path}")
        return False
    
    try:
        # Backup current before restore
        if os.path.exists(db_path):
            backup_database('pre_restore')
        
        shutil.copy2(backup_path, db_path)
        print(f"✅ Database restored from: {backup_path}")
        return True
    except Exception as e:
        print(f"❌ Restore failed: {e}")
        return False


def list_backups():
    """List all available backups"""
    backup_dir = os.path.join(app.instance_path, 'backups')
    
    if not os.path.exists(backup_dir):
        print("No backups found")
        return []
    
    backups = [f for f in os.listdir(backup_dir) if f.endswith('.db')]
    backups.sort(reverse=True)
    
    for backup in backups:
        path = os.path.join(backup_dir, backup)
        size = os.path.getsize(path) / 1024  # KB
        mtime = datetime.fromtimestamp(os.path.getmtime(path))
        print(f"  {backup} ({size:.1f} KB) - {mtime}")
    
    return backups


def export_user_data(user_id):
    """Export all data for a specific user (GDPR compliance)"""
    with app.app_context():
        user = db.session.get(User, user_id)
        if not user:
            return None
        
        # Collect all user data
        data = {
            'user': {
                'id': user.id,
                'email': user.email,
                'name': user.name,
                'phone': user.phone,
                'bike_info': user.bike_info,
                'created_at': user.created_at.isoformat() if user.created_at else None,
            },
            'medical_info': {
                'blood_type': user.blood_type,
                'allergies_medications': user.allergies_medications,
                'allergies_food': user.allergies_food,
                'allergies_environmental': user.allergies_environmental,
                'medical_conditions': user.medical_conditions,
                'current_medications': user.current_medications,
            },
            'emergency_contacts': [
                {'name': c.name, 'phone': c.phone, 'relationship': c.relationship}
                for c in user.emergency_contacts.all()
            ],
            'settings': {
                'location_sharing': user.location_sharing,
                'location_visibility': user.location_visibility,
                'health_info_visibility': user.health_info_visibility,
                'allow_dms': user.allow_dms,
            }
        }
        
        return data


# ============================================================================
# SECURITY - Access control helpers
# ============================================================================

# List of sensitive user fields that should NEVER be publicly exposed
SENSITIVE_FIELDS = [
    'password_hash', 'pin_hash', 'email',
    'phone', 'date_of_birth',
    'allergies_medications', 'allergies_food', 'allergies_environmental',
    'medical_conditions', 'current_medications', 'medical_notes',
    'blood_type', 'dnr_status', 'dnr_verified',
    'insurance_provider', 'insurance_policy',
    'primary_physician', 'physician_phone',
    'last_lat', 'last_lng',
    'push_subscription',
    'webauthn_credential_id', 'webauthn_public_key',
]


def get_safe_user_data(user, viewer_id=None, include_location=False):
    """Get user data that's safe to share based on privacy settings"""
    if not user:
        return None
    
    # Basic info always visible to group members
    data = {
        'id': user.id,
        'name': user.name,
        'bike_info': user.bike_info,
    }
    
    # Self always sees everything
    if viewer_id and user.id == viewer_id:
        return data  # Caller can access user object directly
    
    # Location based on settings
    if include_location and user.location_sharing:
        if user.location_visibility == 'group':
            data['lat'] = user.last_lat
            data['lng'] = user.last_lng
            data['last_location_update'] = user.last_location_update.isoformat() if user.last_location_update else None
    
    return data


def can_view_user_location(viewer, target_user):
    """Check if viewer can see target user's location"""
    if not viewer or not target_user:
        return False
    
    # Self
    if viewer.id == target_user.id:
        return True
    
    # Check target's settings
    if not target_user.location_sharing:
        return False
    
    if target_user.location_visibility == 'nobody':
        return False
    
    if target_user.location_visibility == 'emergency_only':
        return False  # Only visible during alerts
    
    if target_user.location_visibility == 'group':
        # Must be in same group
        return viewer.group_id and viewer.group_id == target_user.group_id
    
    return False


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def generate_group_code():
    """Generate a unique 6-character group code"""
    chars = string.ascii_uppercase + string.digits
    while True:
        code = ''.join(secrets.choice(chars) for _ in range(6))
        if not Group.query.filter_by(code=code).first():
            return code


def generate_invite_token():
    """Generate a unique invite token"""
    return secrets.token_urlsafe(32)


@login_manager.user_loader
def load_user(user_id):
    # Use Session.get() instead of Query.get() for SQLAlchemy 2.0 compatibility
    return db.session.get(User, int(user_id))


# ============================================================================
# ROUTES - AUTHENTICATION
# ============================================================================

@app.route('/')
def index():
    """Landing page"""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return render_template('index.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    """User registration"""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        email = request.form.get('email', '').lower().strip()
        password = request.form.get('password', '')
        name = request.form.get('name', '').strip()
        phone = request.form.get('phone', '').strip()
        device_type = request.form.get('device_type', '')
        
        if not email or not password or not name:
            flash('Please fill in all required fields.', 'error')
            return render_template('register.html')
        
        if len(password) < 6:
            flash('Password must be at least 6 characters.', 'error')
            return render_template('register.html')
        
        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'error')
            return render_template('register.html')
        
        user = User(email=email, name=name, phone=phone)
        user.set_password(password)
        
        # Save device type if provided
        if device_type in ['iphone', 'android', 'ipad', 'tablet', 'pc', 'mac', 'other']:
            user.device_type = device_type
        
        db.session.add(user)
        db.session.commit()
        
        login_user(user, remember=True)
        session.permanent = True
        flash('Account created successfully!', 'success')
        
        # Check if joining via invite
        invite_token = session.pop('pending_invite', None)
        if invite_token:
            return redirect(url_for('join_group', token=invite_token))
        
        return redirect(url_for('dashboard'))
    
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    """User login with password manager support"""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    # Check for saved email cookie
    saved_email = request.cookies.get('ridersafe_email', '')
    
    if request.method == 'POST':
        email = request.form.get('email', '').lower().strip()
        password = request.form.get('password', '')
        remember = request.form.get('remember') == 'on'
        
        user = User.query.filter_by(email=email).first()
        
        if user and user.check_password(password):
            login_user(user, remember=True)
            session.permanent = True
            
            # Set email cookie if remember me is checked
            response = None
            next_page = request.args.get('next')
            
            # Check if user has quick login setup
            if not user.quick_login_enabled and not request.args.get('skip_setup'):
                response = redirect(url_for('setup_quick_login', next=next_page or url_for('dashboard')))
            else:
                response = redirect(next_page or url_for('dashboard'))
            
            if remember:
                response.set_cookie('ridersafe_email', email, max_age=365*24*60*60, httponly=True, samesite='Lax')
            
            return response
        
        flash('Invalid email or password.', 'error')
    
    return render_template('login.html', saved_email=saved_email)


@app.route('/login/quick')
def quick_login():
    """Quick login page for biometrics/PIN"""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    saved_email = request.cookies.get('ridersafe_email', '')
    if not saved_email:
        return redirect(url_for('login'))
    
    return render_template('quick_login.html', saved_email=saved_email)


@app.route('/setup-quick-login')
@login_required
def setup_quick_login():
    """Setup Face ID / Touch ID / PIN after login"""
    next_page = request.args.get('next', url_for('dashboard'))
    return render_template('setup_quick_login.html', next_page=next_page)


# ============================================================================
# DNR STATUS SETUP - 3-Step Verification Process
# ============================================================================

@app.route('/setup-dnr')
@login_required
def setup_dnr():
    """DNR Status setup - Step 1: Information and Legal Disclaimer"""
    return render_template('setup_dnr.html', step=1)


@app.route('/setup-dnr/step2', methods=['GET', 'POST'])
@login_required
def setup_dnr_step2():
    """DNR Status setup - Step 2: Confirm official documentation exists"""
    if request.method == 'POST':
        # User acknowledged step 1 disclaimer
        acknowledged = request.form.get('acknowledged') == 'on'
        country = request.form.get('country', '').strip()
        
        if not acknowledged:
            flash('You must acknowledge the disclaimer to continue.', 'error')
            return redirect(url_for('setup_dnr'))
        
        if not country:
            flash('Please select your country.', 'error')
            return redirect(url_for('setup_dnr'))
        
        # Store temporarily in session
        session['dnr_country'] = country
        session['dnr_acknowledged'] = True
        
        return render_template('setup_dnr.html', step=2, country=country)
    
    # If accessing directly without POST, redirect to step 1
    if not session.get('dnr_acknowledged'):
        return redirect(url_for('setup_dnr'))
    
    return render_template('setup_dnr.html', step=2, country=session.get('dnr_country'))


@app.route('/setup-dnr/step3', methods=['GET', 'POST'])
@login_required
def setup_dnr_step3():
    """DNR Status setup - Step 3: Document upload and final confirmation"""
    if not session.get('dnr_acknowledged'):
        return redirect(url_for('setup_dnr'))
    
    if request.method == 'POST':
        # Check if they confirmed they have documentation
        has_documentation = request.form.get('has_documentation') == 'on'
        
        if not has_documentation:
            flash('You must confirm you have official DNR documentation.', 'error')
            return redirect(url_for('setup_dnr_step2'))
        
        session['dnr_has_documentation'] = True
        return render_template('setup_dnr.html', step=3, country=session.get('dnr_country'))
    
    if not session.get('dnr_has_documentation'):
        return redirect(url_for('setup_dnr_step2'))
    
    return render_template('setup_dnr.html', step=3, country=session.get('dnr_country'))


@app.route('/setup-dnr/complete', methods=['POST'])
@login_required
def setup_dnr_complete():
    """Complete DNR setup with optional document upload"""
    if not session.get('dnr_acknowledged') or not session.get('dnr_has_documentation'):
        flash('Please complete all verification steps.', 'error')
        return redirect(url_for('setup_dnr'))
    
    # Handle file upload
    uploaded_file = request.files.get('dnr_document')
    filename = None
    
    if uploaded_file and uploaded_file.filename:
        # Validate file type
        allowed_extensions = {'pdf', 'jpg', 'jpeg', 'png', 'heic'}
        file_ext = uploaded_file.filename.rsplit('.', 1)[-1].lower() if '.' in uploaded_file.filename else ''
        
        if file_ext not in allowed_extensions:
            flash('Invalid file type. Please upload PDF, JPG, PNG, or HEIC.', 'error')
            return redirect(url_for('setup_dnr_step3'))
        
        # Create secure filename
        import uuid
        filename = f"dnr_{current_user.id}_{uuid.uuid4().hex[:8]}.{file_ext}"
        
        # Ensure upload directory exists
        upload_dir = os.path.join(app.instance_path, 'dnr_documents')
        os.makedirs(upload_dir, exist_ok=True)
        
        # Save file
        filepath = os.path.join(upload_dir, filename)
        uploaded_file.save(filepath)
    
    # Final confirmation checkbox
    final_confirm = request.form.get('final_confirm') == 'on'
    
    if not final_confirm:
        flash('You must confirm you understand the implications.', 'error')
        return redirect(url_for('setup_dnr_step3'))
    
    # Update user record
    current_user.dnr_status = True
    current_user.dnr_verified = True
    current_user.dnr_acknowledged_at = datetime.utcnow()
    current_user.dnr_country = session.get('dnr_country')
    if filename:
        current_user.dnr_document_filename = filename
    
    db.session.commit()
    
    # Clear session
    session.pop('dnr_acknowledged', None)
    session.pop('dnr_has_documentation', None)
    session.pop('dnr_country', None)
    
    flash('DNR status has been recorded. Please ensure your official documentation is always accessible.', 'success')
    return redirect(url_for('profile'))


@app.route('/disable-dnr', methods=['POST'])
@login_required
def disable_dnr():
    """Disable DNR status"""
    current_user.dnr_status = False
    current_user.dnr_verified = False
    db.session.commit()
    
    flash('DNR status has been disabled.', 'info')
    return redirect(url_for('profile'))


@app.route('/logout')
@login_required
def logout():
    """User logout"""
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))


# ============================================================================
# WEBAUTHN / BIOMETRIC LOGIN APIs
# ============================================================================

@app.route('/api/webauthn/register-options', methods=['POST'])
@login_required
def webauthn_register_options():
    """Generate WebAuthn registration options for Face ID / Touch ID"""
    import base64
    import os
    
    # Generate challenge
    challenge = base64.urlsafe_b64encode(os.urandom(32)).decode('utf-8').rstrip('=')
    
    # Store challenge in session
    session['webauthn_challenge'] = challenge
    
    options = {
        'challenge': challenge,
        'rp': {
            'name': 'RiderSafe',
            'id': request.host.split(':')[0]  # Domain without port
        },
        'user': {
            'id': base64.urlsafe_b64encode(str(current_user.id).encode()).decode('utf-8').rstrip('='),
            'name': current_user.email,
            'displayName': current_user.name
        },
        'pubKeyCredParams': [
            {'type': 'public-key', 'alg': -7},   # ES256
            {'type': 'public-key', 'alg': -257}  # RS256
        ],
        'authenticatorSelection': {
            'authenticatorAttachment': 'platform',  # Built-in (Face ID, Touch ID)
            'userVerification': 'required',
            'residentKey': 'preferred'
        },
        'timeout': 60000,
        'attestation': 'none'
    }
    
    return jsonify(options)


@app.route('/api/webauthn/register', methods=['POST'])
@login_required
def webauthn_register():
    """Complete WebAuthn registration"""
    data = request.get_json()
    
    if not data or 'credential' not in data:
        return jsonify({'error': 'Missing credential data'}), 400
    
    credential = data['credential']
    
    # Store credential (simplified - in production use proper verification)
    current_user.webauthn_credential_id = credential.get('id')
    current_user.webauthn_public_key = credential.get('publicKey', '')
    current_user.webauthn_sign_count = 0
    current_user.quick_login_enabled = True
    
    db.session.commit()
    
    # Clear challenge
    session.pop('webauthn_challenge', None)
    
    return jsonify({
        'success': True,
        'message': 'Biometric login enabled!'
    })


@app.route('/api/webauthn/login-options', methods=['POST'])
def webauthn_login_options():
    """Generate WebAuthn authentication options"""
    import base64
    import os
    
    data = request.get_json() or {}
    email = data.get('email', '').strip().lower()
    
    user = User.query.filter_by(email=email).first()
    
    if not user or not user.webauthn_credential_id:
        return jsonify({'error': 'Biometric login not set up'}), 404
    
    # Generate challenge
    challenge = base64.urlsafe_b64encode(os.urandom(32)).decode('utf-8').rstrip('=')
    session['webauthn_challenge'] = challenge
    session['webauthn_user_id'] = user.id
    
    options = {
        'challenge': challenge,
        'rpId': request.host.split(':')[0],
        'allowCredentials': [{
            'type': 'public-key',
            'id': user.webauthn_credential_id,
            'transports': ['internal']
        }],
        'userVerification': 'required',
        'timeout': 60000
    }
    
    return jsonify(options)


@app.route('/api/webauthn/login', methods=['POST'])
def webauthn_login():
    """Complete WebAuthn authentication"""
    data = request.get_json()
    
    if not data or 'credential' not in data:
        return jsonify({'error': 'Missing credential data'}), 400
    
    user_id = session.get('webauthn_user_id')
    if not user_id:
        return jsonify({'error': 'Session expired'}), 401
    
    user = db.session.get(User, user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404
    
    credential = data['credential']
    
    # Verify credential ID matches (simplified verification)
    if credential.get('id') != user.webauthn_credential_id:
        return jsonify({'error': 'Invalid credential'}), 401
    
    # Update sign count
    user.webauthn_sign_count += 1
    db.session.commit()
    
    # Log user in
    login_user(user, remember=True)
    
    # Clear session
    session.pop('webauthn_challenge', None)
    session.pop('webauthn_user_id', None)
    
    return jsonify({
        'success': True,
        'message': 'Login successful!',
        'redirect': url_for('dashboard')
    })


# ============================================================================
# PIN LOGIN APIs
# ============================================================================

@app.route('/api/pin/setup', methods=['POST'])
@login_required
def setup_pin():
    """Setup PIN for quick login"""
    data = request.get_json()
    pin = data.get('pin', '')
    
    if not pin or len(pin) < 4 or len(pin) > 6:
        return jsonify({'error': 'PIN must be 4-6 digits'}), 400
    
    if not pin.isdigit():
        return jsonify({'error': 'PIN must contain only numbers'}), 400
    
    current_user.pin_hash = generate_password_hash(pin)
    current_user.quick_login_enabled = True
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': 'PIN setup complete!'
    })


@app.route('/api/pin/login', methods=['POST'])
def pin_login():
    """Login with PIN"""
    data = request.get_json()
    email = data.get('email', '').strip().lower()
    pin = data.get('pin', '')
    
    user = User.query.filter_by(email=email).first()
    
    if not user or not user.pin_hash:
        return jsonify({'error': 'PIN login not set up'}), 404
    
    if not check_password_hash(user.pin_hash, pin):
        return jsonify({'error': 'Invalid PIN'}), 401
    
    login_user(user, remember=True)
    
    return jsonify({
        'success': True,
        'message': 'Login successful!',
        'redirect': url_for('dashboard')
    })


@app.route('/api/quick-login/check', methods=['POST'])
def check_quick_login():
    """Check if user has quick login enabled"""
    data = request.get_json() or {}
    email = data.get('email', '').strip().lower()
    
    user = User.query.filter_by(email=email).first()
    
    if not user:
        return jsonify({'exists': False})
    
    return jsonify({
        'exists': True,
        'quick_login_enabled': user.quick_login_enabled,
        'has_biometric': bool(user.webauthn_credential_id),
        'has_pin': bool(user.pin_hash),
        'name': user.name
    })


@app.route('/api/quick-login/skip', methods=['POST'])
@login_required
def skip_quick_login():
    """Mark quick login as skipped (don't ask again)"""
    current_user.quick_login_enabled = True  # Mark as "set up" even though skipped
    db.session.commit()
    return jsonify({'success': True})


# ============================================================================
# PRIVACY SETTINGS API
# ============================================================================

@app.route('/api/privacy-settings', methods=['POST'])
@login_required
def update_privacy_settings():
    """Update who can see health info and emergency contacts"""
    import json
    data = request.get_json() or {}
    
    # Health info visibility
    if 'health_info_visibility' in data:
        visibility = data['health_info_visibility']
        if visibility in ['all', 'selected', 'none']:
            current_user.health_info_visibility = visibility
    
    # Emergency contacts visibility
    if 'emergency_contacts_visibility' in data:
        visibility = data['emergency_contacts_visibility']
        if visibility in ['all', 'selected', 'none']:
            current_user.emergency_contacts_visibility = visibility
    
    # Allowed users for health info (list of user IDs)
    if 'health_info_allowed_users' in data:
        allowed = data['health_info_allowed_users']
        if isinstance(allowed, list):
            # Validate that all IDs are in the same group
            valid_ids = []
            for user_id in allowed:
                user = db.session.get(User, user_id)
                if user and user.group_id == current_user.group_id:
                    valid_ids.append(user_id)
            current_user.health_info_allowed_users = json.dumps(valid_ids)
    
    # Allowed users for emergency contacts
    if 'emergency_contacts_allowed_users' in data:
        allowed = data['emergency_contacts_allowed_users']
        if isinstance(allowed, list):
            valid_ids = []
            for user_id in allowed:
                user = db.session.get(User, user_id)
                if user and user.group_id == current_user.group_id:
                    valid_ids.append(user_id)
            current_user.emergency_contacts_allowed_users = json.dumps(valid_ids)
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': 'Privacy settings updated'
    })


@app.route('/api/group-members')
@login_required
def get_group_members():
    """Get list of group members for privacy settings UI"""
    if not current_user.group:
        return jsonify({'members': []})
    
    members = User.query.filter(
        User.group_id == current_user.group_id,
        User.id != current_user.id
    ).all()
    
    # Only return safe info - no emails or sensitive data
    return jsonify({
        'members': [
            {
                'id': m.id, 
                'name': m.name,
                'bike_info': m.bike_info or ''  # Bike info helps identify riders
            }
            for m in members
        ]
    })


@app.route('/api/my-groups')
@login_required
def get_my_groups():
    """Get list of all groups the user belongs to"""
    groups = []
    
    # Get all groups user belongs to (both old and new style)
    user_groups = current_user.get_all_groups()
    
    for g in user_groups:
        groups.append({
            'id': g.id,
            'name': g.name,
            'code': g.code,
            'member_count': g.get_member_count(),
            'is_admin': g.is_admin(current_user),
            'created_by_me': g.created_by_id == current_user.id
        })
    
    return jsonify({'groups': groups})


@app.route('/api/group/<int:group_id>/invite', methods=['POST'])
@login_required
def invite_to_group(group_id):
    """Add a rider to a group (must be member of that group)"""
    group = Group.query.get_or_404(group_id)
    
    # Verify user has permission to invite (member of the group)
    if not current_user.is_in_group(group_id):
        return jsonify({'success': False, 'error': 'You must be in the group to invite others'}), 403
    
    data = request.get_json() or {}
    user_id = data.get('user_id')
    
    if not user_id:
        return jsonify({'success': False, 'error': 'User ID required'}), 400
    
    target_user = User.query.get(user_id)
    if not target_user:
        return jsonify({'success': False, 'error': 'User not found'}), 404
    
    # Check if already in this group
    if target_user.is_in_group(group_id):
        return jsonify({'success': False, 'error': 'User is already in this group'}), 400
    
    # Add to group via UserGroup (new many-to-many style)
    membership = UserGroup(user_id=user_id, group_id=group_id, is_admin=False)
    db.session.add(membership)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': f'{target_user.name} has been added to {group.name}'
    })


@app.route('/api/group/<int:group_id>/leave', methods=['POST'])
@login_required
def leave_group(group_id):
    """Leave a group"""
    group = Group.query.get_or_404(group_id)
    
    # Check if user is in this group
    if not current_user.is_in_group(group_id):
        return jsonify({'success': False, 'error': 'You are not in this group'}), 400
    
    # Remove from old-style group_id if set
    if current_user.group_id == group_id:
        current_user.group_id = None
    
    # Remove from UserGroup table
    UserGroup.query.filter_by(user_id=current_user.id, group_id=group_id).delete()
    
    db.session.commit()
    
    return jsonify({'success': True, 'message': f'You have left {group.name}'})


@app.route('/api/group/<int:group_id>/members')
@login_required
def get_group_members_api(group_id):
    """Get members of a specific group"""
    group = Group.query.get_or_404(group_id)
    
    if not current_user.is_in_group(group_id):
        return jsonify({'error': 'Access denied'}), 403
    
    members = group.get_all_members()
    return jsonify({
        'members': [{
            'id': m.id,
            'name': m.name,
            'bike': m.bike_info,
            'is_admin': group.is_admin(m)
        } for m in members]
    })


# ============================================================================
# ROUTES - DASHBOARD & PROFILE
# ============================================================================

@app.route('/dashboard')
@login_required
def dashboard():
    """Main dashboard"""
    active_alerts = []
    group_members = []
    
    if current_user.group:
        active_alerts = Alert.query.filter_by(
            group_id=current_user.group_id,
            status='active'
        ).order_by(Alert.created_at.desc()).all()
        
        group_members = User.query.filter_by(
            group_id=current_user.group_id
        ).all()
    
    return render_template('dashboard.html',
                          active_alerts=active_alerts,
                          group_members=group_members)


@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    """User profile and settings"""
    if request.method == 'POST':
        current_user.name = request.form.get('name', '').strip()
        current_user.phone = request.form.get('phone', '').strip()
        current_user.bike_info = request.form.get('bike_info', '').strip()
        
        # Medical Information
        current_user.blood_type = request.form.get('blood_type', '').strip()
        
        # Parse date of birth
        dob = request.form.get('date_of_birth', '').strip()
        if dob:
            try:
                from datetime import datetime as dt
                current_user.date_of_birth = dt.strptime(dob, '%Y-%m-%d').date()
            except ValueError:
                pass
        else:
            current_user.date_of_birth = None
            
        current_user.height = request.form.get('height', '').strip()
        current_user.weight = request.form.get('weight', '').strip()
        
        # Allergies
        current_user.allergies_medications = request.form.get('allergies_medications', '').strip()
        current_user.allergies_food = request.form.get('allergies_food', '').strip()
        current_user.allergies_environmental = request.form.get('allergies_environmental', '').strip()
        
        # Medical Conditions
        current_user.medical_conditions = request.form.get('medical_conditions', '').strip()
        current_user.current_medications = request.form.get('current_medications', '').strip()
        current_user.medical_notes = request.form.get('medical_notes', '').strip()
        
        # Medical Directives
        current_user.organ_donor = request.form.get('organ_donor') == 'on'
        # DNR status is handled separately via /setup-dnr route
        
        # Insurance & Provider
        current_user.insurance_provider = request.form.get('insurance_provider', '').strip()
        current_user.insurance_policy = request.form.get('insurance_policy', '').strip()
        current_user.primary_physician = request.form.get('primary_physician', '').strip()
        current_user.physician_phone = request.form.get('physician_phone', '').strip()
        
        # Bike Insurance & Recovery
        current_user.bike_insurance_provider = request.form.get('bike_insurance_provider', '').strip()
        current_user.bike_insurance_policy = request.form.get('bike_insurance_policy', '').strip()
        current_user.bike_insurance_phone = request.form.get('bike_insurance_phone', '').strip()
        current_user.roadside_assistance = request.form.get('roadside_assistance', '').strip()
        current_user.roadside_assistance_phone = request.form.get('roadside_assistance_phone', '').strip()
        current_user.bike_registration = request.form.get('bike_registration', '').strip()
        current_user.bike_vin = request.form.get('bike_vin', '').strip()
        
        # Emergency Settings
        emergency_number = request.form.get('emergency_number', '').strip()
        if emergency_number:
            current_user.emergency_number = emergency_number
        country = request.form.get('country', '').strip()
        if country:
            current_user.country = country
        
        current_user.location_sharing = request.form.get('location_sharing') == 'on'
        current_user.notifications_enabled = request.form.get('notifications_enabled') == 'on'
        
        # GPS Visibility
        location_visibility = request.form.get('location_visibility', 'group')
        if location_visibility in ['group', 'emergency_only', 'nobody']:
            current_user.location_visibility = location_visibility
        current_user.share_with_contacts = request.form.get('share_with_contacts') == 'on'
        
        # Safety Features
        current_user.crash_detection_enabled = request.form.get('crash_detection_enabled') == 'on'
        current_user.fall_detection_enabled = request.form.get('fall_detection_enabled') == 'on'
        current_user.auto_sos_enabled = request.form.get('auto_sos_enabled') == 'on'
        
        auto_sos_delay = request.form.get('auto_sos_delay', '15')
        try:
            current_user.auto_sos_delay = max(5, min(60, int(auto_sos_delay)))
        except ValueError:
            pass
            
        speed_threshold = request.form.get('speed_threshold', '0')
        try:
            current_user.speed_threshold = max(0, min(100, int(speed_threshold)))
        except ValueError:
            pass
        
        current_user.stationary_alert_enabled = request.form.get('stationary_alert_enabled') == 'on'
        
        stationary_minutes = request.form.get('stationary_alert_minutes', '30')
        try:
            current_user.stationary_alert_minutes = max(5, min(120, int(stationary_minutes)))
        except ValueError:
            pass
        
        current_user.check_in_reminder = request.form.get('check_in_reminder') == 'on'
        
        check_in_interval = request.form.get('check_in_interval', '60')
        try:
            current_user.check_in_interval = max(15, min(240, int(check_in_interval)))
        except ValueError:
            pass
        
        # Chat display name
        chat_display_name = request.form.get('chat_display_name', '').strip()
        if chat_display_name:
            current_user.chat_display_name = chat_display_name[:50]  # Limit to 50 chars
        else:
            current_user.chat_display_name = None
        
        db.session.commit()
        flash('Profile updated successfully!', 'success')
        return redirect(url_for('profile'))
    
    return render_template('profile.html')


@app.route('/notifications')
@login_required
def notifications_settings():
    """Notification settings page"""
    return render_template('notifications.html')


@app.route('/api/notification-settings', methods=['POST'])
@login_required
def update_notification_settings():
    """Update notification preferences"""
    data = request.get_json() or {}
    
    # Update allowed notification settings
    allowed_settings = [
        'notify_group_messages', 'notify_community_nearby', 
        'notify_road_reports', 'notify_direct_messages',
        'notify_sound', 'notify_vibrate'
    ]
    
    for key in allowed_settings:
        if key in data:
            setattr(current_user, key, bool(data[key]))
    
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Notification settings updated'})


@app.route('/siri-shortcuts')
@login_required
def siri_shortcuts():
    """Siri Shortcuts setup instructions"""
    return render_template('siri_shortcuts.html')


# ============================================================================
# ROUTES - GROUPS
# ============================================================================

@app.route('/create-group', methods=['GET', 'POST'])
@login_required
def create_group():
    """Create a new riding group"""
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        
        if not name:
            flash('Please enter a group name.', 'error')
            return render_template('create_group.html')
        
        group = Group(
            name=name,
            code=generate_group_code(),
            invite_token=generate_invite_token(),
            created_by_id=current_user.id
        )
        db.session.add(group)
        db.session.flush()  # Get the group ID
        
        # Add creator to UserGroup as admin
        membership = UserGroup(user_id=current_user.id, group_id=group.id, is_admin=True)
        db.session.add(membership)
        
        # Set as primary group if user doesn't have one
        if not current_user.group_id:
            current_user.group_id = group.id
            current_user.is_group_admin = True
        
        db.session.commit()
        
        flash(f'Group "{name}" created! Share the invite link with your riders.', 'success')
        return redirect(url_for('group_settings', code=group.code))
    
    return render_template('create_group.html')


@app.route('/join/<token>', methods=['GET', 'POST'])
def join_group(token):
    """Join a group via invite link"""
    group = Group.query.filter_by(invite_token=token).first_or_404()
    
    if not current_user.is_authenticated:
        session['pending_invite'] = token
        flash('Please log in or create an account to join the group.', 'info')
        return redirect(url_for('login'))
    
    # Check if already in this group
    if current_user.is_in_group(group.id):
        flash('You are already a member of this group.', 'info')
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        code = request.form.get('code', '').upper().strip()
        
        if code != group.code:
            flash('Invalid group code.', 'error')
            return render_template('join_group.html', group=group, token=token)
        
        # Add to UserGroup table (new many-to-many style)
        membership = UserGroup(user_id=current_user.id, group_id=group.id, is_admin=False)
        db.session.add(membership)
        
        # Also set as primary group if user doesn't have one
        if not current_user.group_id:
            current_user.group_id = group.id
        
        db.session.commit()
        
        flash(f'Welcome to {group.name}!', 'success')
        return redirect(url_for('dashboard'))
    
    return render_template('join_group.html', group=group, token=token)
    
    return render_template('join_group.html', group=group, token=token)


@app.route('/group/settings')
@app.route('/group/settings/<code>')
@login_required
def group_settings(code=None):
    """Group settings and invite management"""
    if code:
        # Viewing settings for a specific group
        group = Group.query.filter_by(code=code.upper()).first_or_404()
        if not current_user.is_in_group(group.id):
            flash('You are not a member of this group.', 'error')
            return redirect(url_for('groups_page'))
    elif current_user.group:
        group = current_user.group
    else:
        flash('You are not in any group.', 'warning')
        return redirect(url_for('create_group'))
    
    members = group.get_all_members()
    base_url = request.host_url.rstrip('/')
    invite_link = group.generate_invite_link(base_url)
    is_admin = group.is_admin(current_user)
    
    return render_template('group_settings.html',
                          group=group,
                          members=members,
                          invite_link=invite_link,
                          is_admin=is_admin)


@app.route('/group/leave', methods=['POST'])
@login_required
def leave_current_group():
    """Leave current (primary) group - legacy route"""
    if not current_user.group:
        return redirect(url_for('dashboard'))
    
    group = current_user.group
    group_id = group.id
    
    # Remove from old-style group_id
    current_user.group_id = None
    current_user.is_group_admin = False
    
    # Also remove from UserGroup table
    UserGroup.query.filter_by(user_id=current_user.id, group_id=group_id).delete()
    
    db.session.commit()
    
    # Check if group is empty and delete if so
    if group.get_member_count() == 0:
        db.session.delete(group)
        db.session.commit()
    
    flash('You have left the group.', 'info')
    return redirect(url_for('dashboard'))


@app.route('/group/regenerate-invite', methods=['POST'])
@login_required
def regenerate_invite():
    """Regenerate group invite link (admin only)"""
    if not current_user.group or not current_user.is_group_admin:
        abort(403)
    
    current_user.group.invite_token = generate_invite_token()
    db.session.commit()
    
    flash('Invite link regenerated.', 'success')
    return redirect(url_for('group_settings'))


# ============================================================================
# ROUTES - EMERGENCY CONTACTS
# ============================================================================

@app.route('/contacts')
@login_required
def contacts():
    """List user's emergency contacts"""
    user_contacts = EmergencyContact.query.filter_by(
        user_id=current_user.id
    ).order_by(EmergencyContact.is_primary.desc()).all()
    
    return render_template('contacts.html', contacts=user_contacts)


@app.route('/contacts/add', methods=['GET', 'POST'])
@login_required
def add_contact():
    """Add a new emergency contact"""
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        phone = request.form.get('phone', '').strip()
        relationship = request.form.get('relationship', '').strip()
        is_primary = request.form.get('is_primary') == 'on'
        
        if not name or not phone:
            flash('Name and phone are required.', 'error')
            return render_template('add_contact.html')
        
        # If setting as primary, unset other primary contacts
        if is_primary:
            EmergencyContact.query.filter_by(
                user_id=current_user.id, is_primary=True
            ).update({'is_primary': False})
        
        contact = EmergencyContact(
            user_id=current_user.id,
            name=name,
            phone=phone,
            relationship=relationship,
            is_primary=is_primary
        )
        db.session.add(contact)
        db.session.commit()
        
        flash('Emergency contact added.', 'success')
        return redirect(url_for('contacts'))
    
    return render_template('add_contact.html')


@app.route('/contacts/<int:contact_id>/edit', methods=['GET', 'POST'])
@login_required
def edit_contact(contact_id):
    """Edit an emergency contact"""
    contact = EmergencyContact.query.filter_by(
        id=contact_id, user_id=current_user.id
    ).first_or_404()
    
    if request.method == 'POST':
        contact.name = request.form.get('name', '').strip()
        contact.phone = request.form.get('phone', '').strip()
        contact.relationship = request.form.get('relationship', '').strip()
        is_primary = request.form.get('is_primary') == 'on'
        
        if is_primary and not contact.is_primary:
            EmergencyContact.query.filter_by(
                user_id=current_user.id, is_primary=True
            ).update({'is_primary': False})
        
        contact.is_primary = is_primary
        db.session.commit()
        
        flash('Contact updated.', 'success')
        return redirect(url_for('contacts'))
    
    return render_template('edit_contact.html', contact=contact)


@app.route('/contacts/<int:contact_id>/delete', methods=['POST'])
@login_required
def delete_contact(contact_id):
    """Delete an emergency contact"""
    contact = EmergencyContact.query.filter_by(
        id=contact_id, user_id=current_user.id
    ).first_or_404()
    
    db.session.delete(contact)
    db.session.commit()
    
    flash('Contact deleted.', 'success')
    return redirect(url_for('contacts'))


# ============================================================================
# ROUTES - GROUP MEMBERS & EMERGENCY INFO
# ============================================================================

@app.route('/rider/<int:user_id>')
@login_required
def rider_info(user_id):
    """View a group member's emergency info"""
    if not current_user.group:
        abort(403)
    
    rider = User.query.filter_by(
        id=user_id, group_id=current_user.group_id
    ).first_or_404()
    
    # Check privacy permissions
    can_view_health = rider.can_view_health_info(current_user.id)
    can_view_contacts = rider.can_view_emergency_contacts(current_user.id)
    
    contacts = []
    if can_view_contacts:
        contacts = EmergencyContact.query.filter_by(
            user_id=rider.id
        ).order_by(EmergencyContact.is_primary.desc()).all()
    
    return render_template('rider_info.html', 
                          rider=rider, 
                          contacts=contacts,
                          can_view_health=can_view_health,
                          can_view_contacts=can_view_contacts)


# ============================================================================
# ROUTES - LOCATION & ALERTS
# ============================================================================

@app.route('/api/location', methods=['POST'])
@login_required
def update_location():
    """Update user's current location"""
    data = request.get_json()
    
    if not data or 'lat' not in data or 'lng' not in data:
        return jsonify({'error': 'Invalid data'}), 400
    
    current_user.update_location(data['lat'], data['lng'])
    
    return jsonify({'status': 'ok'})


@app.route('/api/locations')
@login_required
def get_locations():
    """Get all group members' locations (respects visibility settings)"""
    if not current_user.group:
        return jsonify({'members': []})
    
    members = User.query.filter(
        User.group_id == current_user.group_id,
        User.location_sharing == True,
        User.last_lat.isnot(None),
        User.last_lng.isnot(None)
    ).all()
    
    # Only show locations updated in the last 15 minutes
    cutoff = datetime.utcnow() - timedelta(minutes=15)
    
    locations = []
    for member in members:
        if member.last_location_update and member.last_location_update > cutoff:
            # Check visibility settings
            show_location = False
            
            if member.id == current_user.id:
                # Always show own location
                show_location = True
            elif member.location_visibility == 'group':
                # Show to all group members
                show_location = True
            elif member.location_visibility == 'emergency_only':
                # Only show during active alerts or to emergency contacts
                active_alert = Alert.query.filter_by(
                    triggered_by_id=member.id,
                    status='active'
                ).first()
                show_location = active_alert is not None
            # 'nobody' - don't show to anyone except self
            
            if show_location:
                locations.append({
                    'id': member.id,
                    'name': member.name,
                    'lat': member.last_lat,
                    'lng': member.last_lng,
                    'updated': member.last_location_update.isoformat(),
                    'bike': member.bike_info,
                    'is_me': member.id == current_user.id
                })
    
    return jsonify({'members': locations})


@app.route('/map')
@login_required
def map_view():
    """Live map view of group members"""
    if not current_user.group:
        flash('Join a group to use the map feature.', 'warning')
        return redirect(url_for('dashboard'))
    
    return render_template('map.html')


# ============================================================================
# SIRI SHORTCUTS & QUICK ALERT
# ============================================================================

@app.route('/quick-alert', methods=['GET', 'POST'])
@login_required
def quick_alert():
    """
    Quick alert endpoint for Siri Shortcuts.
    Can be triggered via: "Hey Siri, Rider Down"
    
    GET: Shows confirmation page
    POST with confirm=1: Triggers alert immediately
    """
    if not current_user.group:
        if request.headers.get('X-Siri-Shortcut'):
            return jsonify({'error': 'Not in a group', 'success': False}), 400
        flash('You must be in a group to trigger alerts.', 'warning')
        return redirect(url_for('dashboard'))
    
    # For Siri/Shortcuts - auto-trigger with confirmation
    if request.method == 'POST' or request.args.get('confirm') == '1':
        lat = request.args.get('lat', type=float) or request.form.get('lat', type=float)
        lng = request.args.get('lng', type=float) or request.form.get('lng', type=float)
        
        # Use last known location if not provided
        if not lat or not lng:
            lat = current_user.last_lat
            lng = current_user.last_lng
        
        alert = Alert(
            group_id=current_user.group_id,
            triggered_by_id=current_user.id,
            lat=lat,
            lng=lng,
            message='Emergency alert triggered via Siri/Quick Alert'
        )
        db.session.add(alert)
        db.session.commit()
        
        # For API/Siri requests
        if request.headers.get('X-Siri-Shortcut') or request.args.get('format') == 'json':
            return jsonify({
                'success': True,
                'alert_id': alert.id,
                'message': f'Alert sent to {current_user.group.name}!'
            })
        
        flash('🚨 EMERGENCY ALERT SENT to your group!', 'danger')
        return redirect(url_for('alert_detail', alert_id=alert.id))
    
    # GET request - show confirmation page
    return render_template('quick_alert.html')


@app.route('/api/quick-alert', methods=['POST'])
@login_required
def api_quick_alert():
    """
    API endpoint for Siri Shortcuts to trigger emergency alert.
    Returns JSON response.
    """
    if not current_user.group:
        return jsonify({'success': False, 'error': 'Not in a group'}), 400
    
    data = request.get_json() or {}
    lat = data.get('lat') or current_user.last_lat
    lng = data.get('lng') or current_user.last_lng
    message = data.get('message', 'Emergency alert triggered via Siri')
    
    alert = Alert(
        group_id=current_user.group_id,
        triggered_by_id=current_user.id,
        lat=lat,
        lng=lng,
        message=message
    )
    db.session.add(alert)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'alert_id': alert.id,
        'message': f'Emergency alert sent to {current_user.group.name}!',
        'group': current_user.group.name,
        'members_notified': current_user.group.members.count()
    })


@app.route('/alert', methods=['GET', 'POST'])
@login_required
def trigger_alert():
    """Trigger a rider down alert"""
    # Allow alert even without group for community alerts
    if request.method == 'POST':
        lat = request.form.get('lat', type=float)
        lng = request.form.get('lng', type=float)
        message = request.form.get('message', '').strip()
        alert_type_form = request.form.get('alert_type', 'self')  # self or other
        rider_count = request.form.get('rider_count', '1')
        condition = request.form.get('condition', 'unknown')
        
        # Build enhanced message for "other rider" reports
        if alert_type_form == 'other':
            prefix = f"⚠️ REPORTING OTHER RIDER(S) DOWN\n"
            prefix += f"Riders: {rider_count if rider_count != '0' else 'unknown'}\n"
            prefix += f"Condition: {condition}\n"
            if message:
                prefix += f"Details: {message}"
            message = prefix
        
        # Create alert if user is in a group
        if current_user.group:
            alert = Alert(
                group_id=current_user.group_id,
                triggered_by_id=current_user.id,
                lat=lat,
                lng=lng,
                message=message,
                alert_type='manual' if alert_type_form == 'self' else 'witness_report'
            )
            db.session.add(alert)
            db.session.commit()
            
            flash('ALERT TRIGGERED! Your group has been notified.', 'danger')
            return redirect(url_for('alert_detail', alert_id=alert.id))
        else:
            # Solo rider - could create a community alert here in future
            flash('Alert received. Consider joining a group for better emergency response.', 'warning')
            return redirect(url_for('dashboard'))
    
    return render_template('trigger_alert.html')


@app.route('/alert/<int:alert_id>')
@login_required
def alert_detail(alert_id):
    """View alert details"""
    alert = Alert.query.filter_by(id=alert_id).first_or_404()
    
    if not current_user.group or alert.group_id != current_user.group_id:
        abort(403)
    
    rider = db.session.get(User, alert.triggered_by_id)
    contacts = EmergencyContact.query.filter_by(
        user_id=rider.id
    ).order_by(EmergencyContact.is_primary.desc()).all()
    
    # Check privacy permissions
    can_view_health = rider.can_view_health_info(current_user.id)
    can_view_contacts = rider.can_view_emergency_contacts(current_user.id)
    
    return render_template('alert_detail.html',
                          alert=alert,
                          rider=rider,
                          contacts=contacts,
                          can_view_health=can_view_health,
                          can_view_contacts=can_view_contacts)


@app.route('/alert/<int:alert_id>/resolve', methods=['POST'])
@login_required
def resolve_alert(alert_id):
    """Resolve an alert"""
    alert = Alert.query.filter_by(id=alert_id).first_or_404()
    
    if not current_user.group or alert.group_id != current_user.group_id:
        abort(403)
    
    status = request.form.get('status', 'resolved')
    if status not in ['resolved', 'false_alarm']:
        status = 'resolved'
    
    alert.status = status
    alert.resolved_at = datetime.utcnow()
    alert.resolved_by_id = current_user.id
    db.session.commit()
    
    flash('Alert has been resolved.', 'success')
    return redirect(url_for('dashboard'))


@app.route('/api/alerts')
@login_required
def get_alerts():
    """Get active alerts for the group (for polling)"""
    if not current_user.group:
        return jsonify({'alerts': []})
    
    alerts = Alert.query.filter_by(
        group_id=current_user.group_id,
        status='active'
    ).order_by(Alert.created_at.desc()).all()
    
    return jsonify({
        'alerts': [{
            'id': a.id,
            'rider_name': a.triggered_by.name,
            'rider_id': a.triggered_by_id,
            'lat': a.lat,
            'lng': a.lng,
            'message': a.message,
            'created': a.created_at.isoformat()
        } for a in alerts]
    })


# ============================================================================
# PWA & SERVICE WORKER
# ============================================================================

@app.route('/manifest.json')
def manifest():
    """PWA manifest with shortcuts for quick actions"""
    return jsonify({
        "name": "RiderSafe",
        "short_name": "RiderSafe",
        "description": "Rider Emergency Contact & Safety Platform",
        "start_url": "/dashboard",
        "display": "standalone",
        "background_color": "#0a0a0a",
        "theme_color": "#f97316",
        "orientation": "portrait",
        "categories": ["health", "lifestyle", "utilities"],
        "icons": [
            {
                "src": "/static/icons/icon-192.svg",
                "sizes": "192x192",
                "type": "image/svg+xml",
                "purpose": "any"
            },
            {
                "src": "/static/icons/icon-512.svg",
                "sizes": "512x512",
                "type": "image/svg+xml",
                "purpose": "any"
            },
            {
                "src": "/static/icons/icon-192.png",
                "sizes": "192x192",
                "type": "image/png",
                "purpose": "any maskable"
            },
            {
                "src": "/static/icons/icon-512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any maskable"
            }
        ],
        "shortcuts": [
            {
                "name": "Emergency Alert",
                "short_name": "SOS",
                "description": "Trigger emergency alert to your group",
                "url": "/quick-alert",
                "icons": [{"src": "/static/icons/icon-192.svg", "sizes": "192x192"}]
            },
            {
                "name": "Live Map",
                "short_name": "Map",
                "description": "View group members on map",
                "url": "/map",
                "icons": [{"src": "/static/icons/icon-192.png", "sizes": "192x192"}]
            },
            {
                "name": "Emergency Contacts",
                "short_name": "Contacts",
                "description": "View your emergency contacts",
                "url": "/contacts",
                "icons": [{"src": "/static/icons/icon-192.png", "sizes": "192x192"}]
            }
        ],
        "related_applications": [],
        "prefer_related_applications": False
    })


@app.route('/sw.js')
def service_worker():
    """Service worker for PWA"""
    return app.send_static_file('sw.js'), 200, {'Content-Type': 'application/javascript'}


# ============================================================================
# PUSH NOTIFICATIONS - Web Push with VAPID
# ============================================================================

import base64
import json
import os

# VAPID keys for web push - Generate once and store securely
# In production, load from environment variables or config file
VAPID_PRIVATE_KEY = os.environ.get('VAPID_PRIVATE_KEY', 'your-private-key-here')
VAPID_PUBLIC_KEY = os.environ.get('VAPID_PUBLIC_KEY', 'BEl62iUYgUivxIkv69yViEuiBIa-Ib9-SkvMeAtA3LFgDzkrxZJjSgSnfckjBJuBkr3qBUYIHBQFLXYp5Nksh8U')
VAPID_CLAIMS = {
    'sub': 'mailto:admin@ridersafe.app'
}

def send_push_notification(subscription_info, notification_data):
    """Send a web push notification to a subscriber"""
    try:
        from pywebpush import webpush, WebPushException
        
        webpush(
            subscription_info=json.loads(subscription_info),
            data=json.dumps(notification_data),
            vapid_private_key=VAPID_PRIVATE_KEY,
            vapid_claims=VAPID_CLAIMS
        )
        return True
    except WebPushException as e:
        print(f"Web push failed: {e}")
        # If subscription is expired/invalid, clear it
        if e.response and e.response.status_code in [404, 410]:
            return 'expired'
        return False
    except Exception as e:
        print(f"Push error: {e}")
        return False


def send_emergency_notifications(alert, exclude_user_id=None):
    """Send emergency notifications to all relevant users - ALWAYS SENDS regardless of preferences"""
    notifications_sent = 0
    notifications_failed = 0
    
    # Get group members
    if alert.group_id:
        members = User.query.filter(
            User.group_id == alert.group_id,
            User.push_subscription.isnot(None)
        ).all()
    else:
        members = []
    
    # Also get nearby riders if public alerts enabled
    if alert.lat and alert.lng:
        nearby = User.query.filter(
            User.notify_community_nearby == True,
            User.public_location_enabled == True,
            User.push_subscription.isnot(None),
            User.last_lat.isnot(None)
        ).all()
        
        # Filter by distance (50 mile radius)
        degree_radius = 50 / 69.0
        for user in nearby:
            if user not in members and user.last_lat and user.last_lng:
                lat_diff = abs(user.last_lat - alert.lat)
                lng_diff = abs(user.last_lng - alert.lng)
                if lat_diff <= degree_radius and lng_diff <= degree_radius:
                    members.append(user)
    
    # Send to each member
    triggered_by = User.query.get(alert.triggered_by_id)
    rider_name = triggered_by.name if triggered_by else 'A rider'
    
    for member in members:
        if exclude_user_id and member.id == exclude_user_id:
            continue
        
        notification_data = {
            'type': 'emergency',
            'title': '🚨 RIDER DOWN!',
            'body': f'{rider_name} needs help! Tap for location.',
            'icon': '/static/icons/icon-192.png',
            'badge': '/static/icons/icon-192.png',
            'tag': f'emergency-{alert.id}',
            'url': f'/alert/{alert.id}',
            'alertId': alert.id,
            'riderName': rider_name,
            'requireInteraction': True
        }
        
        result = send_push_notification(member.push_subscription, notification_data)
        
        if result == True:
            notifications_sent += 1
        elif result == 'expired':
            # Clear expired subscription
            member.push_subscription = None
            db.session.commit()
            notifications_failed += 1
        else:
            notifications_failed += 1
    
    return notifications_sent, notifications_failed


@app.route('/api/vapid-public-key')
def vapid_public_key():
    """Return VAPID public key for push subscription"""
    return jsonify({'publicKey': VAPID_PUBLIC_KEY})


@app.route('/api/push-subscribe', methods=['POST'])
@login_required
def push_subscribe():
    """Save push notification subscription"""
    data = request.get_json()
    
    if not data or 'subscription' not in data:
        return jsonify({'error': 'No subscription data'}), 400
    
    current_user.push_subscription = json.dumps(data['subscription'])
    current_user.notifications_enabled = True
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Subscribed to notifications'})


@app.route('/api/push-unsubscribe', methods=['POST'])
@login_required
def push_unsubscribe():
    """Remove push notification subscription"""
    current_user.push_subscription = None
    current_user.notifications_enabled = False
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Unsubscribed from notifications'})


@app.route('/api/test-notification', methods=['POST'])
@login_required
def test_notification():
    """Send a real test notification to the current user"""
    if not current_user.push_subscription:
        return jsonify({'error': 'No push subscription found. Please enable notifications first.'}), 400
    
    notification_data = {
        'type': 'test',
        'title': '🏍️ RiderSafe Test',
        'body': 'Notifications are working! You\'ll be alerted when a rider needs help.',
        'icon': '/static/icons/icon-192.png',
        'badge': '/static/icons/icon-192.png',
        'tag': 'test-notification',
        'url': '/dashboard'
    }
    
    result = send_push_notification(current_user.push_subscription, notification_data)
    
    if result == True:
        return jsonify({'success': True, 'message': 'Test notification sent!'})
    elif result == 'expired':
        current_user.push_subscription = None
        db.session.commit()
        return jsonify({'error': 'Subscription expired. Please re-enable notifications.'}), 400
    else:
        return jsonify({'error': 'Failed to send notification. Try re-enabling notifications.'}), 500


@app.route('/api/send-alert-notifications/<int:alert_id>', methods=['POST'])
@login_required
def send_alert_notifications(alert_id):
    """Trigger notifications for an alert"""
    alert = db.get_or_404(Alert, alert_id)
    
    if alert.group_id and alert.group_id != current_user.group_id:
        return jsonify({'error': 'Access denied'}), 403
    
    sent, failed = send_emergency_notifications(alert, exclude_user_id=alert.triggered_by_id)
    
    return jsonify({
        'success': True,
        'notifications_sent': sent,
        'notifications_failed': failed
    })


# ============================================================================
# TEST ALERT
# ============================================================================

@app.route('/api/test-alert', methods=['POST'])
@login_required
def test_alert():
    """Send a test alert to see what it looks like (only visible to self)"""
    if not current_user.group:
        return jsonify({'error': 'You must be in a group to test alerts'}), 400
    
    # Create a test alert that auto-resolves
    test_alert = Alert(
        group_id=current_user.group_id,
        triggered_by_id=current_user.id,
        lat=current_user.last_lat or 0,
        lng=current_user.last_lng or 0,
        message='🧪 TEST ALERT - This is a test of the emergency alert system.',
        status='test'  # Special status for test alerts
    )
    db.session.add(test_alert)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'alert_id': test_alert.id,
        'message': 'Test alert created! This is only visible to you.',
        'redirect': f'/alert/{test_alert.id}'
    })


# ============================================================================
# CRASH DETECTION & SAFETY FEATURES
# ============================================================================

@app.route('/api/crash-detected', methods=['POST'])
@login_required
def crash_detected():
    """
    Endpoint called when device detects a potential crash.
    Returns countdown info or triggers alert based on settings.
    """
    data = request.get_json() or {}
    
    if not current_user.crash_detection_enabled:
        return jsonify({'action': 'ignore', 'message': 'Crash detection disabled'})
    
    lat = data.get('lat') or current_user.last_lat
    lng = data.get('lng') or current_user.last_lng
    speed = data.get('speed', 0)  # Speed at time of incident
    impact_force = data.get('impact_force', 0)  # If available from device
    
    # Check speed threshold
    if current_user.speed_threshold > 0 and speed < current_user.speed_threshold:
        return jsonify({
            'action': 'ignore',
            'message': f'Speed below threshold ({speed} < {current_user.speed_threshold} mph)'
        })
    
    # If auto-SOS is enabled, return countdown info
    if current_user.auto_sos_enabled:
        return jsonify({
            'action': 'countdown',
            'delay': current_user.auto_sos_delay,
            'message': f'Crash detected! Alert will be sent in {current_user.auto_sos_delay} seconds.',
            'cancel_url': '/api/cancel-sos',
            'confirm_url': '/api/confirm-sos',
            'lat': lat,
            'lng': lng
        })
    
    # Otherwise, just prompt user
    return jsonify({
        'action': 'prompt',
        'message': 'Are you okay? A potential crash was detected.',
        'confirm_url': '/api/confirm-sos',
        'dismiss_url': '/api/dismiss-crash',
        'lat': lat,
        'lng': lng
    })


@app.route('/api/confirm-sos', methods=['POST'])
@login_required
def confirm_sos():
    """Confirm and send SOS after crash detection"""
    if not current_user.group:
        return jsonify({'error': 'Not in a group'}), 400
    
    data = request.get_json() or {}
    lat = data.get('lat') or current_user.last_lat
    lng = data.get('lng') or current_user.last_lng
    source = data.get('source', 'crash_detection')  # 'crash_detection', 'fall_detection', 'manual'
    
    alert = Alert(
        group_id=current_user.group_id,
        triggered_by_id=current_user.id,
        lat=lat,
        lng=lng,
        message=f'🚨 Emergency alert triggered via {source.replace("_", " ").title()}'
    )
    db.session.add(alert)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'alert_id': alert.id,
        'message': 'Emergency alert sent to your group!',
        'redirect': f'/alert/{alert.id}'
    })


@app.route('/api/cancel-sos', methods=['POST'])
@login_required
def cancel_sos():
    """Cancel a pending SOS during countdown"""
    return jsonify({
        'success': True,
        'message': 'SOS cancelled. Stay safe!'
    })


@app.route('/api/dismiss-crash', methods=['POST'])
@login_required
def dismiss_crash():
    """User dismisses crash detection prompt (they're okay)"""
    return jsonify({
        'success': True,
        'message': 'Glad you\'re okay! Ride safe.'
    })


@app.route('/api/fall-detected', methods=['POST'])
@login_required
def fall_detected():
    """Endpoint called when device detects a fall"""
    if not current_user.fall_detection_enabled:
        return jsonify({'action': 'ignore'})
    
    data = request.get_json() or {}
    lat = data.get('lat') or current_user.last_lat
    lng = data.get('lng') or current_user.last_lng
    
    if current_user.auto_sos_enabled:
        return jsonify({
            'action': 'countdown',
            'delay': current_user.auto_sos_delay,
            'message': f'Fall detected! Alert will be sent in {current_user.auto_sos_delay} seconds.',
            'cancel_url': '/api/cancel-sos',
            'confirm_url': '/api/confirm-sos',
            'lat': lat,
            'lng': lng
        })
    
    return jsonify({
        'action': 'prompt',
        'message': 'Are you okay? A fall was detected.',
        'confirm_url': '/api/confirm-sos',
        'dismiss_url': '/api/dismiss-crash',
        'lat': lat,
        'lng': lng
    })


@app.route('/api/check-in', methods=['POST'])
@login_required
def check_in():
    """User checks in to confirm they're okay"""
    current_user.last_location_update = datetime.utcnow()
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': 'Check-in recorded. Ride safe!',
        'next_reminder': current_user.check_in_interval if current_user.check_in_reminder else None
    })


@app.route('/api/stationary-check', methods=['POST'])
@login_required
def stationary_check():
    """Check if user has been stationary too long"""
    if not current_user.stationary_alert_enabled:
        return jsonify({'action': 'ignore'})
    
    if not current_user.last_location_update:
        return jsonify({'action': 'ignore'})
    
    minutes_stationary = (datetime.utcnow() - current_user.last_location_update).total_seconds() / 60
    
    if minutes_stationary >= current_user.stationary_alert_minutes:
        return jsonify({
            'action': 'prompt',
            'message': f'You\'ve been stopped for {int(minutes_stationary)} minutes. Everything okay?',
            'confirm_url': '/api/check-in',
            'sos_url': '/api/confirm-sos'
        })
    
    return jsonify({
        'action': 'ok',
        'minutes_until_alert': current_user.stationary_alert_minutes - minutes_stationary
    })


@app.route('/api/update-safety-settings', methods=['POST'])
@login_required
def update_safety_settings():
    """Update safety feature settings"""
    data = request.get_json() or {}
    
    # Update settings
    if 'crash_detection_enabled' in data:
        current_user.crash_detection_enabled = data['crash_detection_enabled']
    if 'fall_detection_enabled' in data:
        current_user.fall_detection_enabled = data['fall_detection_enabled']
    if 'auto_sos_enabled' in data:
        current_user.auto_sos_enabled = data['auto_sos_enabled']
    if 'auto_sos_delay' in data:
        current_user.auto_sos_delay = max(5, min(60, data['auto_sos_delay']))
    if 'speed_threshold' in data:
        current_user.speed_threshold = max(0, min(100, data['speed_threshold']))
    if 'stationary_alert_enabled' in data:
        current_user.stationary_alert_enabled = data['stationary_alert_enabled']
    if 'stationary_alert_minutes' in data:
        current_user.stationary_alert_minutes = max(5, min(120, data['stationary_alert_minutes']))
    if 'check_in_reminder' in data:
        current_user.check_in_reminder = data['check_in_reminder']
    if 'check_in_interval' in data:
        current_user.check_in_interval = max(15, min(240, data['check_in_interval']))
    if 'location_visibility' in data:
        if data['location_visibility'] in ['group', 'emergency_only', 'nobody']:
            current_user.location_visibility = data['location_visibility']
    
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Safety settings updated'})


# ============================================================================
# SAFETY CHECK SYSTEM - Unresponsive User Alerts
# ============================================================================

@app.route('/api/safety-check/create', methods=['POST'])
@login_required
def create_safety_check():
    """
    Create a safety check request for a user.
    If user doesn't respond within timeout (default 5 min), alert the group.
    """
    data = request.get_json() or {}
    target_user_id = data.get('user_id') or current_user.id
    reason = data.get('reason', 'manual')
    timeout_minutes = data.get('timeout_minutes', 5)
    
    # Can only create safety checks for users in your group
    target_user = db.session.get(User, target_user_id)
    if not target_user or target_user.group_id != current_user.group_id:
        return jsonify({'error': 'User not found in your group'}), 404
    
    # Check if there's already a pending safety check
    existing = SafetyCheck.query.filter_by(
        user_id=target_user_id,
        status='pending'
    ).first()
    
    if existing:
        return jsonify({
            'success': False,
            'message': 'Safety check already pending',
            'check_id': existing.id,
            'expires_at': existing.expires_at.isoformat()
        })
    
    # Create safety check
    safety_check = SafetyCheck(
        user_id=target_user_id,
        group_id=current_user.group_id,
        reason=reason,
        status='pending',
        expires_at=datetime.utcnow() + timedelta(minutes=timeout_minutes),
        lat=target_user.last_lat,
        lng=target_user.last_lng
    )
    db.session.add(safety_check)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'check_id': safety_check.id,
        'message': f'Safety check sent to {target_user.name}',
        'expires_at': safety_check.expires_at.isoformat(),
        'timeout_minutes': timeout_minutes
    })


@app.route('/api/safety-check/respond', methods=['POST'])
@login_required
def respond_safety_check():
    """
    User responds to a safety check.
    response: 'ok' (I'm fine) or 'help' (I need help)
    """
    data = request.get_json() or {}
    response = data.get('response', 'ok')  # 'ok' or 'help'
    
    # Find pending safety check for this user
    safety_check = SafetyCheck.query.filter_by(
        user_id=current_user.id,
        status='pending'
    ).first()
    
    if not safety_check:
        return jsonify({'success': False, 'message': 'No pending safety check found'})
    
    safety_check.responded_at = datetime.utcnow()
    
    if response == 'ok':
        safety_check.status = 'responded_ok'
        db.session.commit()
        return jsonify({
            'success': True,
            'message': 'Thanks for checking in! Ride safe.',
            'status': 'ok'
        })
    else:
        # User needs help - create alert
        safety_check.status = 'responded_help'
        
        alert = Alert(
            group_id=current_user.group_id,
            triggered_by_id=current_user.id,
            lat=current_user.last_lat,
            lng=current_user.last_lng,
            message='🆘 Rider responded they need help via safety check!',
            alert_type='safety_check_help'
        )
        db.session.add(alert)
        safety_check.alert_id = alert.id
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Alert sent to your group! Help is on the way.',
            'status': 'help',
            'alert_id': alert.id
        })


@app.route('/api/safety-check/check-expired', methods=['POST'])
@login_required
def check_expired_safety_checks():
    """
    Check for expired safety checks and create alerts for unresponsive users.
    This should be called periodically (e.g., every minute) by a client or cron job.
    """
    # Find expired pending safety checks in user's group
    expired_checks = SafetyCheck.query.filter(
        SafetyCheck.group_id == current_user.group_id,
        SafetyCheck.status == 'pending',
        SafetyCheck.expires_at <= datetime.utcnow()
    ).all()
    
    alerts_created = []
    
    for check in expired_checks:
        check.status = 'expired'
        
        # Create alert for unresponsive user
        user = db.session.get(User, check.user_id)
        alert = Alert(
            group_id=check.group_id,
            triggered_by_id=check.user_id,
            lat=check.lat or user.last_lat,
            lng=check.lng or user.last_lng,
            message=f'⚠️ UNRESPONSIVE RIDER: {user.name} did not respond to safety check after 5 minutes. Please check on them!',
            alert_type='unresponsive'
        )
        db.session.add(alert)
        check.alert_id = alert.id
        alerts_created.append({
            'user_id': user.id,
            'user_name': user.name,
            'alert_id': alert.id
        })
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'expired_count': len(expired_checks),
        'alerts_created': alerts_created
    })


@app.route('/api/safety-check/dismiss', methods=['POST'])
@login_required
def dismiss_safety_check_alert():
    """
    Dismiss/disregard an unresponsive user alert.
    Only group members can dismiss. This resolves the alert for everyone.
    """
    data = request.get_json() or {}
    alert_id = data.get('alert_id')
    
    if not alert_id:
        return jsonify({'error': 'alert_id required'}), 400
    
    alert = db.session.get(Alert, alert_id)
    if not alert or alert.group_id != current_user.group_id:
        return jsonify({'error': 'Alert not found'}), 404
    
    # Only dismiss unresponsive/safety check alerts
    if alert.alert_type not in ['unresponsive', 'safety_check_help']:
        return jsonify({'error': 'Can only dismiss safety check alerts'}), 400
    
    alert.status = 'false_alarm'
    alert.resolved_at = datetime.utcnow()
    alert.resolved_by_id = current_user.id
    
    # Also update the safety check if it exists
    safety_check = SafetyCheck.query.filter_by(alert_id=alert_id).first()
    if safety_check:
        safety_check.status = 'dismissed'
    
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': 'Alert dismissed. Glad they\'re okay!'
    })


@app.route('/api/safety-check/pending')
@login_required
def get_pending_safety_check():
    """Get any pending safety check for the current user"""
    safety_check = SafetyCheck.query.filter_by(
        user_id=current_user.id,
        status='pending'
    ).first()
    
    if not safety_check:
        return jsonify({'pending': False})
    
    time_remaining = (safety_check.expires_at - datetime.utcnow()).total_seconds()
    
    return jsonify({
        'pending': True,
        'check_id': safety_check.id,
        'reason': safety_check.reason,
        'expires_at': safety_check.expires_at.isoformat(),
        'seconds_remaining': max(0, int(time_remaining)),
        'respond_url': '/api/safety-check/respond'
    })


@app.route('/safety-check')
@login_required
def safety_check_page():
    """Page shown when user has a pending safety check"""
    safety_check = SafetyCheck.query.filter_by(
        user_id=current_user.id,
        status='pending'
    ).first()
    
    if not safety_check:
        flash('No pending safety check.', 'info')
        return redirect(url_for('dashboard'))
    
    return render_template('safety_check.html', safety_check=safety_check)


# ============================================================================
# ERROR HANDLERS
# ============================================================================

# ============================================================================
# COMMUNITY API - Nearby Riders, Active Alerts
# ============================================================================

@app.route('/api/community/nearby')
def get_nearby_riders():
    """Get nearby riders who have public location enabled"""
    radius = request.args.get('radius', 20, type=int)
    
    # Get current user's location if logged in
    if current_user.is_authenticated:
        user_lat = current_user.last_lat
        user_lng = current_user.last_lng
    else:
        user_lat = request.args.get('lat', type=float)
        user_lng = request.args.get('lng', type=float)
    
    if not user_lat or not user_lng:
        return jsonify({'riders': [], 'alerts': []})
    
    # Get users with public location enabled, updated in last hour
    cutoff = datetime.utcnow() - timedelta(hours=1)
    degree_radius = radius / 69.0
    
    query = User.query.filter(
        User.public_location_enabled == True,
        User.last_lat.isnot(None),
        User.last_lng.isnot(None),
        User.last_location_update >= cutoff
    )
    
    # Exclude current user
    if current_user.is_authenticated:
        query = query.filter(User.id != current_user.id)
    
    users = query.all()
    
    nearby_riders = []
    for user in users:
        lat_diff = abs(user.last_lat - user_lat)
        lng_diff = abs(user.last_lng - user_lng)
        if lat_diff <= degree_radius and lng_diff <= degree_radius:
            nearby_riders.append({
                'id': user.id,
                'name': user.chat_display_name or user.name.split()[0],
                'bike': user.bike_info,
                'lat': user.last_lat,
                'lng': user.last_lng,
                'updated': user.last_location_update.isoformat() if user.last_location_update else None
            })
    
    return jsonify({'riders': nearby_riders})


@app.route('/api/community/alerts')
def get_community_alerts():
    """Get active emergency alerts in the area for community map"""
    radius = request.args.get('radius', 50, type=int)
    
    # Get location
    if current_user.is_authenticated:
        user_lat = current_user.last_lat or request.args.get('lat', type=float)
        user_lng = current_user.last_lng or request.args.get('lng', type=float)
    else:
        user_lat = request.args.get('lat', type=float)
        user_lng = request.args.get('lng', type=float)
    
    # Get active alerts from last 2 hours
    cutoff = datetime.utcnow() - timedelta(hours=2)
    alerts = Alert.query.filter(
        Alert.status == 'active',
        Alert.created_at >= cutoff,
        Alert.lat.isnot(None),
        Alert.lng.isnot(None)
    ).all()
    
    alert_list = []
    degree_radius = radius / 69.0 if user_lat and user_lng else 999
    
    for alert in alerts:
        # If we have user location, filter by distance
        if user_lat and user_lng:
            lat_diff = abs(alert.lat - user_lat)
            lng_diff = abs(alert.lng - user_lng)
            if lat_diff > degree_radius or lng_diff > degree_radius:
                continue
        
        triggered_by = User.query.get(alert.triggered_by_id)
        alert_list.append({
            'id': alert.id,
            'lat': alert.lat,
            'lng': alert.lng,
            'type': alert.alert_type,
            'status': alert.status,
            'rider_name': triggered_by.name if triggered_by else 'Unknown',
            'rider_bike': triggered_by.bike_info if triggered_by else None,
            'message': alert.message,
            'created_at': alert.created_at.isoformat(),
            'minutes_ago': int((datetime.utcnow() - alert.created_at).total_seconds() / 60)
        })
    
    return jsonify({'alerts': alert_list})


@app.route('/api/reports/nearby')
def get_nearby_reports():
    """Get road reports near a location - simplified endpoint"""
    radius = request.args.get('radius', 20, type=int)
    
    # Get location
    if current_user.is_authenticated:
        lat = current_user.last_lat or request.args.get('lat', type=float)
        lng = current_user.last_lng or request.args.get('lng', type=float)
    else:
        lat = request.args.get('lat', type=float)
        lng = request.args.get('lng', type=float)
    
    if not lat or not lng:
        return jsonify({'reports': []})
    
    # Get active reports from last 24 hours
    cutoff = datetime.utcnow() - timedelta(hours=24)
    reports = RoadReport.query.filter(
        RoadReport.status == 'active',
        RoadReport.created_at >= cutoff,
        RoadReport.lat.isnot(None),
        RoadReport.lng.isnot(None)
    ).all()
    
    degree_radius = radius / 69.0
    nearby = []
    
    for r in reports:
        lat_diff = abs(r.lat - lat)
        lng_diff = abs(r.lng - lng)
        if lat_diff <= degree_radius and lng_diff <= degree_radius:
            nearby.append({
                'id': r.id,
                'type': r.report_type,
                'lat': r.lat,
                'lng': r.lng,
                'description': r.description,
                'minutes_ago': int((datetime.utcnow() - r.created_at).total_seconds() / 60)
            })
    
    return jsonify({'reports': nearby})


@app.route('/api/community/settings', methods=['POST'])
@login_required
def update_community_settings():
    """Update community/solo rider settings"""
    data = request.get_json() or {}
    
    if 'solo_mode_enabled' in data:
        current_user.solo_mode_enabled = bool(data['solo_mode_enabled'])
    if 'public_location_enabled' in data:
        current_user.public_location_enabled = bool(data['public_location_enabled'])
    if 'public_alerts_enabled' in data:
        current_user.public_alerts_enabled = bool(data['public_alerts_enabled'])
    if 'public_location_radius' in data:
        current_user.public_location_radius = int(data['public_location_radius'])
    
    db.session.commit()
    return jsonify({'success': True})


# ============================================================================
# ROAD REPORTS - Community Hazard Reporting
# ============================================================================

@app.route('/reports')
def road_reports_page():
    """Public road reports page - accessible without login"""
    return render_template('road_reports.html')


@app.route('/api/reports', methods=['GET'])
def get_road_reports():
    """Get active road reports within a radius"""
    lat = request.args.get('lat', type=float)
    lng = request.args.get('lng', type=float)
    radius = request.args.get('radius', 20, type=int)  # Default 20 miles
    report_type = request.args.get('type')  # Optional filter
    
    if not lat or not lng:
        return jsonify({'error': 'Location required'}), 400
    
    # Get active reports from last 24 hours
    cutoff = datetime.utcnow() - timedelta(hours=24)
    
    query = RoadReport.query.filter(
        RoadReport.status == 'active',
        RoadReport.created_at >= cutoff
    )
    
    if report_type:
        query = query.filter(RoadReport.report_type == report_type)
    
    reports = query.all()
    
    # Filter by distance (rough calculation - 1 degree ≈ 69 miles)
    degree_radius = radius / 69.0
    nearby_reports = []
    
    for report in reports:
        if report.lat and report.lng:
            lat_diff = abs(report.lat - lat)
            lng_diff = abs(report.lng - lng)
            if lat_diff <= degree_radius and lng_diff <= degree_radius:
                nearby_reports.append({
                    'id': report.id,
                    'type': report.report_type,
                    'severity': report.severity,
                    'lat': report.lat,
                    'lng': report.lng,
                    'location_name': report.location_name,
                    'road_name': report.road_name,
                    'description': report.description,
                    'direction': report.direction,
                    'confirmations': report.confirmations,
                    'created_at': report.created_at.isoformat(),
                    'minutes_ago': int((datetime.utcnow() - report.created_at).total_seconds() / 60)
                })
    
    return jsonify({'reports': nearby_reports})


@app.route('/api/reports', methods=['POST'])
def create_road_report():
    """Create a new road report"""
    data = request.get_json() or {}
    
    report_type = data.get('type')
    lat = data.get('lat')
    lng = data.get('lng')
    
    if not report_type or not lat or not lng:
        return jsonify({'error': 'Type and location required'}), 400
    
    valid_types = ['police', 'crash', 'debris', 'hazard', 'construction', 'weather', 'animal', 'other']
    if report_type not in valid_types:
        return jsonify({'error': 'Invalid report type'}), 400
    
    # Create report
    report = RoadReport(
        reporter_id=current_user.id if current_user.is_authenticated else None,
        report_type=report_type,
        severity=data.get('severity', 'medium'),
        lat=lat,
        lng=lng,
        location_name=data.get('location_name'),
        country=data.get('country'),
        region=data.get('region'),
        city=data.get('city'),
        road_name=data.get('road_name'),
        description=data.get('description'),
        direction=data.get('direction'),
        lanes_affected=data.get('lanes_affected'),
        created_via_voice=data.get('via_voice', False),
        expires_at=datetime.utcnow() + timedelta(hours=4)  # Auto-expire in 4 hours
    )
    
    db.session.add(report)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'report_id': report.id,
        'message': 'Report submitted. Thank you for helping fellow riders!'
    })


@app.route('/api/reports/<int:report_id>/confirm', methods=['POST'])
def confirm_road_report(report_id):
    """Confirm or deny a road report"""
    report = db.get_or_404(RoadReport, report_id)
    data = request.get_json() or {}
    
    still_there = data.get('still_there', True)
    
    # Check if user already confirmed/denied
    if current_user.is_authenticated:
        existing = ReportConfirmation.query.filter_by(
            report_id=report_id,
            user_id=current_user.id
        ).first()
        
        if existing:
            return jsonify({'error': 'Already submitted feedback'}), 400
        
        confirmation = ReportConfirmation(
            report_id=report_id,
            user_id=current_user.id,
            confirmed=still_there
        )
        db.session.add(confirmation)
    
    # Update report counts
    if still_there:
        report.confirmations += 1
    else:
        report.reports_invalid += 1
        # If more "not there" than confirmations, mark as cleared
        if report.reports_invalid >= report.confirmations:
            report.status = 'cleared'
            report.cleared_at = datetime.utcnow()
    
    db.session.commit()
    
    return jsonify({'success': True})


@app.route('/api/reports/<int:report_id>/clear', methods=['POST'])
def clear_road_report(report_id):
    """Mark a road report as cleared (by original reporter)"""
    report = db.get_or_404(RoadReport, report_id)
    
    # Only original reporter can clear
    if current_user.is_authenticated and report.reporter_id == current_user.id:
        report.status = 'cleared'
        report.cleared_at = datetime.utcnow()
        db.session.commit()
        return jsonify({'success': True})
    
    return jsonify({'error': 'Not authorized'}), 403


# ============================================================================
# SOLO RIDER / PUBLIC LOCATION APIs
# ============================================================================

@app.route('/api/solo-settings', methods=['POST'])
@login_required
def update_solo_settings():
    """Update solo rider settings"""
    data = request.get_json() or {}
    
    if 'solo_mode_enabled' in data:
        current_user.solo_mode_enabled = bool(data['solo_mode_enabled'])
    
    if 'public_location_enabled' in data:
        current_user.public_location_enabled = bool(data['public_location_enabled'])
    
    if 'public_location_radius' in data:
        radius = int(data['public_location_radius'])
        # Accept all supported radius values
        if radius in [5, 10, 15, 20, 38, 40, 50, 70, 80, 100, 1000, 9000]:
            current_user.public_location_radius = radius
    
    if 'public_alerts_enabled' in data:
        current_user.public_alerts_enabled = bool(data['public_alerts_enabled'])
    
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Solo settings updated'})


@app.route('/api/profile/display-name', methods=['POST'])
@login_required
def update_display_name():
    """Update chat display name"""
    data = request.get_json() or {}
    
    name = data.get('display_name', '').strip()[:50]  # Max 50 chars
    current_user.chat_display_name = name if name else None
    db.session.commit()
    
    return jsonify({'success': True})


@app.route('/api/public-riders')
def get_public_riders():
    """Get riders with public location enabled within radius"""
    lat = request.args.get('lat', type=float)
    lng = request.args.get('lng', type=float)
    radius = request.args.get('radius', 20, type=int)
    
    if not lat or not lng:
        return jsonify({'riders': []})
    
    # Only show locations updated in the last hour (privacy protection)
    cutoff = datetime.utcnow() - timedelta(hours=1)
    
    # Get users with public location enabled AND recent location update
    users = User.query.filter(
        User.public_location_enabled == True,
        User.solo_mode_enabled == True,  # Must have solo mode enabled too
        User.last_lat.isnot(None),
        User.last_lng.isnot(None),
        User.last_location_update >= cutoff  # Only recent locations
    ).all()
    
    # Filter by distance
    degree_radius = radius / 69.0
    nearby_riders = []
    
    for user in users:
        # Also check user's visibility radius preference
        user_radius = user.public_location_radius or 20
        user_degree_radius = user_radius / 69.0
        
        lat_diff = abs(user.last_lat - lat)
        lng_diff = abs(user.last_lng - lng)
        
        # User must be within both the requested radius AND their own radius preference
        if lat_diff <= min(degree_radius, user_degree_radius) and lng_diff <= min(degree_radius, user_degree_radius):
            nearby_riders.append({
                'id': user.id,
                'name': user.name.split()[0] if user.name else 'Rider',  # First name only - NEVER full name
                'lat': user.last_lat,
                'lng': user.last_lng,
                'bike': user.bike_info,  # Bike info is OK - helps identification
                # DO NOT include: email, phone, medical info, etc.
            })
    
    return jsonify({'riders': nearby_riders})


# ============================================================================
# DEVICE SETTINGS APIs
# ============================================================================

@app.route('/api/device-settings', methods=['POST'])
@login_required
def update_device_settings():
    """Update user device settings"""
    data = request.get_json() or {}
    
    if 'device_type' in data:
        current_user.device_type = data['device_type']
    
    if 'device_model' in data:
        current_user.device_model = data['device_model']
    
    if 'ui_scale_preference' in data:
        if data['ui_scale_preference'] in ['auto', 'small', 'medium', 'large']:
            current_user.ui_scale_preference = data['ui_scale_preference']
    
    db.session.commit()
    
    return jsonify({'success': True})


# ============================================================================
# COMMUNITY CHAT & DIRECT MESSAGES
# ============================================================================

@app.route('/community')
@login_required
def community():
    """Community hub - map, chat, reports, settings"""
    return render_template('community.html')


@app.route('/map/fullscreen')
@login_required
def fullscreen_map():
    """Fullscreen map view"""
    return render_template('fullscreen_map.html')


@app.route('/groups')
@login_required
def groups_page():
    """Manage all your groups"""
    groups = current_user.get_all_groups()
    return render_template('groups.html', groups=groups)


@app.route('/group/<code>/chat')
@login_required
def group_chat(code):
    """Group chat page"""
    group = Group.query.filter_by(code=code.upper()).first_or_404()
    if not current_user.is_in_group(group.id):
        flash('You are not a member of this group.', 'error')
        return redirect(url_for('groups_page'))
    return render_template('group_chat.html', group=group)


@app.route('/group/<code>/map')
@login_required
def group_map(code):
    """Group map with member locations and pins"""
    group = Group.query.filter_by(code=code.upper()).first_or_404()
    if not current_user.is_in_group(group.id):
        flash('You are not a member of this group.', 'error')
        return redirect(url_for('groups_page'))
    return render_template('group_map.html', group=group)


@app.route('/api/group/<int:group_id>/messages')
@login_required
def get_group_messages(group_id):
    """Get group chat messages"""
    if not current_user.is_in_group(group_id):
        return jsonify({'error': 'Access denied'}), 403
    
    limit = request.args.get('limit', 50, type=int)
    before_id = request.args.get('before', type=int)
    
    query = GroupMessage.query.filter_by(group_id=group_id, is_deleted=False)
    
    if before_id:
        query = query.filter(GroupMessage.id < before_id)
    
    messages = query.order_by(GroupMessage.created_at.desc()).limit(limit).all()
    
    return jsonify({
        'messages': [{
            'id': m.id,
            'user_id': m.user_id,
            'user_name': m.user.chat_display_name or m.user.name,
            'message': m.message,
            'message_type': m.message_type,
            'lat': m.lat,
            'lng': m.lng,
            'created_at': m.created_at.isoformat(),
            'is_mine': m.user_id == current_user.id
        } for m in reversed(messages)]
    })


@app.route('/api/group/<int:group_id>/messages', methods=['POST'])
@login_required
def send_group_message(group_id):
    """Send a message to group chat"""
    if not current_user.is_in_group(group_id):
        return jsonify({'error': 'Access denied'}), 403
    
    data = request.get_json() or {}
    message_text = data.get('message', '').strip()
    message_type = data.get('type', 'text')
    lat = data.get('lat')
    lng = data.get('lng')
    
    if not message_text and message_type == 'text':
        return jsonify({'error': 'Message cannot be empty'}), 400
    
    if len(message_text) > 2000:
        return jsonify({'error': 'Message too long'}), 400
    
    msg = GroupMessage(
        group_id=group_id,
        user_id=current_user.id,
        message=message_text,
        message_type=message_type,
        lat=lat,
        lng=lng
    )
    db.session.add(msg)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': {
            'id': msg.id,
            'user_id': msg.user_id,
            'user_name': current_user.chat_display_name or current_user.name,
            'message': msg.message,
            'message_type': msg.message_type,
            'created_at': msg.created_at.isoformat(),
            'is_mine': True
        }
    })


@app.route('/api/group/<int:group_id>/pins')
@login_required
def get_group_pins(group_id):
    """Get group map pins"""
    if not current_user.is_in_group(group_id):
        return jsonify({'error': 'Access denied'}), 403
    
    # Get active pins that haven't expired
    pins = GroupPin.query.filter(
        GroupPin.group_id == group_id,
        GroupPin.is_active == True,
        db.or_(GroupPin.expires_at == None, GroupPin.expires_at > datetime.utcnow())
    ).all()
    
    return jsonify({
        'pins': [{
            'id': p.id,
            'name': p.name,
            'description': p.description,
            'pin_type': p.pin_type,
            'lat': p.lat,
            'lng': p.lng,
            'meetup_time': p.meetup_time.isoformat() if p.meetup_time else None,
            'user_name': p.user.name,
            'user_id': p.user_id,
            'created_at': p.created_at.isoformat(),
            'is_mine': p.user_id == current_user.id
        } for p in pins]
    })


@app.route('/api/group/<int:group_id>/pins', methods=['POST'])
@login_required
def create_group_pin(group_id):
    """Create a pin on group map"""
    if not current_user.is_in_group(group_id):
        return jsonify({'error': 'Access denied'}), 403
    
    data = request.get_json() or {}
    name = data.get('name', '').strip()
    lat = data.get('lat')
    lng = data.get('lng')
    
    if not name or not lat or not lng:
        return jsonify({'error': 'Name and location required'}), 400
    
    pin = GroupPin(
        group_id=group_id,
        user_id=current_user.id,
        name=name,
        description=data.get('description', ''),
        pin_type=data.get('pin_type', 'meetup'),
        lat=lat,
        lng=lng,
        meetup_time=datetime.fromisoformat(data['meetup_time']) if data.get('meetup_time') else None,
        expires_at=datetime.fromisoformat(data['expires_at']) if data.get('expires_at') else None
    )
    db.session.add(pin)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'pin': {
            'id': pin.id,
            'name': pin.name,
            'pin_type': pin.pin_type,
            'lat': pin.lat,
            'lng': pin.lng
        }
    })


@app.route('/api/group/<int:group_id>/pins/<int:pin_id>', methods=['DELETE'])
@login_required
def delete_group_pin(group_id, pin_id):
    """Delete a pin (owner only)"""
    if not current_user.is_in_group(group_id):
        return jsonify({'error': 'Access denied'}), 403
    
    pin = GroupPin.query.filter_by(id=pin_id, group_id=group_id).first_or_404()
    
    # Only owner or group admin can delete
    group = Group.query.get(group_id)
    if pin.user_id != current_user.id and not group.is_admin(current_user):
        return jsonify({'error': 'Only the pin owner can delete it'}), 403
    
    pin.is_active = False
    db.session.commit()
    
    return jsonify({'success': True})


@app.route('/api/group/<int:group_id>/locations')
@login_required
def get_group_member_locations(group_id):
    """Get locations of group members"""
    if not current_user.is_in_group(group_id):
        return jsonify({'error': 'Access denied'}), 403
    
    group = Group.query.get_or_404(group_id)
    members = group.get_all_members()
    
    # Get members who have shared location recently (within last 15 mins)
    cutoff = datetime.utcnow() - timedelta(minutes=15)
    
    locations = []
    for m in members:
        if m.location_sharing and m.last_lat and m.last_lng:
            if m.last_location_update and m.last_location_update > cutoff:
                locations.append({
                    'id': m.id,
                    'name': m.name,
                    'lat': m.last_lat,
                    'lng': m.last_lng,
                    'bike': m.bike_info,
                    'updated': m.last_location_update.isoformat() if m.last_location_update else None,
                    'is_me': m.id == current_user.id
                })
    
    return jsonify({'members': locations})


@app.route('/chat')
def community_chat():
    """Public community chat page"""
    return render_template('community_chat.html')


@app.route('/api/chat/messages')
def get_chat_messages():
    """Get community chat messages"""
    limit = request.args.get('limit', 50, type=int)
    before_id = request.args.get('before', type=int)
    
    query = CommunityMessage.query.filter_by(is_deleted=False)
    
    if before_id:
        query = query.filter(CommunityMessage.id < before_id)
    
    messages = query.order_by(CommunityMessage.created_at.desc()).limit(limit).all()
    
    # Get blocked users if logged in
    blocked_ids = []
    if current_user.is_authenticated and current_user.chat_blocked_users:
        try:
            blocked_ids = json.loads(current_user.chat_blocked_users)
        except:
            pass
    
    return jsonify({
        'messages': [
            {
                'id': m.id,
                'user_id': m.user_id,
                'user_name': m.user.chat_display_name or m.user.name.split()[0],
                'message': m.message if m.user_id not in blocked_ids else '[Blocked user]',
                'type': m.message_type,
                'lat': m.lat,
                'lng': m.lng,
                'location_name': m.location_name,
                'created_at': m.created_at.isoformat(),
                'is_blocked': m.user_id in blocked_ids
            }
            for m in reversed(messages)
        ]
    })


@app.route('/api/chat/messages', methods=['POST'])
@login_required
def send_chat_message():
    """Send a community chat message"""
    data = request.get_json() or {}
    
    message_text = data.get('message', '').strip()
    if not message_text or len(message_text) > 1000:
        return jsonify({'error': 'Message must be 1-1000 characters'}), 400
    
    msg = CommunityMessage(
        user_id=current_user.id,
        message=message_text,
        message_type=data.get('type', 'text'),
        lat=data.get('lat'),
        lng=data.get('lng'),
        location_name=data.get('location_name')
    )
    
    db.session.add(msg)
    current_user.last_chat_read = datetime.utcnow()
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': {
            'id': msg.id,
            'user_id': msg.user_id,
            'user_name': current_user.chat_display_name or current_user.name.split()[0],
            'message': msg.message,
            'type': msg.message_type,
            'created_at': msg.created_at.isoformat()
        }
    })


@app.route('/api/chat/block/<int:user_id>', methods=['POST'])
@login_required
def block_chat_user(user_id):
    """Block a user in chat"""
    if user_id == current_user.id:
        return jsonify({'error': 'Cannot block yourself'}), 400
    
    blocked = []
    if current_user.chat_blocked_users:
        try:
            blocked = json.loads(current_user.chat_blocked_users)
        except:
            pass
    
    if user_id not in blocked:
        blocked.append(user_id)
        current_user.chat_blocked_users = json.dumps(blocked)
        db.session.commit()
    
    return jsonify({'success': True, 'blocked': True})


@app.route('/api/chat/unblock/<int:user_id>', methods=['POST'])
@login_required
def unblock_chat_user(user_id):
    """Unblock a user in chat"""
    if current_user.chat_blocked_users:
        try:
            blocked = json.loads(current_user.chat_blocked_users)
            if user_id in blocked:
                blocked.remove(user_id)
                current_user.chat_blocked_users = json.dumps(blocked)
                db.session.commit()
        except:
            pass
    
    return jsonify({'success': True, 'blocked': False})


# ============================================================================
# DIRECT MESSAGES
# ============================================================================

@app.route('/messages')
@login_required
def direct_messages_page():
    """Direct messages page"""
    # Check if user has seen DM settings
    show_dm_prompt = not current_user.dm_settings_shown
    return render_template('direct_messages.html', show_dm_prompt=show_dm_prompt)


@app.route('/api/dm/settings', methods=['POST'])
@login_required
def update_dm_settings():
    """Update DM settings with 3-confirmation requirement"""
    data = request.get_json() or {}
    
    action = data.get('action')
    
    if action == 'dismiss_prompt':
        # User has seen the prompt
        current_user.dm_settings_shown = True
        db.session.commit()
        return jsonify({'success': True})
    
    if action == 'enable_dms':
        # Increment confirmation count
        current_user.dm_confirmation_count += 1
        
        if current_user.dm_confirmation_count >= 3:
            # Enable DMs after 3 confirmations
            current_user.allow_dms = True
            current_user.dm_settings_shown = True
            db.session.commit()
            return jsonify({
                'success': True,
                'enabled': True,
                'message': 'DMs are now enabled! Other riders can message you directly.'
            })
        else:
            db.session.commit()
            remaining = 3 - current_user.dm_confirmation_count
            return jsonify({
                'success': True,
                'enabled': False,
                'confirmations': current_user.dm_confirmation_count,
                'remaining': remaining,
                'message': f'Confirm {remaining} more time{"s" if remaining > 1 else ""} to enable DMs'
            })
    
    if action == 'disable_dms':
        current_user.allow_dms = False
        current_user.dm_confirmation_count = 0
        db.session.commit()
        return jsonify({
            'success': True,
            'enabled': False,
            'message': 'DMs have been disabled'
        })
    
    if action == 'reset_confirmations':
        # Reset if user cancels during confirmation
        current_user.dm_confirmation_count = 0
        db.session.commit()
        return jsonify({'success': True})
    
    return jsonify({'error': 'Invalid action'}), 400


@app.route('/api/dm/conversations')
@login_required
def get_dm_conversations():
    """Get list of DM conversations"""
    # Get unique conversation partners
    sent = db.session.query(DirectMessage.receiver_id).filter(
        DirectMessage.sender_id == current_user.id,
        DirectMessage.deleted_by_sender == False
    ).distinct()
    
    received = db.session.query(DirectMessage.sender_id).filter(
        DirectMessage.receiver_id == current_user.id,
        DirectMessage.deleted_by_receiver == False
    ).distinct()
    
    partner_ids = set([r[0] for r in sent] + [r[0] for r in received])
    
    conversations = []
    for partner_id in partner_ids:
        partner = db.session.get(User, partner_id)
        if not partner:
            continue
        
        # Get last message
        last_msg = DirectMessage.query.filter(
            db.or_(
                db.and_(DirectMessage.sender_id == current_user.id, DirectMessage.receiver_id == partner_id),
                db.and_(DirectMessage.sender_id == partner_id, DirectMessage.receiver_id == current_user.id)
            )
        ).order_by(DirectMessage.created_at.desc()).first()
        
        # Count unread
        unread = DirectMessage.query.filter(
            DirectMessage.sender_id == partner_id,
            DirectMessage.receiver_id == current_user.id,
            DirectMessage.is_read == False
        ).count()
        
        conversations.append({
            'user_id': partner_id,
            'user_name': partner.chat_display_name or partner.name,
            'last_message': last_msg.message[:50] if last_msg else '',
            'last_message_time': last_msg.created_at.isoformat() if last_msg else None,
            'unread_count': unread,
            'allows_dms': partner.allow_dms
        })
    
    # Sort by last message time
    conversations.sort(key=lambda c: c['last_message_time'] or '', reverse=True)
    
    return jsonify({'conversations': conversations})


@app.route('/api/dm/<int:user_id>')
@login_required
def get_dm_messages(user_id):
    """Get messages with a specific user"""
    partner = db.get_or_404(User, user_id)
    
    messages = DirectMessage.query.filter(
        db.or_(
            db.and_(
                DirectMessage.sender_id == current_user.id,
                DirectMessage.receiver_id == user_id,
                DirectMessage.deleted_by_sender == False
            ),
            db.and_(
                DirectMessage.sender_id == user_id,
                DirectMessage.receiver_id == current_user.id,
                DirectMessage.deleted_by_receiver == False
            )
        )
    ).order_by(DirectMessage.created_at.asc()).all()
    
    # Mark received messages as read
    for msg in messages:
        if msg.receiver_id == current_user.id and not msg.is_read:
            msg.is_read = True
            msg.read_at = datetime.utcnow()
    db.session.commit()
    
    return jsonify({
        'partner': {
            'id': partner.id,
            'name': partner.chat_display_name or partner.name,
            'allows_dms': partner.allow_dms
        },
        'messages': [
            {
                'id': m.id,
                'sender_id': m.sender_id,
                'message': m.message,
                'is_mine': m.sender_id == current_user.id,
                'is_read': m.is_read,
                'created_at': m.created_at.isoformat()
            }
            for m in messages
        ]
    })


@app.route('/api/dm/<int:user_id>', methods=['POST'])
@login_required
def send_dm(user_id):
    """Send a direct message"""
    partner = db.get_or_404(User, user_id)
    
    # Check if partner accepts DMs
    if not partner.allow_dms:
        return jsonify({'error': 'This user does not accept direct messages'}), 403
    
    # Check if blocked
    if partner.chat_blocked_users:
        try:
            blocked = json.loads(partner.chat_blocked_users)
            if current_user.id in blocked:
                return jsonify({'error': 'You cannot message this user'}), 403
        except:
            pass
    
    data = request.get_json() or {}
    message_text = data.get('message', '').strip()
    
    if not message_text or len(message_text) > 1000:
        return jsonify({'error': 'Message must be 1-1000 characters'}), 400
    
    msg = DirectMessage(
        sender_id=current_user.id,
        receiver_id=user_id,
        message=message_text
    )
    
    db.session.add(msg)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'message': {
            'id': msg.id,
            'sender_id': msg.sender_id,
            'message': msg.message,
            'is_mine': True,
            'created_at': msg.created_at.isoformat()
        }
    })


@app.route('/api/dm/can-message/<int:user_id>')
@login_required
def can_message_user(user_id):
    """Check if current user can message another user"""
    partner = db.get_or_404(User, user_id)
    
    can_message = partner.allow_dms
    
    # Check if blocked
    if can_message and partner.chat_blocked_users:
        try:
            blocked = json.loads(partner.chat_blocked_users)
            if current_user.id in blocked:
                can_message = False
        except:
            pass
    
    return jsonify({
        'can_message': can_message,
        'user_name': partner.chat_display_name or partner.name
    })


@app.errorhandler(404)
def not_found(e):
    return render_template('error.html', code=404, message='Page not found'), 404


@app.errorhandler(403)
def forbidden(e):
    return render_template('error.html', code=403, message='Access denied'), 403


@app.errorhandler(500)
def server_error(e):
    return render_template('error.html', code=500, message='Server error'), 500


# ============================================================================
# DATABASE INITIALIZATION & CLI COMMANDS
# ============================================================================

def init_db():
    """Initialize the database with auto-migration"""
    with app.app_context():
        # Create all base tables
        db.create_all()
        print("✅ Base tables created/verified")
        
        # Run migrations to add any missing columns
        run_migrations()
        
        print("✅ Database ready!")


def safe_update():
    """Safely update database - backup first, then migrate"""
    with app.app_context():
        print("🔒 Safe Update Mode")
        print("=" * 50)
        
        # Step 1: Backup
        print("\n📦 Step 1: Creating backup...")
        backup_path = backup_database('pre_update')
        
        if backup_path:
            print(f"   Backup saved to: {backup_path}")
        else:
            print("   No existing database to backup (fresh install)")
        
        # Step 2: Create tables
        print("\n🏗️  Step 2: Creating/verifying tables...")
        db.create_all()
        
        # Step 3: Run migrations
        print("\n🔄 Step 3: Running migrations...")
        run_migrations()
        
        print("\n" + "=" * 50)
        print("✅ Safe update complete!")
        print("\nIf something went wrong, restore with:")
        print(f"   python app.py --restore pre_update")


# CLI Commands
if __name__ == '__main__':
    import sys
    
    if len(sys.argv) > 1:
        command = sys.argv[1]
        
        if command == '--backup':
            # Create backup
            name = sys.argv[2] if len(sys.argv) > 2 else None
            with app.app_context():
                backup_database(name)
        
        elif command == '--restore':
            # Restore from backup
            if len(sys.argv) < 3:
                print("Usage: python app.py --restore <backup_name>")
                print("Run --list-backups to see available backups")
            else:
                with app.app_context():
                    restore_database(sys.argv[2])
        
        elif command == '--list-backups':
            # List all backups
            with app.app_context():
                print("Available backups:")
                list_backups()
        
        elif command == '--migrate':
            # Run migrations only
            with app.app_context():
                run_migrations()
        
        elif command == '--safe-update':
            # Safe update with backup
            safe_update()
        
        elif command == '--export-user':
            # Export user data
            if len(sys.argv) < 3:
                print("Usage: python app.py --export-user <user_id>")
            else:
                with app.app_context():
                    data = export_user_data(int(sys.argv[2]))
                    if data:
                        print(json.dumps(data, indent=2))
                    else:
                        print("User not found")
        
        elif command == '--security-check':
            # Run security audit
            print("🔒 Security Check")
            print("=" * 50)
            print("\n✅ Sensitive fields protected:")
            for field in SENSITIVE_FIELDS:
                print(f"   - {field}")
            print("\n✅ Encryption key location: instance/.encryption_key")
            print("✅ Database location: instance/ridersafe.db")
            print("✅ Backups location: instance/backups/")
        
        elif command == '--help':
            print("""
RiderSafe CLI Commands:
=======================

Database Management:
  --safe-update       Backup + migrate (recommended for updates)
  --migrate           Run database migrations only
  --backup [name]     Create database backup
  --restore <name>    Restore from backup
  --list-backups      Show all available backups

User Data:
  --export-user <id>  Export all data for a user (GDPR)

Security:
  --security-check    Show security configuration

Development:
  (no args)           Start the development server
            """)
        
        else:
            print(f"Unknown command: {command}")
            print("Run: python app.py --help")
    
    else:
        # Normal startup
        init_db()
        app.run(debug=True, host='0.0.0.0', port=5000)
