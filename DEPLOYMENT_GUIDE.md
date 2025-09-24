# 🚀 ERP Tenant Management System - Deployment Guide

## Backend Deployment to Railway

### Prerequisites
1. Create a free Railway account at https://railway.app
2. Install Railway CLI (optional): `npm install -g @railway/cli`

### Step 1: Prepare Backend for Production

The backend is already configured for Railway deployment with:
- ✅ `railway.toml` configuration file
- ✅ `Procfile` for deployment commands
- ✅ `requirements.txt` with all dependencies
- ✅ Environment variable configuration in `app/core/config.py`

### Step 2: Deploy to Railway (Web Interface Method)

1. **Login to Railway Dashboard**
   - Go to https://railway.app
   - Sign in with GitHub

2. **Create New Project**
   - Click "New Project"
   - Select "Deploy from GitHub repo"
   - Connect your GitHub account if not already connected
   - Select your repository

3. **Configure Environment Variables**
   - Click on your deployed service
   - Go to "Variables" tab
   - Add the following environment variables:

```env
# Essential Variables (Railway provides DATABASE_URL automatically)
ENVIRONMENT=production
SECRET_KEY=your-very-secure-secret-key-change-this
JWT_SECRET_KEY=your-jwt-secret-key-change-this

# CORS Settings (Update with your Netlify URL)
CORS_ALLOW_ORIGINS=["https://same-y62ya4wm3uy-latest.netlify.app","http://localhost:5173"]

# Admin Credentials (Change these!)
FIRST_SUPERUSER_EMAIL=admin@erp-platform.com
FIRST_SUPERUSER_PASSWORD=SuperAdmin@2025#Secure
```

4. **Add PostgreSQL Database**
   - In your Railway project dashboard
   - Click "New" → "Database" → "Add PostgreSQL"
   - Railway will automatically set the DATABASE_URL environment variable

5. **Deploy**
   - Railway will automatically deploy when you push to your GitHub repo
   - Monitor deployment in the "Deployments" tab
   - Once deployed, Railway will provide a URL like: `https://your-app.up.railway.app`

### Step 3: Alternative - Deploy via CLI

```bash
# Install Railway CLI
npm install -g @railway/cli

# Login to Railway
railway login

# Initialize project in backend directory
cd Solution-ERP---tenant
railway init

# Link to existing project or create new one
railway link

# Deploy
railway up

# Open dashboard
railway open
```

### Step 4: Verify Backend Deployment

1. **Check API Health**
   ```bash
   curl https://your-backend-url.railway.app/health
   ```

2. **Access API Documentation**
   - Open: `https://your-backend-url.railway.app/docs`

3. **Test Authentication**
   ```bash
   curl -X POST https://your-backend-url.railway.app/api/v1/auth/login \
     -H "Content-Type: multipart/form-data" \
     -F "username=admin@erp-platform.com" \
     -F "password=SuperAdmin@2025#Secure"
   ```

## Frontend Configuration

### Update Frontend to Use Deployed Backend

1. **Update Environment Variables**
   Create `.env.production` in `admin-dashboard/`:
   ```env
   VITE_API_URL=https://your-backend-url.railway.app/api/v1
   ```

2. **Update Netlify Configuration**
   The `netlify.toml` is already configured, but update the API URL:
   ```toml
   [context.production.environment]
     VITE_API_URL = "https://your-backend-url.railway.app/api/v1"
   ```

3. **Redeploy Frontend**
   ```bash
   cd admin-dashboard
   npm run build
   # Deploy to Netlify (will happen automatically if connected to GitHub)
   ```

## 🔒 Security Checklist

Before going to production:

- [ ] Change `SECRET_KEY` and `JWT_SECRET_KEY` to secure random values
- [ ] Update `FIRST_SUPERUSER_EMAIL` and `FIRST_SUPERUSER_PASSWORD`
- [ ] Configure CORS origins to only allow your frontend domain
- [ ] Enable HTTPS (Railway provides this automatically)
- [ ] Set up monitoring and logging
- [ ] Configure rate limiting
- [ ] Set up backup strategy for database

## 🔄 Continuous Deployment

### GitHub Integration
1. Railway automatically deploys on push to main branch
2. Netlify automatically deploys frontend on push

### Environment Management
- Use Railway's environment groups for staging/production
- Use Netlify's deploy contexts for different environments

## 📊 Monitoring

### Railway Dashboard
- View logs: Railway Dashboard → Your Service → Logs
- Monitor metrics: Railway Dashboard → Your Service → Metrics
- Set up alerts: Railway Dashboard → Settings → Notifications

### Health Checks
- Backend health: `GET /health`
- API docs: `GET /docs`
- Metrics endpoint: `GET /metrics` (if Prometheus enabled)

## 🆘 Troubleshooting

### Common Issues

1. **Database Connection Error**
   - Ensure PostgreSQL is added to your Railway project
   - Check DATABASE_URL is set correctly

2. **CORS Errors**
   - Update CORS_ALLOW_ORIGINS with your frontend URL
   - Ensure it's in array format: `["https://your-site.netlify.app"]`

3. **Authentication Issues**
   - Verify JWT secrets match between deploys
   - Check token expiration settings

4. **Import Errors**
   - Ensure all dependencies are in requirements.txt
   - Check Python version compatibility (3.11+)

## 📞 Support

- Railway Discord: https://discord.gg/railway
- Railway Docs: https://docs.railway.app
- Netlify Support: https://answers.netlify.com

## 🎉 Success Checklist

- [ ] Backend deployed on Railway
- [ ] PostgreSQL database connected
- [ ] Environment variables configured
- [ ] API accessible via HTTPS
- [ ] Frontend connected to backend API
- [ ] Authentication working
- [ ] CORS configured correctly
- [ ] Both frontend and backend are live!
