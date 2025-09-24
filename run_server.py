#!/usr/bin/env python3
"""
Simple server runner - starts FastAPI without generating extra files
"""

import sys
import os

# Add the app directory to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

if __name__ == "__main__":
    import uvicorn

    print("🚀 Starting ERP Tenant Management Backend...")
    print("📚 API Documentation: http://localhost:8000/docs")
    print("❤️  Health Check: http://localhost:8000/health")
    print("🛑 Press Ctrl+C to stop\n")

    # Run with minimal file generation
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info",
        access_log=False  # Reduces log file generation
    )
