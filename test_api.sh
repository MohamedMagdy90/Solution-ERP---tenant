#!/bin/bash
# Quick API test script
echo "Testing API at http://localhost:8000"
echo "1. Health Check:"
curl -s http://localhost:8000/health | python -m json.tool
echo ""
echo "2. API Docs available at: http://localhost:8000/docs"
echo ""
echo "To test login, run:"
echo "curl -X POST http://localhost:8000/api/v1/auth/login \\"
echo "  -H 'Content-Type: application/x-www-form-urlencoded' \\"
echo "  -d 'username=YOUR_EMAIL&password=YOUR_PASSWORD'"
