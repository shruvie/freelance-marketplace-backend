import os
import json
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv("backend/.env")
db_url = os.getenv("DATABASE_URL")
if not db_url:
    raise ValueError("DATABASE_URL not found in backend/.env")

engine = create_engine(db_url)

PROJECTS_DATA = [
    {
        "title": "AI Powered ethics & civic app development",
        "description": "We are looking for an experienced AI engineer & full-stack developer to help build an ethical AI compliance and civic accountability portal. The goal of this system is to evaluate algorithmic decision models for bias, fairness, and transparency before they are integrated into public services.\n\nYou will be responsible for building intuitive dashboard visualizations, setting up modular APIs to ingest model inference logs, and presenting fairness metric scorecards for non-technical civic stakeholders.",
        "category": "AI & Machine Learning / Civic Tech",
        "budget": 420.0,
        "status": "open",
        "attachments": json.dumps({
            "company": "Amazon",
            "logo": "https://upload.wikimedia.org/wikipedia/commons/a/a9/Amazon_logo.svg",
            "posted": "Posted 2 hrs ago",
            "hours": "10-20 hrs/week",
            "level": "Intermediate Level",
            "paymentVerified": True,
            "rating": 4,
            "spent": "$400 Spent",
            "location": "San Francisco, CA",
            "projectType": "Fixed Price",
            "duration": "1 to 3 months",
            "responsibilities": [
                "Develop model auditing routines and fairness metric calculations (disparate impact, demographic parity).",
                "Design clean, responsive data visualization dashboards with Next.js and Tailwind CSS.",
                "Build modular REST/FastAPI endpoints to ingest and parse model telemetry data.",
                "Collaborate with civil liberties and policy researchers to translate ethics guidelines into technical checks."
            ],
            "skills": ["AI/ML", "FastAPI", "React", "Python", "Data Ethics", "Data Visualization", "REST APIs"],
            "clientInfo": {
                "location": "San Francisco, CA, United States",
                "history": "14 jobs posted • 80% hire rate",
                "totalSpent": "$400+ Spent",
                "memberSince": "May 2022"
            },
            "activity": {
                "proposals": "5 to 10",
                "lastViewed": "32 minutes ago",
                "interviewing": 2,
                "invitesSent": 1
            }
        })
    },
    {
        "title": "Next.js Dashboard for AI Analytics",
        "description": "We are seeking an expert Frontend Architect to design and implement a high-throughput monitoring dashboard for our distributed LLM inference pipelines. The interface must display real-time token throughput, latency percentiles (p50, p95, p99), GPU cluster telemetry, and error rates across multi-region clusters.\n\nThe ideal candidate will have extensive production experience with Next.js App Router, streaming UI architectures, WebSockets/Server-Sent Events, and scalable data visualization libraries.",
        "category": "Web Development / Frontend Architecture",
        "budget": 1500.0,
        "status": "open",
        "attachments": json.dumps({
            "company": "Google",
            "logo": "https://upload.wikimedia.org/wikipedia/commons/5/53/Google_%22G%22_Logo.svg",
            "posted": "Posted 5 hrs ago",
            "hours": "30+ hrs/week",
            "level": "Expert Level",
            "paymentVerified": True,
            "rating": 5,
            "spent": "$10k+ Spent",
            "location": "Remote",
            "projectType": "Hourly Contract",
            "duration": "3 to 6 months",
            "responsibilities": [
                "Architect a robust Next.js 15+ frontend application capable of handling high-frequency telemetry updates.",
                "Build custom interactive charts using modern visualization tools (e.g., Visx, Recharts, or Chart.js).",
                "Optimize client-side memory footprint and prevent unnecessary re-renders with high data flow.",
                "Ensure adherence to strict accessibility, responsiveness, and performance benchmarks."
            ],
            "skills": ["Next.js", "React 19", "TypeScript", "Tailwind CSS", "Data Visualization", "WebSockets", "Performance Optimization"],
            "clientInfo": {
                "location": "Mountain View, CA, United States",
                "history": "42 jobs posted • 95% hire rate",
                "totalSpent": "$10k+ Spent",
                "memberSince": "January 2020"
            },
            "activity": {
                "proposals": "10 to 15",
                "lastViewed": "1 hour ago",
                "interviewing": 3,
                "invitesSent": 4
            }
        })
    },
    {
        "title": "React Native Mobile App UI Refactor",
        "description": "Looking for a seasoned React Native engineer to overhaul our existing mobile application interface. We need smooth 60fps micro-animations, full offline-first state synchronization, and native modular bridge integration for on-device voice recognition models.\n\nYou will work with our product design team to implement responsive layouts for both iOS and Android with strict design system conformance.",
        "category": "Mobile App Development / React Native",
        "budget": 800.0,
        "status": "open",
        "attachments": json.dumps({
            "company": "Meta",
            "logo": "https://upload.wikimedia.org/wikipedia/commons/7/7b/Meta_Platforms_Inc._logo.svg",
            "posted": "Posted 1 day ago",
            "hours": "20-30 hrs/week",
            "level": "Intermediate Level",
            "paymentVerified": True,
            "rating": 4,
            "spent": "$8.5k Spent",
            "location": "Remote",
            "projectType": "Fixed Price",
            "duration": "1 to 2 months",
            "responsibilities": [
                "Refactor legacy class components to modern hooks and Reanimated 3 gesture handlers.",
                "Integrate SQLite local caching with Supabase/PostgreSQL sync queues.",
                "Audit performance using Flipper and achieve under 1.5s cold-start app launch."
            ],
            "skills": ["React Native", "TypeScript", "Redux Toolkit", "iOS", "Android", "Tailwind CSS"],
            "clientInfo": {
                "location": "Menlo Park, CA, United States",
                "history": "28 jobs posted • 88% hire rate",
                "totalSpent": "$8.5k Spent",
                "memberSince": "March 2021"
            },
            "activity": {
                "proposals": "3 to 6",
                "lastViewed": "4 hours ago",
                "interviewing": 1,
                "invitesSent": 2
            }
        })
    },
    {
        "title": "Fine-Tuning Llama 3 for Legal Document Analysis",
        "description": "We require an Applied AI Specialist to fine-tune Meta's Llama 3 70B & 8B parameter models on our proprietary legal contract corpus. The pipeline needs to execute LoRA / QLoRA adapters, implement rigorous retrieval-augmented generation (RAG) with hybrid search (dense + BM25), and guarantee hallucination mitigation.\n\nDeliverables include quantized GGUF weights, evaluation benchmark reports against standard legal QA datasets, and a containerized vLLM inference microservice.",
        "category": "AI/ML & NLP",
        "budget": 3200.0,
        "status": "open",
        "attachments": json.dumps({
            "company": "OpenAI Partner Ecosystem",
            "logo": "https://upload.wikimedia.org/wikipedia/commons/4/4d/OpenAI_Logo.svg",
            "posted": "Posted 3 hrs ago",
            "hours": "30+ hrs/week",
            "level": "Expert Level",
            "paymentVerified": True,
            "rating": 5,
            "spent": "$25k+ Spent",
            "location": "San Francisco, CA / Remote",
            "projectType": "Fixed Price",
            "duration": "2 to 4 months",
            "responsibilities": [
                "Pre-process and curate domain-specific legal clause datasets with privacy masking.",
                "Execute distributed parameter-efficient fine-tuning (PEFT/LoRA) using PyTorch and DeepSpeed.",
                "Deploy low-latency vLLM serving container with structured JSON schema outputs."
            ],
            "skills": ["PyTorch", "Hugging Face", "LLM Fine-Tuning", "RAG", "Python", "Docker", "vLLM"],
            "clientInfo": {
                "location": "San Francisco, CA, United States",
                "history": "36 jobs posted • 92% hire rate",
                "totalSpent": "$25k+ Spent",
                "memberSince": "October 2021"
            },
            "activity": {
                "proposals": "8 to 12",
                "lastViewed": "15 minutes ago",
                "interviewing": 4,
                "invitesSent": 3
            }
        })
    },
    {
        "title": "Autonomous Multi-Agent Orchestration with LangGraph",
        "description": "Building an autonomous financial research agent swarm that conducts automated earnings call summarization, SEC 10-K parsing, and automated pitch-deck generation. The system leverages LangGraph, CrewAI, and LangSmith for tracing and resilience.",
        "category": "AI Agents & Automation",
        "budget": 2600.0,
        "status": "open",
        "attachments": json.dumps({
            "company": "Microsoft AI Hub",
            "logo": "https://upload.wikimedia.org/wikipedia/commons/9/96/Microsoft_logo_%282012%29.svg",
            "posted": "Posted 6 hrs ago",
            "hours": "25-30 hrs/week",
            "level": "Expert Level",
            "paymentVerified": True,
            "rating": 5,
            "spent": "$18k+ Spent",
            "location": "Redmond, WA / Remote",
            "projectType": "Hourly Contract",
            "duration": "3 months",
            "responsibilities": [
                "Implement hierarchical supervisor-worker multi-agent workflows in LangGraph.",
                "Connect agents with tool calling (SEC EDGAR API, Yahoo Finance, vector store).",
                "Set up automated human-in-the-loop review checkpoints before publishing briefs."
            ],
            "skills": ["LangGraph", "LangChain", "Python", "FastAPI", "Multi-Agent Systems", "Vector Databases"],
            "clientInfo": {
                "location": "Redmond, WA, United States",
                "history": "50 jobs posted • 96% hire rate",
                "totalSpent": "$18k+ Spent",
                "memberSince": "June 2020"
            },
            "activity": {
                "proposals": "7 to 10",
                "lastViewed": "45 minutes ago",
                "interviewing": 2,
                "invitesSent": 2
            }
        })
    },
    {
        "title": "Full-Stack Payment Intelligence & Fraud Detection",
        "description": "Integrate machine learning fraud risk scoring directly into our checkout and settlement flows. We need a modern, high-throughput microservice that analyzes behavioral telemetry, IP velocity, and card transaction graphs in under 50 milliseconds.",
        "category": "Fintech & Security",
        "budget": 4800.0,
        "status": "open",
        "attachments": json.dumps({
            "company": "Stripe Ventures",
            "logo": "https://upload.wikimedia.org/wikipedia/commons/b/ba/Stripe_Logo%2C_revised_2016.svg",
            "posted": "Posted 12 hrs ago",
            "hours": "30+ hrs/week",
            "level": "Expert Level",
            "paymentVerified": True,
            "rating": 5,
            "spent": "$40k+ Spent",
            "location": "San Francisco, CA / Remote",
            "projectType": "Fixed Price",
            "duration": "3 to 5 months",
            "responsibilities": [
                "Construct sub-50ms inference microservice for real-time risk decisioning.",
                "Implement event-driven Kafka message consuming and feature-store hydration.",
                "Build fraud investigator dashboard with Next.js and Tailwind."
            ],
            "skills": ["Python", "FastAPI", "PostgreSQL", "Kafka", "Scikit-Learn", "Redis", "TypeScript"],
            "clientInfo": {
                "location": "San Francisco, CA, United States",
                "history": "65 jobs posted • 94% hire rate",
                "totalSpent": "$40k+ Spent",
                "memberSince": "February 2019"
            },
            "activity": {
                "proposals": "12 to 18",
                "lastViewed": "2 hours ago",
                "interviewing": 5,
                "invitesSent": 3
            }
        })
    }
]

FREELANCERS_DATA = [
    {
        "name": "Alex Rivera",
        "email": "alex.rivera.ai@example.com",
        "role": "freelancer",
        "title": "Senior Full-Stack AI Engineer",
        "bio": "Specializing in end-to-end LLM application architecture, Next.js 15 App Router, and production FastAPI deployments. Built 12+ production AI products with 99.9% uptime.",
        "hourly_rate": 85.0,
        "experience_years": 7,
        "location": "San Francisco, CA",
        "skills": ["Next.js", "React", "Python", "FastAPI", "LangChain", "OpenAI", "PostgreSQL"],
        "profile_image": "https://images.unsplash.com/photo-1534528741775-53994a69daeb?auto=format&fit=crop&w=400&h=400&q=80",
        "rating": 5.0,
        "reviews": 48
    },
    {
        "name": "Dr. Sophia Chen",
        "email": "sophia.chen.vision@example.com",
        "role": "freelancer",
        "title": "Computer Vision & Deep Learning Specialist",
        "bio": "PhD in Computer Vision. Expert in real-time object detection (YOLOv10), video segmentation, edge ML on Jetson/iOS, and multi-modal embedding architectures.",
        "hourly_rate": 110.0,
        "experience_years": 8,
        "location": "Seattle, WA",
        "skills": ["PyTorch", "OpenCV", "TensorFlow", "CUDA", "YOLO", "Edge ML", "Python"],
        "profile_image": "https://images.unsplash.com/photo-1573496359142-b8d87734a5a2?auto=format&fit=crop&w=400&h=400&q=80",
        "rating": 4.9,
        "reviews": 36
    },
    {
        "name": "Marcus Thorne",
        "email": "marcus.thorne.rag@example.com",
        "role": "freelancer",
        "title": "LLM Fine-Tuning & RAG Systems Architect",
        "bio": "Pioneering production RAG systems with hybrid vector search, context re-ranking, and LoRA/QLoRA adapter tuning. Author of popular open-source agent tooling.",
        "hourly_rate": 125.0,
        "experience_years": 6,
        "location": "Austin, TX",
        "skills": ["LLM Fine-Tuning", "vLLM", "Pinecone", "Qdrant", "Hugging Face", "DeepSpeed"],
        "profile_image": "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?auto=format&fit=crop&w=400&h=400&q=80",
        "rating": 5.0,
        "reviews": 62
    },
    {
        "name": "Elena Rostova",
        "email": "elena.rostova.ui@example.com",
        "role": "freelancer",
        "title": "Next.js & High-Performance UI Engineer",
        "bio": "Crafting pixel-perfect, accessible, and ultra-smooth 60fps web apps for AI companies. Expert in Tailwind CSS, Framer Motion, and complex data visualizations.",
        "hourly_rate": 75.0,
        "experience_years": 5,
        "location": "Berlin, Germany / Remote",
        "skills": ["Next.js", "React 19", "Tailwind CSS", "Framer Motion", "TypeScript", "D3.js"],
        "profile_image": "https://images.unsplash.com/photo-1580489944761-15a19d654956?auto=format&fit=crop&w=400&h=400&q=80",
        "rating": 4.9,
        "reviews": 31
    },
    {
        "name": "David Kim",
        "email": "david.kim.agents@example.com",
        "role": "freelancer",
        "title": "Autonomous Agent Developer (LangGraph, CrewAI)",
        "bio": "Building resilient autonomous worker swarms with tool usage, memory checkpoints, and human-in-the-loop workflows. Automated workflows saving 1000s of work hours.",
        "hourly_rate": 95.0,
        "experience_years": 6,
        "location": "Toronto, Canada",
        "skills": ["LangGraph", "CrewAI", "Python", "FastAPI", "Docker", "Prompt Engineering"],
        "profile_image": "https://images.unsplash.com/photo-1500648767791-00dcc994a43e?auto=format&fit=crop&w=400&h=400&q=80",
        "rating": 4.9,
        "reviews": 44
    },
    {
        "name": "Priya Nair",
        "email": "priya.nair.mlops@example.com",
        "role": "freelancer",
        "title": "MLOps & Cloud Infrastructure Engineer",
        "bio": "Kubernetes, Kubeflow, MLflow, and scalable GPU cluster provisioning on AWS / GCP. Streamlining continuous training pipelines with zero-downtime rollouts.",
        "hourly_rate": 105.0,
        "experience_years": 7,
        "location": "Bangalore, India",
        "skills": ["Kubernetes", "AWS", "GCP", "MLflow", "Terraform", "Docker", "Python"],
        "profile_image": "https://images.unsplash.com/photo-1567532939604-b6b5b0db2604?auto=format&fit=crop&w=400&h=400&q=80",
        "rating": 5.0,
        "reviews": 27
    }
]

def seed():
    with engine.begin() as conn:
        print("Connected to database. Seeding data...")

        # 1. Ensure client user exists
        client_user = conn.execute(text("SELECT id FROM users WHERE role = 'client' LIMIT 1")).fetchone()
        if not client_user:
            res = conn.execute(text("""
                INSERT INTO users (email, name, hashed_password, role, is_active, is_verified, onboarding_status, onboarding_step)
                VALUES ('enterprise.client@company.com', 'Acme Corporation', '$2b$12$e80yqVb/a9qAcmesamplehash', 'client', true, true, 'COMPLETED', 7)
                RETURNING id
            """)).fetchone()
            client_id = res[0]
        else:
            client_id = client_user[0]

        print(f"Using client_id={client_id} for projects.")

        # 2. Clear old generic projects if needed or add new ones
        for proj in PROJECTS_DATA:
            existing = conn.execute(text("SELECT id FROM projects WHERE title = :title"), {"title": proj["title"]}).fetchone()
            if existing:
                conn.execute(text("""
                    UPDATE projects 
                    SET description = :description, category = :category, budget = :budget, 
                        status = :status, attachments = :attachments, updated_at = NOW()
                    WHERE id = :id
                """), {
                    "id": existing[0],
                    "description": proj["description"],
                    "category": proj["category"],
                    "budget": proj["budget"],
                    "status": proj["status"],
                    "attachments": proj["attachments"]
                })
                print(f"Updated project: {proj['title']}")
            else:
                conn.execute(text("""
                    INSERT INTO projects (client_id, title, description, category, budget, status, attachments, created_at, updated_at)
                    VALUES (:client_id, :title, :description, :category, :budget, :status, :attachments, NOW(), NOW())
                """), {
                    "client_id": client_id,
                    "title": proj["title"],
                    "description": proj["description"],
                    "category": proj["category"],
                    "budget": proj["budget"],
                    "status": proj["status"],
                    "attachments": proj["attachments"]
                })
                print(f"Inserted project: {proj['title']}")

        # 3. Seed Freelancers
        for fl in FREELANCERS_DATA:
            user = conn.execute(text("SELECT id FROM users WHERE email = :email"), {"email": fl["email"]}).fetchone()
            if not user:
                res = conn.execute(text("""
                    INSERT INTO users (email, name, hashed_password, role, is_active, is_verified, onboarding_status, onboarding_step)
                    VALUES (:email, :name, '$2b$12$e80yqVb/a9qFreelancerhash', 'freelancer', true, true, 'COMPLETED', 7)
                    RETURNING id
                """), {
                    "email": fl["email"],
                    "name": fl["name"]
                }).fetchone()
                user_id = res[0]
                print(f"Created freelancer user: {fl['name']}")
            else:
                user_id = user[0]
                conn.execute(text("UPDATE users SET name = :name WHERE id = :id"), {"name": fl["name"], "id": user_id})

            # Check profile
            profile = conn.execute(text("SELECT id FROM profiles WHERE user_id = :uid"), {"uid": user_id}).fetchone()
            if not profile:
                conn.execute(text("""
                    INSERT INTO profiles (user_id, title, bio, hourly_rate, experience_years, location, skills, profile_image)
                    VALUES (:uid, :title, :bio, :hourly_rate, :experience_years, :location, :skills, :profile_image)
                """), {
                    "uid": user_id,
                    "title": fl["title"],
                    "bio": fl["bio"],
                    "hourly_rate": fl["hourly_rate"],
                    "experience_years": fl["experience_years"],
                    "location": fl["location"],
                    "skills": fl["skills"],
                    "profile_image": fl["profile_image"]
                })
                print(f"Created profile for: {fl['name']}")
            else:
                conn.execute(text("""
                    UPDATE profiles 
                    SET title = :title, bio = :bio, hourly_rate = :hourly_rate, 
                        experience_years = :experience_years, location = :location, 
                        skills = :skills, profile_image = :profile_image
                    WHERE user_id = :uid
                """), {
                    "uid": user_id,
                    "title": fl["title"],
                    "bio": fl["bio"],
                    "hourly_rate": fl["hourly_rate"],
                    "experience_years": fl["experience_years"],
                    "location": fl["location"],
                    "skills": fl["skills"],
                    "profile_image": fl["profile_image"]
                })
                print(f"Updated profile for: {fl['name']}")

    print("\nDatabase seeding completed successfully!")

if __name__ == "__main__":
    seed()

