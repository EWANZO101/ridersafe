#!/bin/bash
# RiderSafe Deployment Script
# For Ubuntu 22.04+ with nginx

set -e

echo "🏍️ RiderSafe Deployment Script"
echo "==============================="
echo ""

# Check if running as root
if [ "$EUID" -ne 0 ]; then 
    echo "Please run as root (sudo)"
    exit 1
fi

DOMAIN="rider.opslabsystems.cloud"
APP_DIR="/var/www/ridersafe"
LOG_DIR="/var/log/ridersafe"

echo "📦 Installing dependencies..."
apt update
apt install -y python3 python3-pip nginx certbot python3-certbot-nginx

echo "👤 Creating ridersafe user..."
useradd -r -s /bin/false ridersafe 2>/dev/null || true

echo "📁 Creating directories..."
mkdir -p $APP_DIR
mkdir -p $LOG_DIR
mkdir -p $APP_DIR/instance

echo "📋 Copying application files..."
cp -r ./* $APP_DIR/
rm -f $APP_DIR/deploy.sh  # Don't copy this script

echo "🐍 Installing Python dependencies..."
pip3 install -r $APP_DIR/requirements.txt gunicorn

echo "🔐 Generating secret key..."
SECRET_KEY=$(python3 -c "import secrets; print(secrets.token_hex(32))")

echo "📝 Installing systemd service..."
cat > /etc/systemd/system/ridersafe.service << EOF
[Unit]
Description=RiderSafe Rider Emergency Platform
After=network.target

[Service]
Type=simple
User=ridersafe
Group=ridersafe
WorkingDirectory=$APP_DIR
Environment="PATH=/usr/local/bin:/usr/bin:/bin"
Environment="SECRET_KEY=$SECRET_KEY"
Environment="FLASK_ENV=production"
ExecStart=/usr/local/bin/gunicorn --workers 4 --bind 127.0.0.1:5000 --timeout 120 --access-logfile $LOG_DIR/access.log --error-logfile $LOG_DIR/error.log app:app
Restart=always
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
EOF

echo "🌐 Installing nginx configuration..."
cp $APP_DIR/nginx/ridersafe.conf /etc/nginx/sites-available/ridersafe
ln -sf /etc/nginx/sites-available/ridersafe /etc/nginx/sites-enabled/

echo "👮 Setting permissions..."
chown -R ridersafe:ridersafe $APP_DIR
chown -R ridersafe:ridersafe $LOG_DIR
chmod 750 $APP_DIR
chmod 750 $LOG_DIR

echo "🗄️ Initializing database..."
cd $APP_DIR
sudo -u ridersafe python3 -c "from app import init_db; init_db()"

echo "🚀 Starting services..."
systemctl daemon-reload
systemctl enable ridersafe
systemctl start ridersafe
systemctl reload nginx

echo ""
echo "✅ Deployment complete!"
echo ""
echo "📋 Next steps:"
echo "   1. Update DNS: Point $DOMAIN to this server"
echo "   2. Get SSL certificate: sudo certbot --nginx -d $DOMAIN"
echo "   3. Check status: sudo systemctl status ridersafe"
echo "   4. View logs: sudo journalctl -u ridersafe -f"
echo ""
echo "🔗 Your app will be available at: https://$DOMAIN"
echo ""
