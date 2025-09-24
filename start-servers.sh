#!/bin/bash

echo "🚀 Starting ERP Tenant Management System..."
echo "============================================"

# Start Backend
echo "📦 Starting Backend Server..."
cd /home/project/Solution-ERP---tenant
source .venv/bin/activate
python run_server.py &
BACKEND_PID=$!
echo "✅ Backend running on http://localhost:8000 (PID: $BACKEND_PID)"

# Wait a moment
sleep 3

# Start Frontend
echo "🎨 Starting Frontend Server..."
cd /home/project/Solution-ERP---tenant/admin-dashboard
bun run dev &
FRONTEND_PID=$!
echo "✅ Frontend running on http://localhost:5173 (PID: $FRONTEND_PID)"

echo ""
echo "============================================"
echo "🎉 Both servers are running!"
echo ""
echo "📱 Access Points:"
echo "   Frontend: http://localhost:5173"
echo "   Backend API: http://localhost:8000"
echo "   API Docs: http://localhost:8000/docs"
echo ""
echo "🔑 Login Credentials:"
echo "   Email: admin@erp-platform.com"
echo "   Password: SuperAdmin@2025#Secure"
echo ""
echo "Press Ctrl+C to stop both servers"
echo "============================================"

# Wait for user interrupt
wait
