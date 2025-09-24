#!/bin/bash

# Quick Start Script for ERP Tenant Management System
# This script sets up everything needed to run the system

set -e  # Exit on error

echo "🚀 ERP Tenant Management System - Quick Start"
echo "============================================="

# Check if Docker is installed
if ! command -v docker &> /dev/null; then
    echo "❌ Docker is not installed. Please install Docker first."
    echo "Visit: https://docs.docker.com/get-docker/"
    exit 1
fi

# Check if Docker Compose is installed
if ! command -v docker-compose &> /dev/null; then
    echo "❌ Docker Compose is not installed. Please install Docker Compose first."
    echo "Visit: https://docs.docker.com/compose/install/"
    exit 1
fi

# Navigate to project root
cd "$(dirname "$0")/.."

# Step 1: Create .env file if it doesn't exist
if [ ! -f .env ]; then
    echo "📝 Creating .env file from template..."
    cp .env.example .env

    # Generate a random secret key
    SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_hex(32))')

    # Update .env with generated secret key (works on both Linux and Mac)
    if [[ "$OSTYPE" == "darwin"* ]]; then
        # macOS
        sed -i '' "s/SECRET_KEY=.*/SECRET_KEY=$SECRET_KEY/" .env
    else
        # Linux
        sed -i "s/SECRET_KEY=.*/SECRET_KEY=$SECRET_KEY/" .env
    fi

    echo "✅ .env file created with generated SECRET_KEY"
    echo "⚠️  Please edit .env to set your database passwords and other settings"
    echo ""
    read -p "Press Enter after you've updated .env file..."
fi

# Step 2: Stop any existing containers
echo "🛑 Stopping any existing containers..."
docker-compose down 2>/dev/null || true

# Step 3: Build Docker images
echo "🔨 Building Docker images..."
docker-compose build

# Step 4: Start PostgreSQL and Redis first
echo "🗄️  Starting PostgreSQL and Redis..."
docker-compose up -d postgres redis

# Wait for PostgreSQL to be ready
echo "⏳ Waiting for PostgreSQL to be ready..."
sleep 5

# Check if PostgreSQL is ready
until docker-compose exec -T postgres pg_isready -U erp_admin -d erp_master; do
    echo "⏳ PostgreSQL is still starting up..."
    sleep 2
done
echo "✅ PostgreSQL is ready!"

# Step 5: Start the API service
echo "🚀 Starting API service..."
docker-compose up -d api

# Step 6: Wait for API to be ready
echo "⏳ Waiting for API to be ready..."
sleep 10

# Check API health
until curl -f http://localhost:8000/health > /dev/null 2>&1; do
    echo "⏳ API is still starting up..."
    sleep 2
done

echo "✅ API is ready!"

# Step 7: Show service status
echo ""
echo "📊 Service Status:"
echo "=================="
docker-compose ps

# Step 8: Show logs
echo ""
echo "📋 Recent API Logs:"
echo "=================="
docker-compose logs --tail=20 api

# Step 9: Display access information
echo ""
echo "✨ System is Ready!"
echo "=================="
echo "🌐 API Documentation: http://localhost:8000/docs"
echo "🌐 API Health Check: http://localhost:8000/health"
echo "🗄️  PostgreSQL: localhost:5432 (user: erp_admin)"
echo "🔴 Redis: localhost:6379"
echo ""
echo "📝 Next Steps:"
echo "1. Create database tables: python scripts/init_super_admin.py"
echo "2. Test login: curl -X POST http://localhost:8000/api/v1/auth/login"
echo "3. View logs: docker-compose logs -f"
echo ""
echo "💡 Tip: To stop all services, run: docker-compose down"
echo "💡 Tip: To view pgAdmin, run: docker-compose --profile tools up -d pgadmin"
