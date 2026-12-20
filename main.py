from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from core.config import settings
from api.routes import auth, users, projects, proposals, ai, discussions, offers, contracts_workflow, milestones_workflow
from db.database import engine, Base
from db import models # Import models to ensure they are registered with Base

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize database tables
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(
    title="Freelance Marketplace API",
    version="1.0.0",
    description="Backend API for the Freelance Marketplace System",
    lifespan=lifespan
)

# Collect all allowed origins
raw_origins = [settings.FRONTEND_URL]
if hasattr(settings, "CORS_ORIGINS") and settings.CORS_ORIGINS:
    raw_origins.extend(settings.CORS_ORIGINS.split(","))

origins = set()
for item in raw_origins:
    if item:
        for o in item.split(","):
            cleaned = o.strip().rstrip("/")
            if cleaned:
                origins.add(cleaned)

# Always allow standard local development origins
for local_origin in [
    "http://localhost:3000",
    "http://localhost:3001",
    "http://localhost:3002",
    "http://localhost:5173",
    "http://127.0.0.1:3000",
    "http://127.0.0.1:3001",
    "http://127.0.0.1:3002",
    "http://127.0.0.1:5173",
]:
    origins.add(local_origin)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(origins),
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$|^https://.*\.vercel\.app$|^https://.*\.onrender\.com$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(users.router, prefix="/api/users", tags=["users"])
app.include_router(projects.router, prefix="/api/projects", tags=["projects"])
app.include_router(proposals.router, prefix="/api/proposals", tags=["proposals"])
app.include_router(ai.router, prefix="/api/ai", tags=["ai"])
app.include_router(discussions.router, prefix="/api/discussions", tags=["discussions"])
app.include_router(offers.router, prefix="/api/offers", tags=["offers"])
app.include_router(contracts_workflow.router, prefix="/api/contracts", tags=["contracts"])
app.include_router(milestones_workflow.router, prefix="/api", tags=["milestones-payments"])

@app.get("/")
def read_root():
    return {"message": "Welcome to Freelance Marketplace API"}
