# Backend Architecture & Directory Structure Guide

Welcome to the **Freelance Marketplace Backend Architecture Guide**. This document provides an exhaustive breakdown of the directory layout, explaining the purpose, responsibilities, and interactions of every file and module in the backend service.

---

## 1. High-Level Architecture Overview

The backend is built as a modular, asynchronous RESTful API using **FastAPI** (Python 3.10+), backed by **PostgreSQL (Neon Serverless)** through **SQLAlchemy ORM** and **Alembic** migrations.

```mermaid
flowchart TD
    Client["Client (Web Next.js / Mobile)"]
    
    subgraph FastAPI_Application ["FastAPI Application (Port 8000)"]
        Main["main.py (App Entry & CORS Middleware)"]
        
        subgraph APILayer ["API Routing & Security Layer (api/)"]
            Deps["api/deps.py (Auth, JWT & DB Dependencies)"]
            AuthRoutes["api/routes/auth.py (Login, Register, Google OAuth)"]
            UserRoutes["api/routes/users.py (Profiles, Me, Cloudinary)"]
            ProjectRoutes["api/routes/projects.py (Projects CRUD)"]
            AIRoutes["api/routes/ai.py (Gemini AI Chat & Match)"]
        end
        
        subgraph CoreLayer ["Core & Schemas (core/ & schemas/)"]
            Config["core/config.py (Pydantic Settings & Env Vars)"]
            Security["core/security.py (Argon2 / JWT Generation)"]
            Schemas["schemas/auth.py (Request & Response Validation)"]
        end
        
        subgraph ServicesLayer ["External Services (services/)"]
            AIService["services/ai_service.py (Google Gemini API)"]
            EmailService["services/email_service.py (Notifications & Auth)"]
        end
        
        subgraph DataLayer ["Data Persistence Layer (db/)"]
            DB["db/database.py (Engine & SessionLocal)"]
            Models["db/models.py (SQLAlchemy Tables & Relationships)"]
        end
    end
    
    Database[("PostgreSQL / Neon Database")]
    Cloudinary[("Cloudinary Media CDN")]
    Gemini[("Google Gemini AI API")]

    Client -->|HTTP / JSON / Form-Data| Main
    Main --> AuthRoutes & UserRoutes & ProjectRoutes & AIRoutes
    AuthRoutes & UserRoutes & ProjectRoutes & AIRoutes --> Deps
    Deps --> Security
    Deps --> DB
    AuthRoutes & UserRoutes --> Schemas
    UserRoutes --> Cloudinary
    AIRoutes --> AIService --> Gemini
    AuthRoutes --> EmailService
    AuthRoutes & UserRoutes & ProjectRoutes --> Models
    Models --> DB --> Database
```

---

## 2. Directory Structure Tree

```
backend/
├── alembic/                      # Database migrations powered by Alembic
│   ├── versions/                 # Version-controlled migration revisions
│   │   └── 63a878682520_initial_schema.py # Initial database schema migration
│   ├── env.py                    # Alembic migration runner & engine hook
│   ├── README                    # Alembic directory usage notes
│   └── script.py.mako            # Template for auto-generating migration scripts
├── api/                          # HTTP controllers, route handlers & dependencies
│   ├── routes/                   # Domain-specific route modules
│   │   ├── ai.py                 # Gemini AI assistant & conversational endpoints
│   │   ├── auth.py               # Authentication, registration & Google OAuth
│   │   ├── projects.py           # Project posting, discovery & proposal endpoints
│   │   └── users.py              # Profile management & media uploads
│   └── deps.py                   # FastAPI dependency injections (DB session & current user)
├── core/                         # Core infrastructure & configuration
│   ├── config.py                 # Pydantic Settings loading environment variables
│   └── security.py               # Password hashing (Argon2) & JWT token handlers
├── db/                           # Database connection & ORM definitions
│   ├── database.py               # SQLAlchemy engine, session maker & connection pool
│   └── models.py                 # SQLAlchemy relational database models
├── schemas/                      # Data validation & serialization models (Pydantic)
│   └── auth.py                   # Pydantic schemas for auth, profiles & tokens
├── services/                     # Third-party integrations & service clients
│   ├── ai_service.py             # Google Gemini Generative AI client wrapper
│   └── email_service.py          # Transactional email service
├── tests/                        # Automated test suites (pytest)
│   ├── conftest.py               # Test configuration & path setup
│   └── test_onboarding_lifecycle.py # 9 end-to-end lifecycle verification tests
├── .env                          # Local environment variables (untracked)
├── .env.example                  # Template configuration for environment variables
├── alembic.ini                   # Alembic configuration file
├── ARCHITECTURE.md               # This architectural reference documentation
├── main.py                       # FastAPI application entrypoint & middleware setup
├── openapi.json                  # Exported OpenAPI / Swagger specification
├── Procfile                      # Production process entrypoint for cloud hosting (Render/Heroku)
├── README.md                     # General setup & onboarding guide
└── requirements.txt              # Python package dependencies
```

---

## 3. Detailed File-by-File Reference

### 3.1. Application Root Files

| File | Purpose | Description & Key Components |
| :--- | :--- | :--- |
| [`main.py`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/main.py) | **Application Entry Point** | Initializes the `FastAPI` instance. Sets up the asynchronous `lifespan` handler to automatically initialize database schema tables via `Base.metadata.create_all`. Configures `CORSMiddleware` with dynamic origin parsing (allowing all localhost ports, Vercel deployments, and custom domains). Mounts the modular API routers under `/api/auth`, `/api/users`, `/api/projects`, and `/api/ai`. |
| [`requirements.txt`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/requirements.txt) | **Dependencies** | Declares all third-party libraries: `fastapi`, `uvicorn`, `sqlalchemy`, `psycopg[binary]`, `pydantic`, `pydantic-settings`, `python-jose`, `passlib[argon2]`, `python-multipart`, `alembic`, `google-generativeai`, and `cloudinary`. |
| [`Procfile`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/Procfile) | **Deployment Execution** | Instructs deployment platforms (such as Render or Heroku) on how to start the production web worker: `web: uvicorn main:app --host=0.0.0.0 --port=${PORT:-5000}`. |
| [`.env`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/.env) & [`.env.example`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/.env.example) | **Environment Configuration** | Stores runtime secrets and connection strings (Database URL, JWT secret keys, Google OAuth IDs, Cloudinary credentials, and Gemini API keys). The example file serves as a sanitized blueprint for new environments. |
| [`alembic.ini`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/alembic.ini) | **Migration Settings** | Global settings file for Alembic, configuring script locations (`%(here)s/alembic`), file naming conventions, logging formats, and database options. |
| [`openapi.json`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/openapi.json) | **API Contract** | Static export of the auto-generated OpenAPI 3.0 specification for API documentation, client generation, and testing. |

---

### 3.2. `core/` — Core Infrastructure & Security

| File | Purpose | Description & Key Components |
| :--- | :--- | :--- |
| [`core/config.py`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/core/config.py) | **Configuration Management** | Implements the `Settings` class inheriting from `pydantic_settings.BaseSettings`. Reads configuration variables from environment or `.env` file with sensible fallbacks: `DATABASE_URL`, `JWT_SECRET`, `JWT_REFRESH_SECRET`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `FRONTEND_URL`, `CORS_ORIGINS`, `AI_API_KEY`, and Cloudinary keys. |
| [`core/security.py`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/core/security.py) | **Security & Cryptography** | Houses password hashing and JWT issuance logic:<br>• `pwd_context`: `CryptContext` using Argon2 with bcrypt compatibility.<br>• `get_password_hash(password)`: Hashes plain text passwords with high-entropy salt.<br>• `verify_password(plain, hashed)`: Compares passwords safely against timing attacks.<br>• `create_access_token(data, delta)`: Encodes JWT access tokens with user email, role, and expiration timestamp.<br>• `create_refresh_token(data)`: Encodes longer-lived JWT refresh tokens. |

---

### 3.3. `db/` — Database Connection & Data Models

| File | Purpose | Description & Key Components |
| :--- | :--- | :--- |
| [`db/database.py`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/db/database.py) | **Database Connection Engine** | Configures SQLAlchemy database connectivity:<br>• Normalizes connection strings (converts legacy `postgres://` to `postgresql://`).<br>• `create_engine`: Instantiates the connection pool engine connecting to PostgreSQL / Neon.<br>• `SessionLocal`: Session factory creating isolated transaction scopes.<br>• `Base`: Declarative base class for all ORM models.<br>• `get_db()`: Generator yielding a database session per request and closing it in a `finally` block. |
| [`db/models.py`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/db/models.py) | **SQLAlchemy ORM Models** | Complete database schema definition:<br>• **Association Tables**: `freelancer_skills`, `project_skills` for many-to-many relationships.<br>• `User`: Core account table (`email`, `name`, `hashed_password`, `role`, `is_active`, `is_verified`).<br>• `Profile`: Extended onboarding details (`hourly_rate`, `skills`, `bio`, `portfolio_url`, `linkedin_url`, etc.).<br>• `Skill`: Tagged freelancer and project capabilities.<br>• `Project`: Client project listings (`title`, `description`, `budget`, `status`).<br>• `Proposal`: Freelancer bids submitted to projects.<br>• `Contract` & `Milestone`: Active contracts, milestone checkpoints, and status tracking.<br>• `Payment`: Payment records and status (`pending`, `completed`).<br>• `Review`: Bilateral feedback ratings between clients and freelancers.<br>• `Message` & `Notification`: User communications and alert feeds.<br>• `AiConversation` & `AiMessage`: Chat histories with the platform's AI assistant. |

---

### 3.4. `schemas/` — Data Validation & Serialization (Pydantic)

| File | Purpose | Description & Key Components |
| :--- | :--- | :--- |
| [`schemas/auth.py`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/schemas/auth.py) | **Authentication Schemas** | Defines typed data exchange contracts for inputs and responses:<br>• `UserCreate`: Validates registration input (`email: EmailStr`, `password`, `full_name`, `role`).<br>• `Token`: Returns `access_token`, `refresh_token`, and `token_type` on successful login.<br>• `GoogleAuthRequest`: Accepts Google OAuth token and requested account role.<br>• `ProfileResponse`: Serializes profile details for frontend consumption.<br>• `UserResponse`: Outgoing user payload with nested `ProfileResponse` and `SkillResponse` (uses `from_attributes = True`). |

---

### 3.5. `api/` — API Endpoints & Request Pipeline

| File | Purpose | Description & Key Components |
| :--- | :--- | :--- |
| [`api/deps.py`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/api/deps.py) | **FastAPI Dependencies** | Reusable dependencies injected into endpoints:<br>• `oauth2_scheme`: `OAuth2PasswordBearer` extracting Bearer tokens from incoming `Authorization` headers.<br>• `get_current_user`: Validates JWT token, extracts user email, queries the database, and returns the authenticated `User` model.<br>• `get_current_active_user`: Enforces that the authenticated user account is active (`is_active == True`). |
| [`api/routes/auth.py`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/api/routes/auth.py) | **Authentication Controller** | Endpoints for identity management:<br>• `POST /api/auth/register`: Checks email uniqueness, hashes password, creates `User` & default `Profile`, returns `UserResponse`.<br>• `POST /api/auth/login`: Handles standard OAuth2 form logins (`username`, `password`), verifies credentials, issues JWT access & refresh tokens.<br>• `POST /api/auth/google`: Verifies Google access token with Google's UserInfo API, provisions new user if needed, and issues tokens. |
| [`api/routes/users.py`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/api/routes/users.py) | **User & Profile Controller** | User account and onboarding endpoints:<br>• `GET /api/users/me`: Returns the currently authenticated user's profile and skills.<br>• `PUT /api/users/profile`: Accepts multipart form data (bio, rates, skills list, links, experience) and an optional `profile_picture` file, automatically uploading the avatar to Cloudinary and updating the user's `Profile` in the database. |
| [`api/routes/projects.py`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/api/routes/projects.py) | **Project Controller** | Project marketplace endpoints:<br>• `GET /api/projects/`: Paginated listing of open projects.<br>• `POST /api/projects/`: Allows authenticated clients (`current_user.role == 'client'`) to create new project listings. |
| [`api/routes/ai.py`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/api/routes/ai.py) | **AI Assistant Controller** | AI features endpoint:<br>• `POST /api/ai/chat`: Accepts user query prompt, injects current user role and marketplace context, and returns response from Google Gemini AI. |

---

### 3.6. `services/` — External Integrations & Business Services

| File | Purpose | Description & Key Components |
| :--- | :--- | :--- |
| [`services/ai_service.py`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/services/ai_service.py) | **Google Gemini Service** | Wraps the `google.generativeai` SDK configured with `settings.AI_API_KEY`. Uses the `gemini-1.5-flash` model to answer queries based on user roles (freelancer vs. client) and marketplace platform context. |
| [`services/email_service.py`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/services/email_service.py) | **Transactional Email Service** | Manages notification and verification emails:<br>• `send_verification_email`: Dispatches email verification links.<br>• `send_password_reset_email`: Sends secure password reset tokens.<br>• `send_welcome_email`: Sends onboard welcoming messages. |

---

### 3.7. `alembic/` — Database Migrations

| File | Purpose | Description & Key Components |
| :--- | :--- | :--- |
| [`alembic/env.py`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/alembic/env.py) | **Migration Engine Hook** | Bridges Alembic with FastAPI's models and configuration. Loads `settings.DATABASE_URL` and points `target_metadata` to `db.database.Base.metadata` so Alembic can detect schema diffs automatically. |
| [`alembic/script.py.mako`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/alembic/script.py.mako) | **Migration Template** | Mako template used by `alembic revision --autogenerate` to scaffold migration files with `upgrade()` and `downgrade()` functions. |
| [`alembic/versions/`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/alembic/versions) | **Migration History** | Houses versioned Python scripts representing migrations applied to the database over time. |

---

## 4. Request Lifecycle & Execution Flow

The sequence diagram below illustrates how an HTTP request travels through the backend system:

```mermaid
sequenceDiagram
    autonumber
    actor Client as Frontend (Browser / Mobile)
    participant Main as main.py (FastAPI App & CORS)
    participant Route as api/routes/auth.py
    participant Dep as api/deps.py
    participant Sec as core/security.py
    participant DB as db/database.py & db/models.py
    participant Neon as PostgreSQL (Neon DB)

    Client->>Main: POST /api/auth/login (username, password)
    Main->>Main: Validate Origin against CORS rules
    Main->>Route: Route request to login() endpoint
    Route->>Dep: Depends(get_db) yields Session
    Dep->>DB: Obtain DB session
    Route->>Neon: Query user by email (User.email == username)
    Neon-->>Route: Return user record
    Route->>Sec: verify_password(plain_pwd, user.hashed_password)
    Sec-->>Route: Password match (True)
    Route->>Sec: create_access_token({"sub": email, "role": role})
    Sec-->>Route: Return signed JWT string
    Route->>Sec: create_refresh_token({"sub": email})
    Sec-->>Route: Return signed JWT string
    Route-->>Client: 200 OK { access_token, refresh_token, token_type: "bearer" }
```

---

## 5. Development & Contribution Conventions

1. **Adding a New Database Model**:
   - Define model class in [`db/models.py`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/db/models.py) inheriting from `Base`.
   - Run `alembic revision --autogenerate -m "add new model"` from the `backend/` directory.
   - Inspect the generated migration in `alembic/versions/` and execute `alembic upgrade head`.

2. **Adding a New Endpoint Group**:
   - Create router file in `api/routes/<new_domain>.py`.
   - Define Pydantic request/response schemas in `schemas/<new_domain>.py`.
   - Import and include the router in [`main.py`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/main.py):
     ```python
     from api.routes import new_domain
     app.include_router(new_domain.router, prefix="/api/new-domain", tags=["new-domain"])
     ```

3. **Protecting Routes with Authentication**:
   - Inject `current_user: User = Depends(get_current_active_user)` from [`api.deps`](file:///c:/Users/lenovo/Freelance-Marketplace/backend/api/deps.py) to ensure the request is authenticated and active.
   - For role-based protection, inspect `current_user.role` (e.g. `'client'`, `'freelancer'`, or `'admin'`).

