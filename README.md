# Freelance Marketplace Backend

FastAPI backend providing REST APIs, authentication (JWT & Google OAuth), PostgreSQL database persistence via SQLAlchemy 2.0 & Alembic, Gemini AI integration, and Cloudinary media upload.

> 📖 **Full System Documentation**: Please refer to the comprehensive [BACKEND_DOCUMENTATION.md](../BACKEND_DOCUMENTATION.md) in the project root for full architectural details, ER diagrams, all 15 database tables, and API request/response specifications.

## Quick Start

```bash
# 1. Activate Virtual Environment
.\venv\Scripts\activate   # Windows
# source venv/bin/activate # Mac/Linux

# 2. Install dependencies
pip install -r requirements.txt

# 3. Apply database migrations
alembic upgrade head

# 4. Run development server
uvicorn main:app --reload --port 8000
```

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc
