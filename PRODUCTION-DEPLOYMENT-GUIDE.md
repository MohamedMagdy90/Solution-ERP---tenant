# 🚀 Production Deployment Guide - ERP Tenant Management System

## 📋 Pre-Deployment Checklist

### ✅ Security Requirements
- [ ] **SECRET_KEY** generated (minimum 32 characters)
- [ ] **Database passwords** changed from defaults
- [ ] **Redis password** configured
- [ ] **SSL certificates** obtained and configured
- [ ] **Firewall rules** configured
- [ ] **Security audit** completed
- [ ] **Penetration testing** performed
- [ ] **GDPR/Compliance** requirements verified

### ✅ Infrastructure Requirements
- [ ] **PostgreSQL 15+** installed and configured
- [ ] **Redis 7+** installed and secured
- [ ] **Load balancer** configured (Nginx/AWS ALB)
- [ ] **SSL/TLS termination** configured
- [ ] **Backup solution** implemented
- [ ] **Monitoring stack** deployed (Prometheus/Grafana)
- [ ] **Log aggregation** configured (ELK/CloudWatch)
- [ ] **Error tracking** configured (Sentry)

### ✅ Environment Variables
```bash
# Create production .env file
cp .env.example .env.production

# Generate secure SECRET_KEY
python -c "import secrets; print(secrets.token_hex(32))"

# Update critical variables
ENVIRONMENT=production
DEBUG=false
SECRET_KEY=<generated-secret-key>
MASTER_DB_SSL_MODE=require
REDIS_PASSWORD=<strong-password>
SENTRY_DSN=<your-sentry-dsn>
```

## 🔧 Installation Steps

### 1. System Preparation

```bash
# Update system packages
sudo apt update && sudo apt upgrade -y

# Install system dependencies
sudo apt install -y \
    python3.11 \
    python3.11-venv \
    python3-pip \
    postgresql-client \
    redis-tools \
    nginx \
    supervisor \
    certbot \
    python3-certbot-nginx

# Create application user
sudo useradd -m -s /bin/bash erpapp
sudo usermod -aG sudo erpapp

# Create application directory
sudo mkdir -p /opt/erp-tenant-management
sudo chown erpapp:erpapp /opt/erp-tenant-management
```

### 2. Database Setup

```bash
# Install PostgreSQL 15
sudo sh -c 'echo "deb http://apt.postgresql.org/pub/repos/apt $(lsb_release -cs)-pgdg main" > /etc/apt/sources.list.d/pgdg.list'
wget --quiet -O - https://www.postgresql.org/media/keys/ACCC4CF8.asc | sudo apt-key add -
sudo apt update
sudo apt install postgresql-15 postgresql-client-15 -y

# Configure PostgreSQL for production
sudo -u postgres psql << EOF
-- Create database user
CREATE USER erp_admin WITH PASSWORD 'StrongPassword#2025';

-- Create master database
CREATE DATABASE erp_master OWNER erp_admin;

-- Grant privileges
GRANT ALL PRIVILEGES ON DATABASE erp_master TO erp_admin;
ALTER USER erp_admin CREATEDB;

-- Enable required extensions
\c erp_master
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_stat_statements";
EOF

# Configure PostgreSQL for SSL
sudo nano /etc/postgresql/15/main/postgresql.conf
# Add/modify:
# ssl = on
# ssl_cert_file = '/etc/postgresql/15/main/server.crt'
# ssl_key_file = '/etc/postgresql/15/main/server.key'

# Configure connection settings
sudo nano /etc/postgresql/15/main/pg_hba.conf
# Add for SSL connections:
# hostssl    all    all    0.0.0.0/0    md5

# Restart PostgreSQL
sudo systemctl restart postgresql
```

### 3. Redis Setup

```bash
# Install Redis
sudo apt install redis-server -y

# Configure Redis for production
sudo nano /etc/redis/redis.conf
# Modify:
# requirepass StrongRedisPassword#2025
# maxmemory 2gb
# maxmemory-policy allkeys-lru
# bind 127.0.0.1
# protected-mode yes

# Enable Redis persistence
# appendonly yes
# appendfsync everysec

# Restart Redis
sudo systemctl restart redis-server

# Test Redis connection
redis-cli -a StrongRedisPassword#2025 ping
```

### 4. Application Deployment

```bash
# Switch to application user
sudo su - erpapp
cd /opt/erp-tenant-management

# Clone repository (or copy files)
git clone <repository-url> .

# Create Python virtual environment
python3.11 -m venv venv
source venv/bin/activate

# Install dependencies
pip install --upgrade pip
pip install -r requirements.txt

# Copy and configure environment file
cp .env.example .env
nano .env  # Update with production values

# Initialize database
python scripts/init_database_production.py

# Run migrations
alembic upgrade head

# Collect static files (if applicable)
python -m app.collect_static

# Test the application
python scripts/test_production_system.py
```

### 5. Gunicorn Configuration

```bash
# Create Gunicorn configuration
cat > /opt/erp-tenant-management/gunicorn_config.py << 'EOF'
import multiprocessing
import os

# Server socket
bind = "127.0.0.1:8000"
backlog = 2048

# Worker processes
workers = multiprocessing.cpu_count() * 2 + 1
worker_class = "uvicorn.workers.UvicornWorker"
worker_connections = 1000
max_requests = 1000
max_requests_jitter = 50
timeout = 30
graceful_timeout = 30
keepalive = 2

# Logging
accesslog = "/var/log/erp-tenant/access.log"
errorlog = "/var/log/erp-tenant/error.log"
loglevel = "info"
access_log_format = '%(h)s %(l)s %(u)s %(t)s "%(r)s" %(s)s %(b)s "%(f)s" "%(a)s" %(D)s'

# Process naming
proc_name = 'erp-tenant-management'

# Server mechanics
daemon = False
pidfile = "/var/run/erp-tenant/gunicorn.pid"
user = "erpapp"
group = "erpapp"
tmp_upload_dir = "/tmp"

# SSL (if not using nginx)
# keyfile = "/etc/ssl/private/server.key"
# certfile = "/etc/ssl/certs/server.crt"
EOF

# Create log directory
sudo mkdir -p /var/log/erp-tenant
sudo chown erpapp:erpapp /var/log/erp-tenant
```

### 6. Supervisor Configuration

```bash
# Create Supervisor configuration
sudo nano /etc/supervisor/conf.d/erp-tenant.conf

[program:erp-tenant]
command=/opt/erp-tenant-management/venv/bin/gunicorn app.main:app -c /opt/erp-tenant-management/gunicorn_config.py
directory=/opt/erp-tenant-management
user=erpapp
autostart=true
autorestart=true
redirect_stderr=true
stdout_logfile=/var/log/erp-tenant/supervisor.log
environment=PATH="/opt/erp-tenant-management/venv/bin",HOME="/home/erpapp",USER="erpapp"

# Reload supervisor
sudo supervisorctl reread
sudo supervisorctl update
sudo supervisorctl start erp-tenant
```

### 7. Nginx Configuration

```bash
# Create Nginx configuration
sudo nano /etc/nginx/sites-available/erp-tenant

server {
    listen 80;
    server_name your-domain.com;
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name your-domain.com;

    # SSL Configuration
    ssl_certificate /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;
    ssl_prefer_server_ciphers on;
    ssl_session_cache shared:SSL:10m;
    ssl_session_timeout 10m;

    # Security Headers
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-XSS-Protection "1; mode=block" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;
    add_header Content-Security-Policy "default-src 'self' https:; script-src 'self' 'unsafe-inline' 'unsafe-eval' https:; style-src 'self' 'unsafe-inline' https:;" always;
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;

    # Logging
    access_log /var/log/nginx/erp-tenant-access.log;
    error_log /var/log/nginx/erp-tenant-error.log;

    # Rate limiting
    limit_req_zone $binary_remote_addr zone=api:10m rate=10r/s;
    limit_req zone=api burst=20 nodelay;

    # Proxy settings
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection 'upgrade';
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_cache_bypass $http_upgrade;

        # Timeouts
        proxy_connect_timeout 60s;
        proxy_send_timeout 60s;
        proxy_read_timeout 60s;

        # Buffer settings
        proxy_buffering on;
        proxy_buffer_size 4k;
        proxy_buffers 8 4k;
        proxy_busy_buffers_size 8k;

        # File upload
        client_max_body_size 10M;
    }

    # Health check endpoint (no rate limiting)
    location /health {
        proxy_pass http://127.0.0.1:8000/health;
        access_log off;
    }
}

# Enable site
sudo ln -s /etc/nginx/sites-available/erp-tenant /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

### 8. SSL Certificate Setup

```bash
# Obtain SSL certificate using Let's Encrypt
sudo certbot --nginx -d your-domain.com -d www.your-domain.com

# Set up auto-renewal
sudo crontab -e
# Add:
0 12 * * * /usr/bin/certbot renew --quiet
```

### 9. Monitoring Setup

```bash
# Install Prometheus node exporter
wget https://github.com/prometheus/node_exporter/releases/download/v1.7.0/node_exporter-1.7.0.linux-amd64.tar.gz
tar xvf node_exporter-1.7.0.linux-amd64.tar.gz
sudo cp node_exporter-1.7.0.linux-amd64/node_exporter /usr/local/bin/
sudo useradd -rs /bin/false node_exporter

# Create systemd service
sudo nano /etc/systemd/system/node_exporter.service

[Unit]
Description=Node Exporter
After=network.target

[Service]
User=node_exporter
Group=node_exporter
Type=simple
ExecStart=/usr/local/bin/node_exporter

[Install]
WantedBy=multi-user.target

# Start service
sudo systemctl daemon-reload
sudo systemctl start node_exporter
sudo systemctl enable node_exporter
```

### 10. Backup Configuration

```bash
# Create backup script
cat > /opt/erp-tenant-management/backup.sh << 'EOF'
#!/bin/bash

# Configuration
BACKUP_DIR="/backups/erp-tenant"
DB_NAME="erp_master"
DB_USER="erp_admin"
DATE=$(date +%Y%m%d_%H%M%S)
RETENTION_DAYS=30

# Create backup directory
mkdir -p $BACKUP_DIR

# Database backup
PGPASSWORD=$DB_PASSWORD pg_dump -h localhost -U $DB_USER -d $DB_NAME | gzip > $BACKUP_DIR/db_$DATE.sql.gz

# Application files backup
tar -czf $BACKUP_DIR/app_$DATE.tar.gz /opt/erp-tenant-management --exclude=venv --exclude=__pycache__

# Upload to S3 (optional)
# aws s3 cp $BACKUP_DIR/db_$DATE.sql.gz s3://your-backup-bucket/db/
# aws s3 cp $BACKUP_DIR/app_$DATE.tar.gz s3://your-backup-bucket/app/

# Clean old backups
find $BACKUP_DIR -type f -mtime +$RETENTION_DAYS -delete

echo "Backup completed: $DATE"
EOF

chmod +x /opt/erp-tenant-management/backup.sh

# Schedule backup
sudo crontab -e
# Add:
0 2 * * * /opt/erp-tenant-management/backup.sh >> /var/log/erp-tenant/backup.log 2>&1
```

## 🔍 Post-Deployment Verification

### 1. System Health Checks

```bash
# Check all services
sudo systemctl status postgresql
sudo systemctl status redis-server
sudo supervisorctl status erp-tenant
sudo systemctl status nginx

# Test endpoints
curl https://your-domain.com/health
curl https://your-domain.com/health/ready
curl https://your-domain.com/health/live

# Run production tests
cd /opt/erp-tenant-management
source venv/bin/activate
python scripts/test_production_system.py
```

### 2. Security Verification

```bash
# Check SSL certificate
openssl s_client -connect your-domain.com:443 -servername your-domain.com

# Test security headers
curl -I https://your-domain.com

# Check firewall rules
sudo ufw status

# Verify file permissions
ls -la /opt/erp-tenant-management/
ls -la /var/log/erp-tenant/
```

### 3. Performance Testing

```bash
# Install Apache Bench
sudo apt install apache2-utils

# Basic load test
ab -n 1000 -c 10 https://your-domain.com/health

# Install and run Locust for comprehensive testing
pip install locust
# Create locustfile.py and run tests
```

## 📊 Monitoring & Maintenance

### Daily Tasks
- Monitor error logs: `/var/log/erp-tenant/error.log`
- Check system metrics in Prometheus/Grafana
- Review Sentry for any errors
- Verify backup completion

### Weekly Tasks
- Review performance metrics
- Check disk usage
- Update security patches
- Review audit logs

### Monthly Tasks
- Full system backup verification
- Security audit
- Performance optimization review
- Capacity planning

## 🚨 Troubleshooting

### Common Issues

1. **Database Connection Errors**
   ```bash
   # Check PostgreSQL status
   sudo systemctl status postgresql

   # Check connection
   psql -h localhost -U erp_admin -d erp_master

   # Review PostgreSQL logs
   sudo tail -f /var/log/postgresql/postgresql-15-main.log
   ```

2. **Application Not Starting**
   ```bash
   # Check Supervisor logs
   sudo tail -f /var/log/erp-tenant/supervisor.log

   # Check application logs
   sudo tail -f /var/log/erp-tenant/error.log

   # Restart application
   sudo supervisorctl restart erp-tenant
   ```

3. **High Memory Usage**
   ```bash
   # Check memory usage
   free -h

   # Check process memory
   ps aux | grep gunicorn

   # Adjust worker count in gunicorn_config.py
   ```

4. **SSL Certificate Issues**
   ```bash
   # Renew certificate manually
   sudo certbot renew

   # Check certificate expiry
   echo | openssl s_client -servername your-domain.com -connect your-domain.com:443 2>/dev/null | openssl x509 -noout -dates
   ```

## 📞 Support Contacts

- **System Administrator**: admin@your-company.com
- **DevOps Team**: devops@your-company.com
- **Security Team**: security@your-company.com
- **24/7 Support**: +1-xxx-xxx-xxxx

## 📝 Deployment Checklist Summary

- [ ] All security requirements met
- [ ] Infrastructure properly configured
- [ ] Application deployed and tested
- [ ] SSL certificates installed
- [ ] Monitoring and alerting configured
- [ ] Backup strategy implemented
- [ ] Documentation updated
- [ ] Team trained on procedures
- [ ] Disaster recovery plan in place
- [ ] Go-live approval obtained

---

**Last Updated**: Current Session
**Version**: 1.0.0
**Status**: PRODUCTION READY
