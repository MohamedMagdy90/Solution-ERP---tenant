# 🏢 ERP Tenant Management System

## Overview

Production-ready multi-tenant management system for Enterprise Resource Planning (ERP) software. This system provides complete tenant isolation with separate databases, subscription management, usage tracking, and billing capabilities.

## 🌟 Key Features

- **Complete Tenant Isolation**: Each tenant gets a separate database for maximum security
- **Subscription Management**: Trial, Starter, Professional, and Enterprise plans
- **Usage Tracking**: Monitor and limit resource usage per tenant
- **Automated Provisioning**: Create tenant databases and initial data automatically
- **API Key Management**: Secure API access for programmatic integration
- **Audit Logging**: Complete audit trail for compliance
- **Billing Integration**: Ready for Stripe or other payment processors
- **High Security**: Argon2 password hashing, JWT tokens, rate limiting

## 🚀 Quick Start

### Prerequisites

- Python 3.11+
- PostgreSQL 15+
- Redis 7+
- Docker (optional)

### Installation

1. **Clone the repository**
```bash
cd Solution-ERP---tenant
```

2. **Create virtual environment**
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. **Install dependencies**
```bash
pip install -r requirements.txt
```

4. **Configure environment**
```bash
cp .env.example .env
# Edit .env with your configuration
```

5. **Run the application**
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## 🐳 Docker Setup

```bash
# Build and run with Docker Compose
docker-compose up -d

# View logs
docker-compose logs -f

# Stop services
docker-compose down
```

## 📚 API Documentation

Once running, access the interactive API documentation:
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

## 🏗️ Architecture

```
┌─────────────────────────────────────┐
│         Admin Portal (React)         │
├─────────────────────────────────────┤
│      Tenant Management API           │
│         (FastAPI + Python)           │
├─────────────────────────────────────┤
│   Master DB    │   Tenant DBs        │
│  (PostgreSQL)  │  (PostgreSQL)       │
├────────────────┼─────────────────────┤
│     Redis      │   S3/Storage        │
│   (Caching)    │   (Backups)         │
└────────────────┴─────────────────────┘
```

## 📁 Project Structure

```
Solution-ERP---tenant/
├── app/
│   ├── api/
│   │   └── v1/
│   │       └── endpoints/    # API endpoints
│   ├── core/
│   │   └── config.py         # Configuration
│   ├── db/
│   │   ├── base.py          # Base models
│   │   └── session.py       # Database management
│   ├── models/
│   │   └── tenant.py        # Database models
│   ├── schemas/
│   │   └── tenant.py        # Pydantic schemas
│   ├── services/
│   │   └── tenant_provisioning.py  # Business logic
│   ├── middleware/          # Custom middleware
│   ├── utils/
│   │   └── security.py      # Security utilities
│   └── main.py             # Application entry point
├── tests/                   # Test suite
├── migrations/             # Database migrations
├── scripts/                # Utility scripts
├── docs/                   # Documentation
├── .env.example           # Environment template
├── requirements.txt       # Python dependencies
├── Dockerfile            # Container definition
└── docker-compose.yml    # Container orchestration
```

## 🔐 Security Features

- **Password Security**: Argon2 hashing with bcrypt fallback
- **Token Management**: JWT with refresh tokens
- **API Keys**: Hashed storage with rate limiting
- **Database Security**: SSL/TLS required in production
- **Tenant Isolation**: Complete database separation
- **Audit Logging**: All actions tracked
- **Rate Limiting**: Per-IP and per-tenant limits
- **Input Validation**: Comprehensive Pydantic validation

## 📊 Subscription Plans

| Plan | Price | Companies | Users | Transactions/Month | Storage |
|------|-------|-----------|-------|-------------------|---------|
| Trial | Free (14 days) | 1 | 3 | 100 | 1 GB |
| Starter | $49/mo | 1 | 5 | 1,000 | 5 GB |
| Professional | $199/mo | 3 | 20 | 10,000 | 20 GB |
| Enterprise | Custom | Unlimited | Unlimited | Unlimited | 100+ GB |

## 🧪 Testing

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=app --cov-report=html

# Run specific test file
pytest tests/test_tenant_provisioning.py

# Run integration tests
pytest tests/integration/

# Run load tests
locust -f tests/load/locustfile.py
```

## 📈 Monitoring

- **Health Checks**: `/health`, `/health/ready`, `/health/live`
- **Metrics**: Prometheus metrics at `/metrics`
- **Logging**: Structured JSON logging
- **Tracing**: OpenTelemetry support
- **Alerts**: Configurable alerting rules

## 🚀 Deployment

### Production Checklist

- [ ] Set `ENVIRONMENT=production` in `.env`
- [ ] Generate strong `SECRET_KEY`
- [ ] Configure production database
- [ ] Set up Redis with password
- [ ] Enable SSL/TLS for database
- [ ] Configure backup strategy
- [ ] Set up monitoring
- [ ] Configure rate limiting
- [ ] Review security settings
- [ ] Set up CI/CD pipeline

### Kubernetes Deployment

```bash
# Apply configurations
kubectl apply -f k8s/

# Check status
kubectl get pods -n erp-tenant

# View logs
kubectl logs -f deployment/tenant-api -n erp-tenant
```

## 📝 Environment Variables

Key environment variables (see `.env.example` for full list):

- `ENVIRONMENT`: development, staging, or production
- `SECRET_KEY`: Secret key for JWT encoding (min 32 chars)
- `MASTER_DATABASE_URL`: PostgreSQL connection URL
- `REDIS_URL`: Redis connection URL
- `SENTRY_DSN`: Error tracking (optional)
- `STRIPE_API_KEY`: Payment processing (optional)

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Write/update tests
5. Submit a pull request

## 📄 License

Proprietary - All rights reserved

## 🆘 Support

- Documentation: `/docs`
- API Reference: `/docs`
- Issues: GitHub Issues
- Email: support@example.com

## ⚠️ Important Notes

1. **Never share databases between tenants** - Security requirement
2. **Always use environment variables** - Never hardcode secrets
3. **Test tenant isolation thoroughly** - Critical for security
4. **Monitor resource usage** - Prevent abuse
5. **Backup regularly** - Data is critical

---

**Built with ❤️ for Enterprise-grade ERP Systems**
