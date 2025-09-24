# 🚀 START HERE - Tenant Management System

## Quick Start (5 minutes)

### Step 1: Set up environment
```bash
cd Solution-ERP---tenant
cp .env.example .env
```

Edit `.env` and set these minimum required values:
```env
SECRET_KEY=your_random_32_character_secret_key_here
SUPER_ADMIN_EMAIL=admin@yourcompany.com
SUPER_ADMIN_PASSWORD=YourSecurePassword123!
TENANT_DB_USER=erp_admin
TENANT_DB_PASSWORD=secure_password
TENANT_DB_HOST=localhost
```

### Step 2: Start the database
```bash
# Start PostgreSQL and Redis
docker-compose up -d postgres redis

# Wait a few seconds for PostgreSQL to start
sleep 5
```

### Step 3: Initialize the database
```bash
# Install required Python packages locally for the init script
pip install sqlalchemy asyncpg python-jose passlib python-dotenv

# Run the initialization script
python scripts/init_super_admin.py

# When prompted, type 'y' to create a demo tenant
```

### Step 4: Start the API
```bash
# Start the API server
docker-compose up api

# In a new terminal, check if it's working:
curl http://localhost:8000/health
```

## 🧪 Test the System

### 1. Login and get a token
```bash
# Replace with your email and password from .env
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=admin@yourcompany.com&password=YourSecurePassword123!"
```

Save the `access_token` from the response!

### 2. Create a tenant
```bash
# Replace YOUR_TOKEN with the token from login
curl -X POST http://localhost:8000/api/v1/tenants \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "company_name": "Acme Corporation",
    "subdomain": "acme",
    "company_email": "contact@acme.com",
    "admin_name": "John Doe",
    "subscription_plan": "trial"
  }'
```

### 3. List all tenants
```bash
curl -X GET http://localhost:8000/api/v1/tenants \
  -H "Authorization: Bearer YOUR_TOKEN"
```

### 4. View API Documentation
Open in your browser: http://localhost:8000/docs

You can test all endpoints interactively from the documentation!

## 🛠️ Troubleshooting

### If PostgreSQL won't start:
```bash
# Check logs
docker-compose logs postgres

# Restart containers
docker-compose down
docker-compose up -d postgres redis
```

### If API won't start:
```bash
# Check logs
docker-compose logs api

# Rebuild the image
docker-compose build api
docker-compose up api
```

### If login fails:
1. Check your `.env` file has correct credentials
2. Make sure you ran `scripts/init_super_admin.py`
3. Use the exact email/password from `.env`

## 📊 Monitoring

### View all logs:
```bash
docker-compose logs -f
```

### Check service status:
```bash
docker-compose ps
```

### Access PostgreSQL directly:
```bash
docker-compose exec postgres psql -U erp_admin -d erp_master
```

### Access Redis:
```bash
docker-compose exec redis redis-cli -a redis_password_change_me
```

## 🎯 What You Can Test

1. **Authentication**
   - ✅ Login: `POST /api/v1/auth/login`
   - ✅ Refresh token: `POST /api/v1/auth/refresh`
   - ✅ Logout: `POST /api/v1/auth/logout`
   - ✅ Get current user: `GET /api/v1/auth/me`

2. **Tenant Management**
   - ✅ Create tenant: `POST /api/v1/tenants`
   - ✅ List tenants: `GET /api/v1/tenants`
   - ✅ Get tenant details: `GET /api/v1/tenants/{id}`
   - ✅ Update tenant: `PATCH /api/v1/tenants/{id}`
   - ✅ Suspend tenant: `POST /api/v1/tenants/{id}/suspend`
   - ✅ Activate tenant: `POST /api/v1/tenants/{id}/activate`
   - ✅ Get tenant stats: `GET /api/v1/tenants/{id}/stats`

## 🛑 Stop Everything
```bash
docker-compose down
```

## 💡 Tips

- The API documentation at `/docs` is interactive - you can test all endpoints there!
- Tokens expire after 30 minutes - use refresh token to get a new one
- Each tenant gets their own database (created when provisioning is implemented)
- All sensitive data is in `.env` - never commit this file!

---

**Need help?** Check the logs first: `docker-compose logs -f`
