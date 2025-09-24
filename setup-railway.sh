#!/bin/bash

echo "🚂 Railway Deployment Setup Helper"
echo "=================================="
echo ""

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Check if railway CLI is installed
if ! command -v railway &> /dev/null; then
    echo -e "${YELLOW}Railway CLI not found. Installing...${NC}"
    npm install -g @railway/cli
fi

echo "📋 Pre-deployment Checklist:"
echo "----------------------------"
echo ""

# Check for required files
echo "Checking required files..."
files_to_check=(
    "requirements.txt"
    "railway.toml"
    "Procfile"
    ".env.example"
    "app/main.py"
    "app/core/config.py"
)

all_files_present=true
for file in "${files_to_check[@]}"; do
    if [ -f "$file" ]; then
        echo -e "✅ $file"
    else
        echo -e "❌ $file ${RED}(missing)${NC}"
        all_files_present=false
    fi
done

if [ "$all_files_present" = false ]; then
    echo -e "${RED}Some required files are missing!${NC}"
    exit 1
fi

echo ""
echo -e "${GREEN}All required files present!${NC}"
echo ""

# Generate secure keys
echo "🔐 Generating secure keys..."
SECRET_KEY=$(openssl rand -hex 32)
JWT_SECRET=$(openssl rand -hex 32)

echo ""
echo "📝 Environment Variables for Railway:"
echo "-------------------------------------"
echo ""
echo "Copy these to your Railway dashboard (Variables tab):"
echo ""
echo -e "${YELLOW}ENVIRONMENT${NC}=production"
echo -e "${YELLOW}SECRET_KEY${NC}=$SECRET_KEY"
echo -e "${YELLOW}JWT_SECRET_KEY${NC}=$JWT_SECRET"
echo -e "${YELLOW}CORS_ALLOW_ORIGINS${NC}=[\"https://your-frontend.netlify.app\",\"http://localhost:5173\"]"
echo -e "${YELLOW}FIRST_SUPERUSER_EMAIL${NC}=admin@your-domain.com"
echo -e "${YELLOW}FIRST_SUPERUSER_PASSWORD${NC}=ChangeThis!Strong#Password123"
echo ""

# Create .env.production for reference
cat > .env.production.example << EOL
# Production Environment Variables (Railway)
# DO NOT COMMIT THIS FILE WITH REAL VALUES
ENVIRONMENT=production
SECRET_KEY=$SECRET_KEY
JWT_SECRET_KEY=$JWT_SECRET
CORS_ALLOW_ORIGINS=["https://your-frontend.netlify.app","http://localhost:5173"]
FIRST_SUPERUSER_EMAIL=admin@your-domain.com
FIRST_SUPERUSER_PASSWORD=ChangeThis!Strong#Password123

# Railway provides these automatically:
# DATABASE_URL=postgresql://...
# PORT=...
EOL

echo -e "${GREEN}.env.production.example created with secure keys${NC}"
echo ""

# Railway deployment commands
echo "🚀 Railway Deployment Commands:"
echo "-------------------------------"
echo ""
echo "1. Login to Railway:"
echo "   ${YELLOW}railway login${NC}"
echo ""
echo "2. Initialize new project:"
echo "   ${YELLOW}railway init${NC}"
echo ""
echo "3. Add PostgreSQL database:"
echo "   ${YELLOW}railway add${NC}"
echo ""
echo "4. Deploy to Railway:"
echo "   ${YELLOW}railway up${NC}"
echo ""
echo "5. Open Railway dashboard:"
echo "   ${YELLOW}railway open${NC}"
echo ""
echo "6. View deployment logs:"
echo "   ${YELLOW}railway logs${NC}"
echo ""

# Git check
echo "📦 Git Status:"
echo "--------------"
if [ -d .git ]; then
    echo -e "${GREEN}Git repository found${NC}"

    # Check for uncommitted changes
    if [[ $(git status --porcelain) ]]; then
        echo -e "${YELLOW}Warning: You have uncommitted changes${NC}"
        echo "Consider committing before deployment:"
        echo "  git add ."
        echo "  git commit -m 'Prepare for Railway deployment'"
    else
        echo -e "${GREEN}Working directory clean${NC}"
    fi
else
    echo -e "${RED}Not a git repository${NC}"
    echo "Initialize git and push to GitHub for automatic deployments:"
    echo "  git init"
    echo "  git add ."
    echo "  git commit -m 'Initial commit'"
    echo "  git remote add origin <your-github-repo>"
    echo "  git push -u origin main"
fi

echo ""
echo "=================================="
echo "📚 Next Steps:"
echo ""
echo "1. Review the generated environment variables above"
echo "2. Login to Railway dashboard: https://railway.app"
echo "3. Create a new project and add PostgreSQL"
echo "4. Add the environment variables to Railway"
echo "5. Deploy using Railway CLI or GitHub integration"
echo "6. Update your frontend with the Railway backend URL"
echo ""
echo -e "${GREEN}Ready for deployment!${NC} 🎉"
