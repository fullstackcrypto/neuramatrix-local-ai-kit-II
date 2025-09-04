#!/bin/bash

# NeuraMatrix Local AI Kit Installation Script
# Version 2.0 - Enhanced Security & Performance

set -e  # Exit on any error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
PYTHON_MIN_VERSION="3.8"
NEURAMATRIX_USER="neuramatrix"
INSTALL_DIR="/opt/neuramatrix"
SERVICE_NAME="neuramatrix"
LOG_DIR="/var/log/neuramatrix"

echo -e "${BLUE}╔══════════════════════════════════════╗${NC}"
echo -e "${BLUE}║        NeuraMatrix AI Kit v2.0       ║${NC}"
echo -e "${BLUE}║     Enhanced Installation Script     ║${NC}"
echo -e "${BLUE}╚══════════════════════════════════════╝${NC}"

# Function to print status
print_status() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if running as root
check_root() {
    if [[ $EUID -eq 0 ]]; then
        print_status "Running with root privileges ✓"
    else
        print_error "This script must be run as root (use sudo)"
        exit 1
    fi
}

# Check system requirements
check_requirements() {
    print_status "Checking system requirements..."
    
    # Check OS
    if [[ "$OSTYPE" == "linux-gnu"* ]]; then
        print_status "Linux system detected ✓"
    else
        print_error "This installer only supports Linux systems"
        exit 1
    fi
    
    # Check Python version
    if command -v python3 &> /dev/null; then
        PYTHON_VERSION=$(python3 -c 'import sys; print(".".join(map(str, sys.version_info[:2])))')
        print_status "Python ${PYTHON_VERSION} detected ✓"
        
        # Version comparison
        if python3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)"; then
            print_status "Python version is compatible ✓"
        else
            print_error "Python 3.8 or higher is required. Found: ${PYTHON_VERSION}"
            exit 1
        fi
    else
        print_error "Python3 is not installed"
        exit 1
    fi
    
    # Check pip
    if command -v pip3 &> /dev/null; then
        print_status "pip3 detected ✓"
    else
        print_error "pip3 is not installed"
        print_status "Install with: sudo apt-get install python3-pip"
        exit 1
    fi
    
    # Check git
    if command -v git &> /dev/null; then
        print_status "git detected ✓"
    else
        print_warning "git not found, installing..."
        apt-get update -qq
        apt-get install -y git
    fi
}

# Install system dependencies
install_system_deps() {
    print_status "Installing system dependencies..."
    
    apt-get update -qq
    
    # Essential packages
    PACKAGES=(
        "python3-venv"
        "python3-dev"
        "build-essential"
        "curl"
        "wget"
        "unzip"
        "sqlite3"
        "nginx"
        "supervisor"
    )
    
    for package in "${PACKAGES[@]}"; do
        if dpkg -l | grep -q "^ii  $package "; then
            print_status "$package already installed ✓"
        else
            print_status "Installing $package..."
            apt-get install -y "$package"
        fi
    done
}

# Create system user
create_user() {
    print_status "Creating system user..."
    
    if id "$NEURAMATRIX_USER" &>/dev/null; then
        print_status "User $NEURAMATRIX_USER already exists ✓"
    else
        useradd -r -s /bin/false -m -d "$INSTALL_DIR" "$NEURAMATRIX_USER"
        print_status "User $NEURAMATRIX_USER created ✓"
    fi
}

# Install Ollama
install_ollama() {
    print_status "Installing Ollama AI runtime..."
    
    if command -v ollama &> /dev/null; then
        print_status "Ollama already installed ✓"
    else
        curl -fsSL https://ollama.ai/install.sh | sh
        print_status "Ollama installed ✓"
    fi
    
    # Start Ollama service
    systemctl enable ollama
    systemctl start ollama
    
    # Wait for Ollama to be ready
    print_status "Waiting for Ollama to be ready..."
    for i in {1..30}; do
        if curl -s http://localhost:11434/api/version &>/dev/null; then
            print_status "Ollama is ready ✓"
            break
        fi
        sleep 2
    done
    
    # Download default model
    print_status "Downloading Mistral model (this may take a while)..."
    sudo -u ollama ollama pull mistral
    print_status "Mistral model installed ✓"
}

# Setup application
setup_application() {
    print_status "Setting up NeuraMatrix application..."
    
    # Create directories
    mkdir -p "$INSTALL_DIR"
    mkdir -p "$LOG_DIR"
    mkdir -p "${INSTALL_DIR}/uploads"
    mkdir -p "${INSTALL_DIR}/backups"
    mkdir -p "${INSTALL_DIR}/plugins"
    mkdir -p "${INSTALL_DIR}/data"
    
    # Set ownership
    chown -R "$NEURAMATRIX_USER:$NEURAMATRIX_USER" "$INSTALL_DIR"
    chown -R "$NEURAMATRIX_USER:$NEURAMATRIX_USER" "$LOG_DIR"
    
    # Copy application files
    if [ -d "$(dirname "$0")" ]; then
        print_status "Copying application files..."
        cp -r . "$INSTALL_DIR/"
        chown -R "$NEURAMATRIX_USER:$NEURAMATRIX_USER" "$INSTALL_DIR"
    fi
    
    # Create Python virtual environment
    print_status "Creating Python virtual environment..."
    sudo -u "$NEURAMATRIX_USER" python3 -m venv "$INSTALL_DIR/venv"
    
    # Install Python dependencies
    print_status "Installing Python dependencies..."
    sudo -u "$NEURAMATRIX_USER" "$INSTALL_DIR/venv/bin/pip" install --upgrade pip
    sudo -u "$NEURAMATRIX_USER" "$INSTALL_DIR/venv/bin/pip" install -r "$INSTALL_DIR/requirements.txt"
}

# Configure environment
configure_environment() {
    print_status "Configuring environment..."
    
    # Create environment file
    cat > "$INSTALL_DIR/.env" << EOF
# NeuraMatrix Configuration
FLASK_ENV=production
FLASK_HOST=127.0.0.1
FLASK_PORT=5000
SECRET_KEY=$(openssl rand -hex 32)

# Database
DATABASE_URL=sqlite:///$INSTALL_DIR/data/neuramatrix.db

# Ollama Configuration
OLLAMA_HOST=localhost
OLLAMA_PORT=11434
DEFAULT_MODEL=mistral

# Security
ALLOWED_HOSTS=127.0.0.1,localhost
MAX_FILE_SIZE=16777216

# Logging
LOG_LEVEL=INFO
EOF
    
    chown "$NEURAMATRIX_USER:$NEURAMATRIX_USER" "$INSTALL_DIR/.env"
    chmod 600 "$INSTALL_DIR/.env"
}

# Setup systemd service
setup_systemd_service() {
    print_status "Setting up systemd service..."
    
    cat > "/etc/systemd/system/${SERVICE_NAME}.service" << EOF
[Unit]
Description=NeuraMatrix Local AI Kit
After=network.target ollama.service
Wants=ollama.service

[Service]
Type=simple
User=$NEURAMATRIX_USER
Group=$NEURAMATRIX_USER
WorkingDirectory=$INSTALL_DIR
Environment=PATH=$INSTALL_DIR/venv/bin
ExecStart=$INSTALL_DIR/venv/bin/python run.py
ExecReload=/bin/kill -HUP \$MAINPID
KillMode=mixed
TimeoutStopSec=5
PrivateTmp=true
Restart=always
RestartSec=10

# Security settings
NoNewPrivileges=true
PrivateDevices=true
ProtectHome=true
ProtectSystem=strict
ReadWritePaths=$INSTALL_DIR $LOG_DIR

# Resource limits
LimitNOFILE=4096
LimitNPROC=512

[Install]
WantedBy=multi-user.target
EOF

    systemctl daemon-reload
    systemctl enable "$SERVICE_NAME"
    print_status "Systemd service configured ✓"
}

# Setup nginx reverse proxy
setup_nginx() {
    print_status "Configuring Nginx reverse proxy..."
    
    cat > "/etc/nginx/sites-available/neuramatrix" << EOF
server {
    listen 80;
    server_name localhost;
    
    # Security headers
    add_header X-Frame-Options DENY;
    add_header X-Content-Type-Options nosniff;
    add_header X-XSS-Protection "1; mode=block";
    add_header Referrer-Policy "strict-origin-when-cross-origin";
    
    # Rate limiting
    limit_req_zone \$binary_remote_addr zone=api:10m rate=10r/s;
    limit_req_zone \$binary_remote_addr zone=web:10m rate=1r/s;
    
    location / {
        limit_req zone=web burst=5 nodelay;
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        
        # Timeouts
        proxy_connect_timeout 30s;
        proxy_send_timeout 30s;
        proxy_read_timeout 30s;
    }
    
    location /api/ {
        limit_req zone=api burst=10 nodelay;
        proxy_pass http://127.0.0.1:5000;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
    }
    
    # Static files
    location /static/ {
        alias $INSTALL_DIR/app/static/;
        expires 1y;
        add_header Cache-Control "public, immutable";
    }
    
    # File upload size limit
    client_max_body_size 16M;
}
EOF

    # Enable site
    ln -sf /etc/nginx/sites-available/neuramatrix /etc/nginx/sites-enabled/
    rm -f /etc/nginx/sites-enabled/default
    
    # Test and reload nginx
    nginx -t && systemctl reload nginx
    print_status "Nginx configured ✓"
}

# Setup log rotation
setup_logrotate() {
    print_status "Setting up log rotation..."
    
    cat > "/etc/logrotate.d/neuramatrix" << EOF
$LOG_DIR/*.log {
    daily
    missingok
    rotate 52
    compress
    delaycompress
    notifempty
    create 644 $NEURAMATRIX_USER $NEURAMATRIX_USER
    postrotate
        systemctl reload $SERVICE_NAME
    endscript
}
EOF

    print_status "Log rotation configured ✓"
}

# Setup firewall
setup_firewall() {
    print_status "Configuring firewall..."
    
    if command -v ufw &> /dev/null; then
        ufw --force enable
        ufw default deny incoming
        ufw default allow outgoing
        ufw allow ssh
        ufw allow 80/tcp
        ufw allow 443/tcp
        print_status "UFW firewall configured ✓"
    else
        print_warning "UFW not found, skipping firewall configuration"
    fi
}

# Initialize database
initialize_database() {
    print_status "Initializing database..."
    
    cd "$INSTALL_DIR"
    sudo -u "$NEURAMATRIX_USER" "$INSTALL_DIR/venv/bin/python" -c "
from app import create_app
from app.models import db, Profile

app = create_app('production')
with app.app_context():
    db.create_all()
    
    # Create default admin profile if it doesn't exist
    admin = Profile.query.filter_by(username='admin').first()
    if not admin:
        admin = Profile(
            username='admin',
            display_name='Administrator',
            preferences={'preferred_model': 'mistral', 'enable_memory': True}
        )
        db.session.add(admin)
        db.session.commit()
        print('Default admin profile created')
    else:
        print('Admin profile already exists')
"
    
    print_status "Database initialized ✓"
}

# Performance tuning
performance_tuning() {
    print_status "Applying performance tuning..."
    
    # System limits
    cat >> "/etc/security/limits.conf" << EOF
# NeuraMatrix limits
$NEURAMATRIX_USER soft nofile 4096
$NEURAMATRIX_USER hard nofile 8192
$NEURAMATRIX_USER soft nproc 512
$NEURAMATRIX_USER hard nproc 1024
EOF

    # Sysctl tuning
    cat > "/etc/sysctl.d/99-neuramatrix.conf" << EOF
# NeuraMatrix network tuning
net.core.somaxconn = 1024
net.core.netdev_max_backlog = 5000
net.ipv4.tcp_max_syn_backlog = 1024
net.ipv4.ip_local_port_range = 1024 65535
EOF

    sysctl -p /etc/sysctl.d/99-neuramatrix.conf

    print_status "Performance tuning applied ✓"
}

# Setup monitoring
setup_monitoring() {
    print_status "Setting up basic monitoring..."
    
    # Create monitoring script
    cat > "$INSTALL_DIR/monitor.sh" << 'EOF'
#!/bin/bash
# Basic NeuraMatrix monitoring script

LOG_FILE="/var/log/neuramatrix/monitor.log"
DATE=$(date '+%Y-%m-%d %H:%M:%S')

# Check service status
if ! systemctl is-active --quiet neuramatrix; then
    echo "[$DATE] CRITICAL: NeuraMatrix service is down" >> "$LOG_FILE"
    systemctl restart neuramatrix
fi

# Check Ollama status
if ! curl -s http://localhost:11434/api/version &>/dev/null; then
    echo "[$DATE] WARNING: Ollama service not responding" >> "$LOG_FILE"
fi

# Check disk space
DISK_USAGE=$(df /opt/neuramatrix | awk 'NR==2 {print $5}' | sed 's/%//')
if [ "$DISK_USAGE" -gt 90 ]; then
    echo "[$DATE] WARNING: Disk usage high: ${DISK_USAGE}%" >> "$LOG_FILE"
fi

# Check memory usage
MEM_USAGE=$(free | awk 'NR==2{printf "%.1f", $3*100/$2 }')
if [ "${MEM_USAGE%.*}" -gt 90 ]; then
    echo "[$DATE] WARNING: Memory usage high: ${MEM_USAGE}%" >> "$LOG_FILE"
fi
EOF

    chmod +x "$INSTALL_DIR/monitor.sh"
    chown "$NEURAMATRIX_USER:$NEURAMATRIX_USER" "$INSTALL_DIR/monitor.sh"
    
    # Add cron job
    (crontab -u "$NEURAMATRIX_USER" -l 2>/dev/null; echo "*/5 * * * * $INSTALL_DIR/monitor.sh") | crontab -u "$NEURAMATRIX_USER" -
    
    print_status "Monitoring setup complete ✓"
}

# Create backup script
create_backup_script() {
    print_status "Creating backup script..."
    
    cat > "$INSTALL_DIR/backup.sh" << 'EOF'
#!/bin/bash
# NeuraMatrix backup script

BACKUP_DIR="/opt/neuramatrix/backups"
DATE=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="neuramatrix_backup_$DATE.tar.gz"

# Create backup
tar -czf "$BACKUP_DIR/$BACKUP_FILE" \
    --exclude="*.pyc" \
    --exclude="__pycache__" \
    --exclude="venv" \
    --exclude="*.log" \
    -C /opt/neuramatrix \
    data/ uploads/ .env

# Keep only last 7 backups
find "$BACKUP_DIR" -name "neuramatrix_backup_*.tar.gz" -type f -mtime +7 -delete

echo "Backup created: $BACKUP_FILE"
EOF

    chmod +x "$INSTALL_DIR/backup.sh"
    chown "$NEURAMATRIX_USER:$NEURAMATRIX_USER" "$INSTALL_DIR/backup.sh"
    
    # Add daily backup cron job
    (crontab -u "$NEURAMATRIX_USER" -l 2>/dev/null; echo "0 2 * * * $INSTALL_DIR/backup.sh") | crontab -u "$NEURAMATRIX_USER" -
    
    print_status "Backup script created ✓"
}

# Final startup
start_services() {
    print_status "Starting services..."
    
    # Start NeuraMatrix
    systemctl start "$SERVICE_NAME"
    
    # Wait for service to be ready
    for i in {1..30}; do
        if curl -s http://localhost:5000/health &>/dev/null; then
            print_status "NeuraMatrix is ready ✓"
            break
        fi
        sleep 2
    done
    
    # Check service status
    if systemctl is-active --quiet "$SERVICE_NAME"; then
        print_status "NeuraMatrix service is running ✓"
    else
        print_error "NeuraMatrix service failed to start"
        print_status "Check logs: journalctl -u $SERVICE_NAME -f"
        exit 1
    fi
}

# Generate report
generate_report() {
    print_status "Generating installation report..."
    
    REPORT_FILE="$INSTALL_DIR/install_report.txt"
    
    cat > "$REPORT_FILE" << EOF
NeuraMatrix Local AI Kit v2.0 - Installation Report
Generated: $(date)

SYSTEM INFORMATION:
- OS: $(lsb_release -d | cut -f2)
- Python: $(python3 --version)
- User: $NEURAMATRIX_USER
- Install Directory: $INSTALL_DIR
- Log Directory: $LOG_DIR

SERVICES:
- NeuraMatrix: $(systemctl is-active $SERVICE_NAME)
- Ollama: $(systemctl is-active ollama)
- Nginx: $(systemctl is-active nginx)

NETWORK:
- Web Interface: http://localhost/
- API Endpoint: http://localhost/api/
- Health Check: http://localhost/health

FILES:
- Application: $INSTALL_DIR
- Configuration: $INSTALL_DIR/.env
- Database: $INSTALL_DIR/data/neuramatrix.db
- Uploads: $INSTALL_DIR/uploads/
- Backups: $INSTALL_DIR/backups/
- Logs: $LOG_DIR/

COMMANDS:
- Start: sudo systemctl start $SERVICE_NAME
- Stop: sudo systemctl stop $SERVICE_NAME
- Restart: sudo systemctl restart $SERVICE_NAME
- Status: sudo systemctl status $SERVICE_NAME
- Logs: sudo journalctl -u $SERVICE_NAME -f
- Backup: sudo -u $NEURAMATRIX_USER $INSTALL_DIR/backup.sh
- Monitor: sudo -u $NEURAMATRIX_USER $INSTALL_DIR/monitor.sh

SECURITY:
- Service runs as non-root user: $NEURAMATRIX_USER
- Firewall configured (if UFW available)
- Nginx reverse proxy with security headers
- Rate limiting enabled
- File permissions secured

NEXT STEPS:
1. Access the web interface at http://localhost/
2. Create user profiles in the web interface
3. Upload files and start chatting with your AI
4. Configure additional plugins as needed
5. Set up SSL certificate for production use

For support, check the logs and documentation.
EOF

    chown "$NEURAMATRIX_USER:$NEURAMATRIX_USER" "$REPORT_FILE"
    print_status "Installation report saved to: $REPORT_FILE"
}

# Main installation function
main() {
    print_status "Starting NeuraMatrix installation..."
    
    check_root
    check_requirements
    install_system_deps
    create_user
    install_ollama
    setup_application
    configure_environment
    initialize_database
    setup_systemd_service
    setup_nginx
    setup_logrotate
    setup_firewall
    performance_tuning
    setup_monitoring
    create_backup_script
    start_services
    generate_report
    
    echo
    echo -e "${GREEN}╔══════════════════════════════════════╗${NC}"
    echo -e "${GREEN}║     INSTALLATION COMPLETED! 🎉      ║${NC}"
    echo -e "${GREEN}╚══════════════════════════════════════╝${NC}"
    echo
    echo -e "${BLUE}Web Interface:${NC} http://localhost/"
    echo -e "${BLUE}Health Check:${NC} http://localhost/health"
    echo -e "${BLUE}Service Status:${NC} sudo systemctl status $SERVICE_NAME"
    echo -e "${BLUE}View Logs:${NC} sudo journalctl -u $SERVICE_NAME -f"
    echo
    echo -e "${YELLOW}Default login: admin (created automatically)${NC}"
    echo -e "${YELLOW}Report saved: $INSTALL_DIR/install_report.txt${NC}"
    echo
    print_status "Installation complete! NeuraMatrix is ready to use."
}

# Run main function
main "$@"