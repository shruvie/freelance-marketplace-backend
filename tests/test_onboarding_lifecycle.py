import pytest
import uuid
from fastapi.testclient import TestClient
from main import app

@pytest.fixture(scope="module")
def client():
    with TestClient(app) as test_client:
        yield test_client

def random_email(prefix="test"):
    return f"{prefix}_{uuid.uuid4().hex[:8]}@example.com"

def test_registration_creates_account_with_not_started(client):
    email = random_email("onboarding_reg")
    payload = {
        "email": email,
        "password": "Password123!",
        "full_name": "Lifecycle Tester",
        "role": "freelancer"
    }
    res = client.post("/api/auth/register", json=payload)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["email"] == email
    assert data["onboarding_status"] == "NOT_STARTED"
    assert data["onboarding_step"] == 1
    assert data["onboarding_completed_at"] is None

def test_duplicate_signup_rejected(client):
    email = random_email("dup_user")
    payload = {
        "email": email,
        "password": "Password123!",
        "full_name": "Dup Tester",
        "role": "freelancer"
    }
    res1 = client.post("/api/auth/register", json=payload)
    assert res1.status_code == 200

    res2 = client.post("/api/auth/register", json=payload)
    assert res2.status_code == 400
    assert "already registered" in res2.json().get("detail", "").lower()

def test_login_and_fetch_onboarding_state(client):
    email = random_email("login_check")
    client.post("/api/auth/register", json={
        "email": email,
        "password": "Password123!",
        "full_name": "Login Tester",
        "role": "freelancer"
    })

    # Login
    login_res = client.post("/api/auth/login", data={"username": email, "password": "Password123!"})
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Fetch onboarding status
    status_res = client.get("/api/users/onboarding/status", headers=headers)
    assert status_res.status_code == 200
    status_data = status_res.json()
    assert status_data["onboarding_status"] == "NOT_STARTED"
    assert status_data["onboarding_step"] == 1
    assert status_data["role"] == "freelancer"

def test_incomplete_user_forbidden_from_dashboard_actions(client):
    email = random_email("incomplete_client")
    client.post("/api/auth/register", json={
        "email": email,
        "password": "Password123!",
        "full_name": "Incomplete Client",
        "role": "client"
    })
    token = client.post("/api/auth/login", data={"username": email, "password": "Password123!"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Attempt dashboard operation (create project) before onboarding
    project_payload = {
        "title": "Bypass Project",
        "description": "Should fail with 403",
        "category": "Web Dev",
        "budget": 500.0
    }
    proj_res = client.post("/api/projects/", json=project_payload, headers=headers)
    assert proj_res.status_code == 403
    detail = proj_res.json().get("detail", {})
    assert detail.get("error") == "Onboarding incomplete"

def test_step_progress_persistence_and_transitions(client):
    email = random_email("stepper")
    client.post("/api/auth/register", json={
        "email": email,
        "password": "Password123!",
        "full_name": "Step Tester",
        "role": "freelancer"
    })
    token = client.post("/api/auth/login", data={"username": email, "password": "Password123!"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Start onboarding
    start_res = client.post("/api/users/onboarding/start", headers=headers)
    assert start_res.status_code == 200
    assert start_res.json()["onboarding_status"] == "IN_PROGRESS"

    # 2. Save Step 1 (Location)
    step1_res = client.put("/api/users/onboarding/step", json={
        "step": 1,
        "location": "New York, NY"
    }, headers=headers)
    assert step1_res.status_code == 200
    assert step1_res.json()["onboarding_step"] >= 2
    assert step1_res.json()["profile"]["location"] == "New York, NY"

    # 3. Save Step 2 (Title & Bio)
    step2_res = client.put("/api/users/onboarding/step", json={
        "step": 2,
        "title": "Senior AI Architect",
        "bio": "Building scalable LLM systems"
    }, headers=headers)
    assert step2_res.status_code == 200
    assert step2_res.json()["onboarding_step"] >= 3
    assert step2_res.json()["profile"]["title"] == "Senior AI Architect"

    # 4. Progress survives session refresh (fetch status again)
    check_res = client.get("/api/users/onboarding/status", headers=headers)
    assert check_res.status_code == 200
    data = check_res.json()
    assert data["onboarding_status"] == "IN_PROGRESS"
    assert data["profile"]["location"] == "New York, NY"
    assert data["profile"]["title"] == "Senior AI Architect"

def test_server_side_validation_rejects_premature_completion(client):
    email = random_email("premature_user")
    client.post("/api/auth/register", json={
        "email": email,
        "password": "Password123!",
        "full_name": "Premature Freelancer",
        "role": "freelancer"
    })
    token = client.post("/api/auth/login", data={"username": email, "password": "Password123!"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Attempt to complete onboarding immediately without skills or title
    comp_res = client.post("/api/users/onboarding/complete", headers=headers)
    assert comp_res.status_code == 400
    assert "missing required fields" in comp_res.json().get("detail", "").lower()

    # Verify status is still not completed
    status_res = client.get("/api/users/onboarding/status", headers=headers)
    assert status_res.json()["onboarding_status"] != "COMPLETED"

def test_full_onboarding_completion_and_dashboard_unlocked(client):
    email = random_email("complete_client")
    client.post("/api/auth/register", json={
        "email": email,
        "password": "Password123!",
        "full_name": "Valid Client",
        "role": "client"
    })
    token = client.post("/api/auth/login", data={"username": email, "password": "Password123!"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Save required client profile fields
    step_res = client.put("/api/users/onboarding/step", json={
        "step": 1,
        "location": "San Francisco, CA",
        "company_name": "Acme Ventures",
        "industry": "Artificial Intelligence"
    }, headers=headers)
    assert step_res.status_code == 200

    # Complete onboarding
    comp_res = client.post("/api/users/onboarding/complete", headers=headers)
    assert comp_res.status_code == 200
    comp_data = comp_res.json()
    assert comp_data["onboarding_status"] == "COMPLETED"
    assert comp_data["onboarding_completed_at"] is not None

    # Verify dashboard operation (create project) is now allowed
    proj_res = client.post("/api/projects/", json={
        "title": "Authorized Project",
        "description": "Onboarding is complete",
        "category": "AI Development",
        "budget": 2500.0
    }, headers=headers)
    assert proj_res.status_code == 200
    assert proj_res.json()["title"] == "Authorized Project"

def test_idempotent_repeated_completion(client):
    email = random_email("idempotent_user")
    client.post("/api/auth/register", json={
        "email": email,
        "password": "Password123!",
        "full_name": "Idempotent User",
        "role": "freelancer"
    })
    token = client.post("/api/auth/login", data={"username": email, "password": "Password123!"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Provide required freelancer fields
    client.put("/api/users/onboarding/step", json={
        "step": 1,
        "location": "Boston, MA",
        "title": "Staff Engineer",
        "skills": ["Python", "FastAPI", "React"]
    }, headers=headers)

    # First completion
    res1 = client.post("/api/users/onboarding/complete", headers=headers)
    assert res1.status_code == 200
    t1 = res1.json()["onboarding_completed_at"]

    # Second completion (must succeed without error or corrupted state)
    res2 = client.post("/api/users/onboarding/complete", headers=headers)
    assert res2.status_code == 200
    assert res2.json()["onboarding_status"] == "COMPLETED"

def test_unauthenticated_requests_rejected(client):
    # No auth header
    res1 = client.get("/api/users/me")
    assert res1.status_code == 401

    res2 = client.get("/api/users/onboarding/status")
    assert res2.status_code == 401

    res3 = client.post("/api/users/onboarding/complete")
    assert res3.status_code == 401

