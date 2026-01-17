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

- **User** - Rider accounts with profile, medical info, location
- **Group** - Riding groups with invite codes
- **EmergencyContact** - ICE contacts for each user
- **Alert** - Rider down alerts with location data

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/api/location` | POST | Update user's GPS location |
| `/api/locations` | GET | Get all group members' locations |
| `/api/alerts` | GET | Get active alerts for polling |

## Configuration

Set these environment variables for production:

```bash
export SECRET_KEY='your-secure-secret-key'
export SQLALCHEMY_DATABASE_URI='sqlite:///ridersafe.db'
```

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
