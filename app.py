"""
RiderSafe - Rider Emergency Contact & Safety Platform
Flask application with user authentication, group management, and emergency features
"""

import os
import secrets
import string
from datetime import datetime, timedelta
from functools import wraps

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

class Group(db.Model):
    """Riding group model"""
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    code = db.Column(db.String(8), unique=True, nullable=False)
    invite_token = db.Column(db.String(64), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    
    members = db.relationship('User', backref='group', lazy='dynamic',
                             foreign_keys='User.group_id')
    alerts = db.relationship('Alert', backref='group', lazy='dynamic')
    
    def generate_invite_link(self, base_url):
        return f"{base_url}/join/{self.invite_token}"


class User(UserMixin, db.Model):
    """User model with emergency contact info"""
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20))
    bike_info = db.Column(db.String(200))  # e.g., "2023 Yamaha MT-07 - Red"
    blood_type = db.Column(db.String(10))
    medical_notes = db.Column(db.Text)
    
    group_id = db.Column(db.Integer, db.ForeignKey('group.id'))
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
    status = db.Column(db.String(20), default='active')  # active, resolved, false_alarm
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    resolved_at = db.Column(db.DateTime)
    resolved_by_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    
    triggered_by = db.relationship('User', foreign_keys=[triggered_by_id],
                                   backref='triggered_alerts')
    resolved_by = db.relationship('User', foreign_keys=[resolved_by_id])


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
    return User.query.get(int(user_id))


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
    """User login"""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        email = request.form.get('email', '').lower().strip()
        password = request.form.get('password', '')
        remember = request.form.get('remember', False)
        
        user = User.query.filter_by(email=email).first()
        
        if user and user.check_password(password):
            login_user(user, remember=True)
            session.permanent = True
            
            next_page = request.args.get('next')
            if next_page:
                return redirect(next_page)
            return redirect(url_for('dashboard'))
        
        flash('Invalid email or password.', 'error')
    
    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    """User logout"""
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))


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
        current_user.blood_type = request.form.get('blood_type', '').strip()
        current_user.medical_notes = request.form.get('medical_notes', '').strip()
        current_user.location_sharing = request.form.get('location_sharing') == 'on'
        
        db.session.commit()
        flash('Profile updated successfully!', 'success')
        return redirect(url_for('profile'))
    
    return render_template('profile.html')


# ============================================================================
# ROUTES - GROUPS
# ============================================================================

@app.route('/create-group', methods=['GET', 'POST'])
@login_required
def create_group():
    """Create a new riding group"""
    if current_user.group:
        flash('You are already in a group. Leave it first to create a new one.', 'warning')
        return redirect(url_for('group_settings'))
    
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
        
        current_user.group = group
        current_user.is_group_admin = True
        db.session.commit()
        
        flash(f'Group "{name}" created! Share the invite link with your riders.', 'success')
        return redirect(url_for('group_settings'))
    
    return render_template('create_group.html')


@app.route('/join/<token>', methods=['GET', 'POST'])
def join_group(token):
    """Join a group via invite link"""
    group = Group.query.filter_by(invite_token=token).first_or_404()
    
    if not current_user.is_authenticated:
        session['pending_invite'] = token
        flash('Please log in or create an account to join the group.', 'info')
        return redirect(url_for('login'))
    
    if current_user.group:
        if current_user.group_id == group.id:
            flash('You are already a member of this group.', 'info')
        else:
            flash('You are already in a different group. Leave it first to join this one.', 'warning')
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        code = request.form.get('code', '').upper().strip()
        
        if code != group.code:
            flash('Invalid group code.', 'error')
            return render_template('join_group.html', group=group, token=token)
        
        current_user.group = group
        db.session.commit()
        
        flash(f'Welcome to {group.name}!', 'success')
        return redirect(url_for('dashboard'))
    
    return render_template('join_group.html', group=group, token=token)


@app.route('/group/settings')
@login_required
def group_settings():
    """Group settings and invite management"""
    if not current_user.group:
        flash('You are not in any group.', 'warning')
        return redirect(url_for('create_group'))
    
    members = User.query.filter_by(group_id=current_user.group_id).all()
    base_url = request.host_url.rstrip('/')
    invite_link = current_user.group.generate_invite_link(base_url)
    
    return render_template('group_settings.html',
                          members=members,
                          invite_link=invite_link)


@app.route('/group/leave', methods=['POST'])
@login_required
def leave_group():
    """Leave current group"""
    if not current_user.group:
        return redirect(url_for('dashboard'))
    
    group = current_user.group
    current_user.group = None
    current_user.is_group_admin = False
    db.session.commit()
    
    # Check if group is empty and delete if so
    if group.members.count() == 0:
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
    
    contacts = EmergencyContact.query.filter_by(
        user_id=rider.id
    ).order_by(EmergencyContact.is_primary.desc()).all()
    
    return render_template('rider_info.html', rider=rider, contacts=contacts)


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
    """Get all group members' locations"""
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


@app.route('/alert', methods=['GET', 'POST'])
@login_required
def trigger_alert():
    """Trigger a rider down alert"""
    if not current_user.group:
        flash('You must be in a group to trigger alerts.', 'warning')
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        lat = request.form.get('lat', type=float)
        lng = request.form.get('lng', type=float)
        message = request.form.get('message', '').strip()
        
        alert = Alert(
            group_id=current_user.group_id,
            triggered_by_id=current_user.id,
            lat=lat,
            lng=lng,
            message=message
        )
        db.session.add(alert)
        db.session.commit()
        
        flash('ALERT TRIGGERED! Your group has been notified.', 'danger')
        return redirect(url_for('alert_detail', alert_id=alert.id))
    
    return render_template('trigger_alert.html')


@app.route('/alert/<int:alert_id>')
@login_required
def alert_detail(alert_id):
    """View alert details"""
    alert = Alert.query.filter_by(id=alert_id).first_or_404()
    
    if not current_user.group or alert.group_id != current_user.group_id:
        abort(403)
    
    rider = User.query.get(alert.triggered_by_id)
    contacts = EmergencyContact.query.filter_by(
        user_id=rider.id
    ).order_by(EmergencyContact.is_primary.desc()).all()
    
    return render_template('alert_detail.html',
                          alert=alert,
                          rider=rider,
                          contacts=contacts)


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
    """PWA manifest"""
    return jsonify({
        "name": "RiderSafe",
        "short_name": "RiderSafe",
        "description": "Rider Emergency Contact & Safety Platform",
        "start_url": "/dashboard",
        "display": "standalone",
        "background_color": "#0a0a0a",
        "theme_color": "#ff4400",
        "orientation": "portrait",
        "icons": [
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
        ]
    })


@app.route('/sw.js')
def service_worker():
    """Service worker for PWA"""
    return app.send_static_file('sw.js'), 200, {'Content-Type': 'application/javascript'}


# ============================================================================
# ERROR HANDLERS
# ============================================================================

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
# DATABASE INITIALIZATION
# ============================================================================

def init_db():
    """Initialize the database"""
    with app.app_context():
        db.create_all()
        print("Database initialized!")


if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)
