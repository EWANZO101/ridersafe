# 🏍️ RiderSafe - Emergency Contact & Safety Platform

A fast, mobile-first Flask web application designed for motorcycle riders to safely store and share emergency contact information within trusted riding groups.

![RiderSafe](static/icons/icon-192.png)

## Features

- **🔒 Secure Group-Based Access** - Create private riding groups with invite links and codes
- **👤 Individual User Accounts** - Each rider has their own profile within the group
- **📞 Emergency Contacts** - Store ICE contacts with one-tap calling
- **📍 Live GPS Location** - Share your location with group members in real-time
- **🚨 Rider Down Alerts** - Trigger instant emergency alerts with your location
- **📱 PWA Support** - Install on iPhone/Android home screen, works offline
- **🌙 Dark Theme UI** - Clean interface built with Flowbite & TailwindCSS

## Quick Start

### ⚠️ Database Reset Required After Updates

If you see errors like `no such column: user.xxx` or `no such column: alert.alert_type`, you need to delete the old database:

```bash
rm -rf instance/ridersafe.db
python app.py  # Will recreate with new schema
```

This is required when updating to a new version with new database fields.

## Community Road Reports

Help fellow riders by reporting hazards on the road. **No login required** to view or submit reports!

### Report Types
| Type | Icon | Description |
|------|------|-------------|
| Police | 🚔 | Speed traps, checkpoints |
| Crash | 💥 | Accidents on road |
| Debris | ⚠️ | Objects on road |
| Hazard | 🚧 | General hazards |
| Construction | 🏗️ | Road works |
| Weather | 🌧️ | Ice, flooding, fog |
| Animal | 🦌 | Wildlife on road |
| Other | 📍 | Anything else |

### Features
- Quick report buttons for instant submission
- Voice reporting (Siri, Google Assistant, Web Speech API)
- Severity levels: Low, Medium, High, Critical
- Direction and lane information
- Confirmation system (👍 still there / Gone?)
- Auto-expire after 4 hours
- Radius filter: 5-100+ miles

### Voice Commands
Say things like:
- "Police on the A1"
- "Crash on the motorway"
- "Debris in the road"

### API Endpoints
- `GET /api/reports?lat=X&lng=Y&radius=20` - Get reports near location
- `POST /api/reports` - Create new report
- `POST /api/reports/<id>/confirm` - Confirm/deny report
- `GET /reports` - Web page for reports

## Solo Rider Mode

For riders without a group, these settings help you stay safe:

### Settings
| Setting | Description |
|---------|-------------|
| Solo Mode | Enable solo rider features |
| Public Location | Share your location with nearby riders (optional) |
| Visibility Radius | 5/10/15/20/30/40/50/70/80/100/1000/9000 miles |
| Public Alerts | Alert ALL nearby riders on crash (optional) |

### How It Works
1. Enable Solo Mode in Profile
2. Optionally share your public location
3. Set how far you want to be visible
4. If you crash with public alerts on, all riders within your radius get notified

### Privacy
- Nothing is forced - all options are toggleable
- Your alerts only go public if you enable it
- Other riders only see your first name and bike

## Device Compatibility

RiderSafe works on all devices with auto-sizing:

### Supported Devices
- 📱 iPhone (iOS 12+)
- 🤖 Android (Chrome, Firefox)
- 📟 iPad / Tablets
- 💻 PC (Windows, Linux)
- 🖥️ Mac (Safari, Chrome)

### Display Settings
First-time visitors see a display settings prompt:
- "Looks Great!" - Use auto sizing
- "Adjust Size..." - Choose small/medium/large

Settings stored in localStorage and user profile.

### Device Selection on Signup
Users can select their device type:
- iPhone, Android, iPad, Tablet, PC, Mac

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Run the Application

```bash
python app.py
```

### 3. Access the App

Open your browser to: **http://localhost:5000**

### Resetting the Database

If you get database errors after an update (missing columns), delete the old database:

```bash
rm -rf instance/ridersafe.db
python app.py  # Will recreate the database
```

## Usage Guide

### Creating a Group

1. Register for an account
2. Click "Create a Group" on the dashboard
3. Enter a name for your riding group
4. Share the invite link and 6-character code with your crew

### Joining a Group

1. Receive an invite link from a group admin
2. Click the link or go to the join URL
3. Enter the group code provided by the admin
4. You're now part of the group!

### Adding Emergency Contacts

1. Go to "Contacts" in the bottom navigation
2. Tap the + button to add a new contact
3. Enter name, phone, and relationship
4. Mark as "Primary" for the first contact shown in emergencies

### Using the Live Map

1. Enable location sharing in your profile settings
2. Open the "Map" tab to see all group members' locations
3. Positions update every 15 seconds

### Triggering a Rider Down Alert

1. Tap the **SOS** button in the center of the navigation
2. Your location will be captured automatically
3. Add an optional message about the situation
4. Confirm to send the alert to your entire group

### Viewing Alerts

When a group member triggers an alert:
- All members see a prominent notification on their dashboard
- Click the alert to see:
  - Rider's last known location on a map
  - Rider's phone number and bike info
  - Medical information (blood type, allergies)
  - All emergency contacts with tap-to-call

## PWA Installation

### iPhone/iPad

1. Open the app in Safari
2. Tap the Share button
3. Select "Add to Home Screen"
4. The app will work like a native app!

### Android

1. Open the app in Chrome
2. Tap the menu (⋮)
3. Select "Add to Home Screen" or "Install App"

### Desktop (Chrome/Edge)

1. Look for the install icon in the address bar
2. Click to install as a desktop app

## Siri Shortcuts Integration (iPhone)

RiderSafe supports **Siri voice commands** to trigger emergency alerts hands-free!

### Quick Setup

1. Open the **Shortcuts** app on your iPhone
2. Create a new shortcut
3. Add "Open URL" action
4. Enter: `https://your-domain.com/quick-alert?confirm=1`
5. Name it "Rider Down"

Now say **"Hey Siri, Rider Down"** to instantly alert your group!

### API Endpoints for Shortcuts

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/quick-alert` | GET/POST | Quick alert page with confirmation |
| `/quick-alert?confirm=1` | GET | Auto-triggers alert immediately |
| `/api/quick-alert` | POST | JSON API for advanced shortcuts |

### Advanced Shortcut with Location

For shortcuts that include your GPS location:
1. Add "Get Current Location" action
2. Add "Get Contents of URL" action
3. Set Method to POST
4. URL: `https://your-domain.com/api/quick-alert`
5. Body (JSON): `{"lat": [latitude], "lng": [longitude]}`

## Project Structure

```
rider-safety/
├── app.py              # Flask application with all routes
├── requirements.txt    # Python dependencies
├── static/
│   ├── sw.js          # Service worker for PWA
│   └── icons/         # PWA icons (192x192, 512x512)
└── templates/
    ├── base.html      # Base template with navigation
    ├── index.html     # Landing page
    ├── login.html     # Login form
    ├── register.html  # Registration form
    ├── dashboard.html # Main dashboard
    ├── profile.html   # User profile/settings
    ├── contacts.html  # Emergency contacts list
    ├── add_contact.html
    ├── edit_contact.html
    ├── create_group.html
    ├── join_group.html
    ├── group_settings.html
    ├── rider_info.html     # View another rider's info
    ├── map.html            # Live location map
    ├── trigger_alert.html  # SOS alert page
    ├── alert_detail.html   # Alert view with contacts
    └── error.html          # Error pages
```

## Database Models

- **User** - Rider accounts with comprehensive profile:
  - Basic Info: name, phone, bike details
  - Physical Info: date of birth, height, weight, blood type
  - Allergies: medication, food, environmental
  - Medical Conditions: diagnoses, current medications, notes
  - Medical Directives: organ donor status, DNR status
  - Health Insurance: provider, policy, physician info
  - Bike Insurance: provider, policy, claims phone
  - Recovery: roadside assistance, license plate, VIN
  - Settings: location sharing, push notifications
- **Group** - Riding groups with invite codes
- **EmergencyContact** - ICE contacts for each user
- **Alert** - Rider down alerts with location data

## Medical & Recovery Information

### Medical Fields
| Category | Fields |
|----------|--------|
| **Physical** | Date of Birth, Height, Weight, Blood Type |
| **Allergies** | Drug/Medication, Food, Environmental |
| **Conditions** | Medical Conditions, Current Medications, Notes |
| **Directives** | Organ Donor Status, DNR Status |
| **Health Insurance** | Provider, Policy Number, Physician, Phone |

### Bike Recovery Fields
| Field | Description |
|-------|-------------|
| **Bike Insurance** | Provider, Policy Number, Claims Phone |
| **Roadside Assistance** | Provider (AAA, HOG, etc.), Phone Number |
| **Bike ID** | License Plate, VIN Number |

⚠️ In emergency alerts, allergies and medical conditions are prominently displayed for first responders, and bike recovery info is available for arranging towing.

## Push Notifications

Real-time alerts when a rider needs help!

### Setup
1. Go to **Profile** → **Push Notifications**
2. Enable the **notifications toggle**
3. Click **Send Test Notification** to verify
4. Allow notifications when prompted

### Test Notification
The test notification shows exactly what emergency alerts look like:
```
🏍️ RiderSafe Test
Notifications are working! You'll be alerted when a rider needs help.
[View Dashboard] [Dismiss]
```

### Emergency Alert Notification
```
🚨 RIDER DOWN ALERT
John Smith needs help! Tap to view details.
[View Alert] [Dismiss]
```

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/location` | POST | Update user's GPS location |
| `/api/locations` | GET | Get all group members' locations |
| `/api/alerts` | GET | Get active alerts for polling |
| `/api/quick-alert` | POST | Trigger alert via API (for Siri) |
| `/api/vapid-public-key` | GET | Get VAPID key for push subscriptions |
| `/api/push-subscribe` | POST | Subscribe to push notifications |
| `/api/push-unsubscribe` | POST | Unsubscribe from notifications |
| `/api/test-notification` | POST | Send a test notification |
| `/quick-alert` | GET | Quick alert confirmation page |
| `/quick-alert?confirm=1` | GET | Auto-trigger alert (for Siri) |
| `/siri-shortcuts` | GET | Siri Shortcuts setup guide |

## Configuration

Set these environment variables for production:

```bash
export SECRET_KEY='your-secure-secret-key'
export SQLALCHEMY_DATABASE_URI='sqlite:///ridersafe.db'
```

## Production Deployment

### Quick Deploy to rider.opslabsystems.cloud

```bash
# On your Ubuntu server:
cd rider-safety
sudo chmod +x deploy.sh
sudo ./deploy.sh
```

This will:
1. Install nginx, Python, certbot
2. Create ridersafe user and directories
3. Install the application
4. Configure systemd service
5. Set up nginx reverse proxy
6. Initialize the database

### Manual Deployment Steps

1. **Install dependencies:**
```bash
sudo apt install python3 python3-pip nginx certbot python3-certbot-nginx
sudo pip3 install gunicorn
```

2. **Copy files:**
```bash
sudo mkdir -p /var/www/ridersafe
sudo cp -r rider-safety/* /var/www/ridersafe/
```

3. **Install systemd service:**
```bash
sudo cp deploy/ridersafe.service /etc/systemd/system/
sudo systemctl enable ridersafe
sudo systemctl start ridersafe
```

4. **Configure nginx:**
```bash
sudo cp nginx/ridersafe.conf /etc/nginx/sites-available/ridersafe
sudo ln -s /etc/nginx/sites-available/ridersafe /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

5. **Get SSL certificate:**
```bash
sudo certbot --nginx -d rider.opslabsystems.cloud
```

### Check Status
```bash
sudo systemctl status ridersafe
sudo journalctl -u ridersafe -f
```

## Safety Features (iPhone-Style)

RiderSafe includes advanced safety detection features inspired by iPhone's safety features:

### 💥 Crash Detection
Detects sudden impacts and prompts you to confirm if you're okay. If no response, can auto-send alert.

### 🏍️ Fall Detection
Detects when the bike tips over or you fall off.

### ⏱️ Auto SOS
Automatically sends emergency alert after a configurable countdown (5-60 seconds) if you don't cancel.

### 🚀 Speed Threshold
Only trigger crash detection when traveling above a certain speed (configurable 0-60 mph).

### 🅿️ Stationary Alert
Alerts your group if you've been stopped for too long (15 min - 2 hours).

### ✅ Check-in Reminder
Reminds you to check in periodically to confirm you're okay.

## Unresponsive Rider System

RiderSafe includes an automatic safety check system that can detect when a rider may need help:

### How It Works

1. **Safety Check Triggered** - When stationary too long, crash detected, or manually requested
2. **User Prompted** - Rider sees a full-screen "Are you okay?" prompt with countdown
3. **5 Minute Countdown** - User has 5 minutes to respond "I'm OK" or "I Need Help"
4. **No Response = Alert** - If no response after 5 minutes, group is automatically alerted
5. **Dismiss Option** - Any group member can dismiss the alert if they confirm rider is OK

### Safety Check Prompt

When triggered, the user sees:
- Large "ARE YOU OKAY?" message
- Countdown timer (5:00 → 0:00)
- **Green "I'M OKAY"** button - Dismisses check, confirms safety
- **Red "I NEED HELP"** button - Immediately alerts group

### Unresponsive Alert

If user doesn't respond, group members see:
- ⚠️ UNRESPONSIVE RIDER alert
- "John didn't respond to safety check after 5 minutes"
- Last known location on map
- **"They're OK - Disregard Alert"** button to dismiss

## Privacy Settings - Control Who Sees Your Info

RiderSafe lets you control which group members can see your sensitive information during emergencies.

### Health Information Privacy

Control who can see:
- Blood type, allergies, medical conditions
- Medications, DNR status
- Insurance information
- Height, weight, date of birth

**Options:**
| Setting | Description |
|---------|-------------|
| 👥 All Group Members | Anyone in your group can see during emergencies |
| ✅ Selected Members Only | Choose specific people who can view |
| 🔒 Nobody | Health info hidden from everyone |

### Emergency Contacts Privacy

Control who can see:
- Emergency contact names and phone numbers
- ICE (In Case of Emergency) contacts

**Same options:** All / Selected / Nobody

### How to Configure

1. Go to **Profile → Privacy Settings**
2. Select visibility level for Health Info
3. If "Selected Members Only", check the members who should have access
4. Repeat for Emergency Contacts
5. Changes save automatically

### What Viewers See When Hidden

If someone views your alert but doesn't have permission:
- "Health Information Hidden - [Name] has restricted who can view their medical details"
- "Emergency Contacts Hidden - [Name] has restricted who can view their emergency contacts"

### ⚠️ Important Warning

> Hiding health info during emergencies may prevent responders from providing optimal care. Consider carefully before restricting access.

## DNR Status Setup (3-Step Verification)

RiderSafe allows you to indicate if you have a Do Not Resuscitate order, but this requires a 3-step verification process to ensure proper legal documentation is in place.

### ⚠️ Important Legal Notice

- RiderSafe is **NOT a legal DNR document**
- You **MUST** have official documentation registered with your healthcare provider
- First responders will verify your DNR through official medical records
- RiderSafe accepts **NO liability** for medical decisions

### Setup Process

**Step 1: Legal Disclaimer**
- Read and understand that RiderSafe is informational only
- Select your country for region-specific guidance
- Acknowledge the legal disclaimer

**Step 2: Verify Documentation**
- Confirm you have valid, official DNR documentation
- UK: DNACPR form signed by doctor, registered with NHS
- US: State-specific form, POLST/MOLST signed by physician
- Other: Official documentation per your country's requirements

**Step 3: Document Upload & Final Confirmation**
- Optionally upload a copy of your DNR document (PDF, JPG, PNG, HEIC)
- Final confirmation checkbox with 5-point acknowledgment
- Document stored securely, only shown during emergencies

### Country-Specific Requirements

| Country | Requirements |
|---------|--------------|
| 🇬🇧 UK | DNACPR form, NHS Summary Care Record |
| 🇺🇸 US | State-specific form, POLST/MOLST |
| 🇨🇦 Canada | Provincial advance directive |
| 🇦🇺 Australia | State-specific AMD |

### Display in Emergencies

When DNR is enabled and verified, emergency alerts show:
- Prominent red "DNR - DO NOT RESUSCITATE" banner
- Verification date
- Country of registration
- Document on file indicator (if uploaded)

## Quick Login (Face ID / Touch ID / PIN)

RiderSafe supports fast authentication using your device's biometric features or a PIN code.

### How It Works

1. **First Login** - Sign in with email and password (iPhone password manager supported)
2. **Setup Prompt** - After login, you'll be asked to set up quick login
3. **Choose Method**:
   - **Face ID / Touch ID** - Uses WebAuthn for secure biometric login
   - **PIN** - Set a 4-6 digit code
4. **Next Time** - Just tap your username and use Face ID, Touch ID, or your PIN

### Password Manager Support

The login form uses proper autocomplete attributes so iPhone's password manager will:
- Suggest saved credentials when you tap the email field
- Auto-fill both email and password
- Prompt to save new credentials after signup

### Remember Me

When "Remember me" is checked:
- Your email is saved in a cookie
- Quick login button appears next time
- You can use Face ID/Touch ID/PIN instead of password

### Security Notes

- WebAuthn credentials are stored securely on your device
- PINs are hashed before storage (never stored in plain text)
- Quick login can be disabled in profile settings
- "Switch account" option always available

## GPS Visibility Settings

Control who can see your location:

| Setting | Description |
|---------|-------------|
| **All Group Members** | Everyone in your riding group can see you on the map |
| **Emergency Only** | Your location is only visible when you trigger an alert |
| **Nobody** | Location never shared on map (alerts still include location) |

## Test Features

### Test Notification
Go to **Profile → Push Notifications → Send Test Notification** to see what emergency notifications look like.

### Test Alert
Go to **Profile → Safety Features → Send Test Alert** to create a test alert and see the full alert view with all your medical info, contacts, and bike recovery details.

## Security Notes

- Passwords are hashed using Werkzeug's security functions
- Sessions use secure cookies with 30-day expiry
- Group codes are 6 characters (uppercase + numbers)
- Invite tokens are 32-byte URL-safe tokens
- Location data is only shared within groups

## License

MIT License - Built for the riding community 🏍️

---

**Stay safe out there, riders!** 🤘

## Database Management (NO MORE DATA LOSS!)

### Automatic Migrations
RiderSafe now automatically adds new columns to your database **without losing any data**.

When you update the app:
```bash
# Just run the app - migrations are automatic!
python app.py
```

The app will:
1. Keep all your existing users and data
2. Add any new columns with sensible defaults
3. Never require database deletion for updates

### Manual Database Commands

```bash
# Create a backup
python db_migrate.py backup

# Run migrations manually
python db_migrate.py migrate

# List all backups
python db_migrate.py list

# Restore from backup
python db_migrate.py restore ridersafe_backup_20260117_120000.db

# Export all data to JSON
python db_migrate.py export

# Import data from JSON
python db_migrate.py import ridersafe_export_20260117_120000.json
```

### CLI Commands in app.py

```bash
# Safe update (backup + migrate)
python app.py --safe-update

# Just migrate
python app.py --migrate

# Create backup
python app.py --backup mybackup

# Restore backup
python app.py --restore mybackup

# List backups
python app.py --list-backups

# Export user data (GDPR)
python app.py --export-user 1

# Security check
python app.py --security-check
```

## Security & Privacy

### Data Protection
- Sensitive user data is protected in the database
- Personal information is never exposed in public APIs
- Health info visibility controlled by user settings
- Emergency contacts visibility controlled separately

### Privacy Settings
Users can control who sees their:
- Health information (allergies, conditions, medications)
- Emergency contacts
- Location data (group/emergency-only/nobody)

### Public APIs Security
The following APIs never expose sensitive data:
- `/api/public-riders` - Only shows first name, bike, location (if enabled)
- `/api/chat/messages` - Only shows display name and message
- `/api/reports` - Anonymous reporting supported

### Fields Never Exposed Publicly
```
- password_hash, pin_hash
- email, phone, date_of_birth
- medical information (allergies, conditions, medications)
- insurance information
- exact location (unless user enables it)
- push subscription tokens
- authentication credentials
```

