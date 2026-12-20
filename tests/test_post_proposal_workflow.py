import uuid
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from main import app
from db.database import SessionLocal
from db.models import Notification


def _iso_day(offset_days: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=offset_days)).date().isoformat()


def _rand_email(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}@example.com"


def _cleanup_test_entities(user_ids: list[int], project_ids: list[int]):
    if not user_ids and not project_ids:
        return
    db = SessionLocal()
    try:
        if project_ids:
            pids = tuple(project_ids)
            c_rows = db.execute(text("SELECT id FROM contracts WHERE project_id IN :pids"), {"pids": pids}).fetchall()
            c_ids = tuple(r[0] for r in c_rows)
            o_rows = db.execute(text("SELECT id FROM offers WHERE project_id IN :pids"), {"pids": pids}).fetchall()
            o_ids = tuple(r[0] for r in o_rows)

            db.execute(text("DELETE FROM notifications WHERE project_id IN :pids"), {"pids": pids})
            db.execute(text("DELETE FROM activity_logs WHERE project_id IN :pids"), {"pids": pids})
            db.execute(text("DELETE FROM messages WHERE project_id IN :pids"), {"pids": pids})

            if c_ids:
                db.execute(text("DELETE FROM milestone_reviews WHERE milestone_id IN (SELECT id FROM milestones WHERE contract_id IN :cids)"), {"cids": c_ids})
                db.execute(text("DELETE FROM milestone_submissions WHERE contract_id IN :cids"), {"cids": c_ids})
                db.execute(text("DELETE FROM payments WHERE contract_id IN :cids"), {"cids": c_ids})
                db.execute(text("DELETE FROM milestones WHERE contract_id IN :cids"), {"cids": c_ids})
                db.execute(
                    text("DELETE FROM contract_amendment_acceptances WHERE amendment_id IN (SELECT id FROM contract_amendments WHERE contract_id IN :cids)"),
                    {"cids": c_ids},
                )
                db.execute(text("UPDATE contract_amendments SET resulting_version_id = NULL WHERE contract_id IN :cids"), {"cids": c_ids})
                db.execute(text("DELETE FROM contract_acceptances WHERE contract_id IN :cids"), {"cids": c_ids})
                db.execute(text("UPDATE contracts SET current_version_id = NULL WHERE id IN :cids"), {"cids": c_ids})
                db.execute(text("DELETE FROM contract_versions WHERE contract_id IN :cids"), {"cids": c_ids})
                db.execute(text("DELETE FROM contract_amendments WHERE contract_id IN :cids"), {"cids": c_ids})
                db.execute(text("UPDATE project_conversations SET contract_id = NULL WHERE contract_id IN :cids"), {"cids": c_ids})
                db.execute(text("DELETE FROM contracts WHERE id IN :cids"), {"cids": c_ids})

            if o_ids:
                db.execute(text("UPDATE offers SET current_version_id = NULL, accepted_version_id = NULL WHERE id IN :oids"), {"oids": o_ids})
                db.execute(text("DELETE FROM offer_milestones WHERE offer_version_id IN (SELECT id FROM offer_versions WHERE offer_id IN :oids)"), {"oids": o_ids})
                db.execute(text("DELETE FROM offer_versions WHERE offer_id IN :oids"), {"oids": o_ids})
                db.execute(text("DELETE FROM offers WHERE id IN :oids"), {"oids": o_ids})

            db.execute(text("DELETE FROM project_conversations WHERE project_id IN :pids"), {"pids": pids})
            db.execute(text("DELETE FROM proposals WHERE project_id IN :pids"), {"pids": pids})
            db.execute(text("DELETE FROM projects WHERE id IN :pids"), {"pids": pids})

        if user_ids:
            uids = tuple(user_ids)
            db.execute(text("DELETE FROM notifications WHERE user_id IN :uids"), {"uids": uids})
            db.execute(text("DELETE FROM messages WHERE sender_id IN :uids OR receiver_id IN :uids"), {"uids": uids})
            db.execute(text("DELETE FROM profiles WHERE user_id IN :uids"), {"uids": uids})
            db.execute(text("DELETE FROM users WHERE id IN :uids"), {"uids": uids})

        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


def _create_onboarded_user(client: TestClient, role: str, name: str):
    email = _rand_email(role)
    reg = client.post(
        "/api/auth/register",
        json={"email": email, "password": "Password123!", "full_name": name, "role": role},
    )
    assert reg.status_code == 200, reg.text
    user_id = reg.json()["id"]

    tok = client.post("/api/auth/login", data={"username": email, "password": "Password123!"})
    assert tok.status_code == 200, tok.text
    headers = {"Authorization": f"Bearer {tok.json()['access_token']}"}

    if role == "client":
        step = client.put(
            "/api/users/onboarding/step",
            json={
                "step": 1,
                "location": "Bengaluru, IN",
                "company_name": "Veridian Labs",
                "industry": "Software",
            },
            headers=headers,
        )
    else:
        step = client.put(
            "/api/users/onboarding/step",
            json={
                "step": 1,
                "location": "Pune, IN",
                "title": "Full-Stack Product Engineer",
                "bio": "Delivering FastAPI and Next.js web applications.",
                "skills": ["Next.js", "FastAPI", "PostgreSQL"],
                "hourly_rate": 65.0,
                "experience_level": "Senior",
            },
            headers=headers,
        )
    assert step.status_code == 200, step.text

    comp = client.post("/api/users/onboarding/complete", headers=headers)
    assert comp.status_code == 200, comp.text
    return {"id": user_id, "email": email, "name": name, "headers": headers}


def test_complete_post_proposal_workflow_end_to_end():
    created_users = []
    created_projects = []

    with TestClient(app) as tc:
        try:
            client_u = _create_onboarded_user(tc, "client", "Ananya Client")
            freelancer_u = _create_onboarded_user(tc, "freelancer", "Rohan Freelancer")
            outsider_u = _create_onboarded_user(tc, "freelancer", "Mallory Outsider")
            created_users.extend([client_u["id"], freelancer_u["id"], outsider_u["id"]])

            # Client posts project
            proj_res = tc.post(
                "/api/projects/",
                json={
                    "title": "AI Analytics Customer Portal",
                    "description": "Build role-based analytics dashboard and REST endpoints.",
                    "category": "Web Development",
                    "budget": 3000.0,
                    "budget_type": "fixed",
                    "estimated_duration": "1 month",
                },
                headers=client_u["headers"],
            )
            assert proj_res.status_code == 200, proj_res.text
            project_id = proj_res.json()["id"]
            created_projects.append(project_id)

            # Freelancer applies with proposal
            prop_res = tc.post(
                "/api/proposals/",
                json={
                    "project_id": project_id,
                    "cover_letter": "I built similar customer analytics portals with FastAPI and Next.js.",
                    "proposed_price": 2800.0,
                    "estimated_delivery": "3 weeks",
                },
                headers=freelancer_u["headers"],
            )
            assert prop_res.status_code == 201, prop_res.text
            proposal_id = prop_res.json()["proposal"]["id"]

            # ------------------------------------------------------------------
            # 1. SHORTLISTING & PUBLIC PROFILE (NON-HIRING + NO AUTO-CHAT)
            # ------------------------------------------------------------------
            bad_sl = tc.patch(
                f"/api/proposals/{proposal_id}/shortlist",
                json={"is_shortlisted": True},
                headers=outsider_u["headers"],
            )
            assert bad_sl.status_code == 403

            sl_res = tc.patch(
                f"/api/proposals/{proposal_id}/shortlist",
                json={"is_shortlisted": True},
                headers=client_u["headers"],
            )
            assert sl_res.status_code == 200, sl_res.text
            assert sl_res.json()["status"] == "shortlisted"
            assert sl_res.json()["isShortlisted"] is True

            # Verify notification states shortlisting does NOT mean hired
            db = SessionLocal()
            try:
                fl_notifs = (
                    db.query(Notification)
                    .filter(Notification.user_id == freelancer_u["id"], Notification.proposal_id == proposal_id)
                    .all()
                )
                assert any(
                    "not mean you have been hired" in (n.content or "").lower()
                    and n.type == "proposal_shortlisted"
                    for n in fl_notifs
                ), f"Expected non-hiring shortlist notification, got {[n.content for n in fl_notifs]}"
            finally:
                db.close()

            # Verify freelancer's proposal list reflects Shortlisted
            fl_props = tc.get("/api/proposals/", headers=freelancer_u["headers"])
            assert fl_props.status_code == 200
            mine_prop = next(p for p in fl_props.json() if p["id"] == proposal_id)
            assert mine_prop["status"] == "Shortlisted"
            assert mine_prop["isShortlisted"] is True

            # Client opens freelancer public profile
            pub_prof = tc.get(f"/api/users/freelancers/{freelancer_u['id']}/public", headers=client_u["headers"])
            assert pub_prof.status_code == 200, pub_prof.text
            assert pub_prof.json()["name"] == "Rohan Freelancer"
            assert "Next.js" in pub_prof.json()["skills"]

            # ------------------------------------------------------------------
            # 2. PROJECT DISCUSSION & CHAT (NO AUTO MESSAGE, NO CONTRACT MUTATION)
            # ------------------------------------------------------------------
            unauth_disc = tc.get(f"/api/discussions/projects/{project_id}", headers=outsider_u["headers"])
            assert unauth_disc.status_code == 403

            disc_before = tc.get(
                f"/api/discussions/projects/{project_id}?proposal_id={proposal_id}",
                headers=client_u["headers"],
            )
            assert disc_before.status_code == 200, disc_before.text
            # Must NOT auto-send personal chat messages on shortlisting
            assert [m for m in disc_before.json()["messages"] if m["messageType"] == "user"] == []

            msg1 = tc.post(
                f"/api/discussions/projects/{project_id}/messages",
                json={"proposal_id": proposal_id, "message": "Hi Rohan, let's clarify MVP scope."},
                headers=client_u["headers"],
            )
            assert msg1.status_code == 201, msg1.text
            msg2 = tc.post(
                f"/api/discussions/projects/{project_id}/messages",
                json={"proposal_id": proposal_id, "message": "Sure! Happy to start Monday and deliver in 2 milestones."},
                headers=freelancer_u["headers"],
            )
            assert msg2.status_code == 201, msg2.text

            my_disc = tc.get("/api/discussions/my", headers=freelancer_u["headers"])
            assert my_disc.status_code == 200
            assert any(d["projectId"] == project_id and d["isShortlisted"] for d in my_disc.json())

            # ------------------------------------------------------------------
            # 3. STRUCTURED OFFER & NEGOTIATION WORKFLOW + SERVER VALIDATION
            # ------------------------------------------------------------------
            start_d = _iso_day(1)
            m1_due = _iso_day(10)
            m2_due = _iso_day(20)
            end_d = _iso_day(25)

            base_offer = {
                "project_id": project_id,
                "proposal_id": proposal_id,
                "freelancer_id": freelancer_u["id"],
                "scope_summary": "Build analytics dashboard UI and reporting APIs.",
                "deliverables": "Responsive React dashboard, OpenAPI docs, PostgreSQL schema.",
                "total_price": 2500.0,
                "currency": "USD",
                "estimated_start_date": start_d,
                "completion_deadline": end_d,
                "revision_policy": "Up to 2 rounds of revisions per milestone within 5 days.",
                "payment_arrangement": "External UPI / bank transfer within 3 business days of milestone approval.",
                "additional_terms": "Weekly progress demos every Friday.",
                "milestones": [
                    {
                        "title": "Backend APIs & Schema",
                        "description": "FastAPI endpoints and Postgres migrations",
                        "deliverables": "REST endpoints + unit tests",
                        "amount": 1000.0,
                        "due_date": m1_due,
                    },
                    {
                        "title": "Frontend Dashboard & Export",
                        "description": "Charts and CSV export UI",
                        "deliverables": "Next.js pages + responsive layout",
                        "amount": 1500.0,
                        "due_date": m2_due,
                    },
                ],
                "save_as_draft": False,
            }

            # Reject milestone sum mismatch
            bad_sum = {**base_offer, "total_price": 3000.0}
            assert tc.post("/api/offers/", json=bad_sum, headers=client_u["headers"]).status_code == 400

            # Reject zero/negative total price
            assert tc.post("/api/offers/", json={**base_offer, "total_price": 0.0}, headers=client_u["headers"]).status_code == 400

            # Reject completion date before start date
            assert (
                tc.post(
                    "/api/offers/",
                    json={**base_offer, "completion_deadline": _iso_day(-1)},
                    headers=client_u["headers"],
                ).status_code
                == 400
            )

            # Reject outsider
            assert tc.post("/api/offers/", json=base_offer, headers=outsider_u["headers"]).status_code == 403

            # Decline flow check on Offer A
            offer_a_res = tc.post("/api/offers/", json=base_offer, headers=client_u["headers"])
            assert offer_a_res.status_code == 201, offer_a_res.text
            offer_a_id = offer_a_res.json()["id"]
            assert offer_a_res.json()["status"] == "Pending Response"
            decl_res = tc.post(
                f"/api/offers/{offer_a_id}/decline",
                json={"note": "Need higher budget for CSV export"},
                headers=freelancer_u["headers"],
            )
            assert decl_res.status_code == 200
            assert decl_res.json()["status"] == "Declined"

            # Withdraw flow check on Offer B
            offer_b_res = tc.post("/api/offers/", json=base_offer, headers=client_u["headers"])
            assert offer_b_res.status_code == 201
            offer_b_id = offer_b_res.json()["id"]
            wd_res = tc.post(
                f"/api/offers/{offer_b_id}/withdraw",
                json={"note": "Revising internal timeline first"},
                headers=client_u["headers"],
            )
            assert wd_res.status_code == 200
            assert wd_res.json()["status"] == "Withdrawn"

            # Draft -> Edit Draft -> Send -> Counteroffer -> Accept on Offer C
            draft_res = tc.post(
                "/api/offers/",
                json={**base_offer, "total_price": 2400.0, "milestones": [{**base_offer["milestones"][0], "amount": 900.0}, base_offer["milestones"][1]], "save_as_draft": True},
                headers=client_u["headers"],
            )
            assert draft_res.status_code == 201, draft_res.text
            offer_id = draft_res.json()["id"]
            assert draft_res.json()["status"] == "Draft"

            edit_draft = tc.put(
                f"/api/offers/{offer_id}/draft",
                json=base_offer,
                headers=client_u["headers"],
            )
            assert edit_draft.status_code == 200, edit_draft.text
            assert edit_draft.json()["currentVersion"]["totalPrice"] == 2500.0

            send_res = tc.post(f"/api/offers/{offer_id}/send", headers=client_u["headers"])
            assert send_res.status_code == 200, send_res.text
            assert send_res.json()["status"] == "Pending Response"

            # Freelancer counteroffers with 2800 (v2); v1 must remain preserved as superseded
            counter_payload = {
                **base_offer,
                "total_price": 2800.0,
                "change_summary": "Increased scope for automated PDF reporting module",
                "milestones": [
                    {**base_offer["milestones"][0], "amount": 1200.0},
                    {**base_offer["milestones"][1], "amount": 1600.0},
                ],
            }
            co_res = tc.post(f"/api/offers/{offer_id}/counteroffer", json=counter_payload, headers=freelancer_u["headers"])
            assert co_res.status_code == 201, co_res.text
            co_data = co_res.json()
            assert co_data["status"] == "Pending Response"
            assert co_data["latestVersionNumber"] == 4
            assert len(co_data["versions"]) == 4
            v3_saved = next(v for v in co_data["versions"] if v["versionNumber"] == 3)
            assert v3_saved["status"] == "Counteroffered"
            assert v3_saved["totalPrice"] == 2500.0

            # Client accepts counteroffer v2
            acc_offer_res = tc.post(f"/api/offers/{offer_id}/accept", headers=client_u["headers"])
            assert acc_offer_res.status_code == 200, acc_offer_res.text
            assert acc_offer_res.json()["status"] == "Accepted"
            assert acc_offer_res.json()["acceptedVersionId"] == co_data["currentVersion"]["id"]

            # Accepted offer cannot be modified silently
            assert tc.put(f"/api/offers/{offer_id}/draft", json=base_offer, headers=client_u["headers"]).status_code in (400, 409)
            assert tc.post(f"/api/offers/{offer_id}/counteroffer", json=counter_payload, headers=freelancer_u["headers"]).status_code in (400, 409)

            # Verify offer acceptance did NOT automatically create or activate a contract
            contracts_yet = tc.get("/api/contracts/", headers=client_u["headers"]).json()
            assert not any(c["projectId"] == project_id for c in contracts_yet)

            # ------------------------------------------------------------------
            # 4. CONTRACT GENERATION, PDF DOWNLOAD & CHANGE REQUEST -> v2
            # ------------------------------------------------------------------
            gen_res = tc.post(
                "/api/contracts/generate-from-offer",
                json={"offer_id": offer_id},
                headers=client_u["headers"],
            )
            assert gen_res.status_code == 201, gen_res.text
            ws1 = gen_res.json()
            contract_id = ws1["contract"]["id"]
            v1_contract_ver_id = ws1["currentVersion"]["id"]
            assert ws1["contract"]["status"] == "pending_acceptance"
            assert ws1["contract"]["latestVersionNumber"] == 1

            # Verify PDF binary output
            pdf_res = tc.get(f"/api/contracts/{contract_id}/pdf", headers=freelancer_u["headers"])
            assert pdf_res.status_code == 200, pdf_res.text
            assert pdf_res.headers["content-type"].startswith("application/pdf")
            assert pdf_res.content.startswith(b"%PDF-1.4")
            assert len(pdf_res.content) > 800

            # Freelancer requests changes before acceptance
            req_chg = tc.post(
                f"/api/contracts/{contract_id}/request-changes",
                json={"reason": "Clarify payment window as 2 business days in clause"},
                headers=freelancer_u["headers"],
            )
            assert req_chg.status_code == 200, req_chg.text
            assert req_chg.json()["contract"]["status"] == "revision_requested"

            # Offer re-negotiates & generates revised Contract v2 while preserving Contract v1
            rev_offer = tc.post(
                f"/api/offers/{offer_id}/counteroffer",
                json={
                    **counter_payload,
                    "payment_arrangement": "External UPI / NEFT within 2 business days of milestone approval.",
                    "change_summary": "Shortened payment turnaround to 2 business days",
                },
                headers=client_u["headers"],
            )
            assert rev_offer.status_code == 201, rev_offer.text
            v4_superseded = next(v for v in rev_offer.json()["versions"] if v["versionNumber"] == 4)
            assert v4_superseded["status"] == "Superseded"
            assert tc.post(f"/api/offers/{offer_id}/accept", headers=freelancer_u["headers"]).status_code == 200

            gen_v2 = tc.post(
                "/api/contracts/generate-from-offer",
                json={"offer_id": offer_id, "contract_id": contract_id},
                headers=client_u["headers"],
            )
            assert gen_v2.status_code in (200, 201), gen_v2.text
            ws2 = gen_v2.json()
            v2_contract_ver_id = ws2["currentVersion"]["id"]
            assert ws2["contract"]["latestVersionNumber"] == 2
            assert ws2["contract"]["status"] == "pending_acceptance"
            assert len(ws2["versions"]) == 2
            assert v1_contract_ver_id != v2_contract_ver_id

            # ------------------------------------------------------------------
            # 5. CONTRACT ACCEPTANCE, VERSION LOCKING & ACTIVATION
            # ------------------------------------------------------------------
            # Outsider blocked
            assert (
                tc.post(
                    f"/api/contracts/{contract_id}/accept",
                    json={"contract_version_id": v2_contract_ver_id, "acknowledgment_accepted": True},
                    headers=outsider_u["headers"],
                ).status_code
                == 403
            )

            # Wrong (outdated v1) version rejected
            assert (
                tc.post(
                    f"/api/contracts/{contract_id}/accept",
                    json={"contract_version_id": v1_contract_ver_id, "acknowledgment_accepted": True},
                    headers=client_u["headers"],
                ).status_code
                == 409
            )

            # Client accepts v2 -> still pending_acceptance until freelancer also accepts
            acc_c = tc.post(
                f"/api/contracts/{contract_id}/accept",
                json={"contract_version_id": v2_contract_ver_id, "acknowledgment_accepted": True},
                headers=client_u["headers"],
            )
            assert acc_c.status_code == 200, acc_c.text
            assert acc_c.json()["contract"]["status"] == "pending_acceptance"
            assert acc_c.json()["acceptanceState"]["clientAccepted"] is True
            assert acc_c.json()["acceptanceState"]["freelancerAccepted"] is False

            # Duplicate acceptance by client blocked
            assert (
                tc.post(
                    f"/api/contracts/{contract_id}/accept",
                    json={"contract_version_id": v2_contract_ver_id, "acknowledgment_accepted": True},
                    headers=client_u["headers"],
                ).status_code
                == 409
            )

            # Freelancer accepts v2 -> activates + locks contract + spawns milestones
            acc_f = tc.post(
                f"/api/contracts/{contract_id}/accept",
                json={"contract_version_id": v2_contract_ver_id, "acknowledgment_accepted": True},
                headers=freelancer_u["headers"],
            )
            assert acc_f.status_code == 200, acc_f.text
            ws_active = acc_f.json()
            assert ws_active["contract"]["status"] == "active"
            assert ws_active["currentVersion"]["isLocked"] is True
            assert ws_active["acceptanceState"]["bothAccepted"] is True
            assert len(ws_active["milestones"]) == 2
            assert all(m["status"] == "not_started" and m["paymentStatus"] == "unpaid" for m in ws_active["milestones"])

            # Locked contract cannot silently request changes or regenerate from offer
            assert (
                tc.post(
                    f"/api/contracts/{contract_id}/request-changes",
                    json={"reason": "Silent change attempt"},
                    headers=client_u["headers"],
                ).status_code
                == 409
            )

            # ------------------------------------------------------------------
            # 6. FORMAL POST-ACTIVATION AMENDMENT WORKFLOW
            # ------------------------------------------------------------------
            m1_id = ws_active["milestones"][0]["id"]
            m2_id = ws_active["milestones"][1]["id"]
            am_res = tc.post(
                f"/api/contracts/{contract_id}/amendments",
                json={
                    "reason": "Add audit log widget to Milestone 2 and adjust deadline +2 days",
                    "scope_summary": "Build analytics dashboard UI, reporting APIs, and audit widget.",
                    "deliverables": "Responsive dashboard, OpenAPI docs, audit log widget.",
                    "total_price": 2800.0,
                    "currency": "USD",
                    "estimated_start_date": start_d,
                    "completion_deadline": _iso_day(27),
                    "revision_policy": "Up to 2 rounds of revisions per milestone within 5 days.",
                    "payment_arrangement": "External UPI / NEFT within 2 business days of milestone approval.",
                    "milestones": [
                        {
                            "id": m1_id,
                            "title": "Backend APIs & Schema",
                            "deliverables": "REST endpoints + unit tests",
                            "amount": 1200.0,
                            "due_date": m1_due,
                        },
                        {
                            "id": m2_id,
                            "title": "Frontend Dashboard, Export & Audit Widget",
                            "deliverables": "Next.js pages + audit widget",
                            "amount": 1600.0,
                            "due_date": m2_due,
                        },
                    ],
                },
                headers=client_u["headers"],
            )
            assert am_res.status_code == 201, am_res.text
            am_id = am_res.json()["amendments"][0]["id"]
            # Contract version stays at v2 until other party accepts
            assert am_res.json()["contract"]["latestVersionNumber"] == 2

            am_accept = tc.post(
                f"/api/contracts/{contract_id}/amendments/{am_id}/respond",
                json={"action": "accept", "note": "Agreed to add audit widget"},
                headers=freelancer_u["headers"],
            )
            assert am_accept.status_code == 200, am_accept.text
            assert am_accept.json()["contract"]["latestVersionNumber"] == 3
            assert am_accept.json()["currentVersion"]["isLocked"] is True

            # ------------------------------------------------------------------
            # 7. MILESTONE LIFECYCLE, SUBMISSIONS, REVISIONS & SEPARATE PAYMENTS
            # ------------------------------------------------------------------
            # Cannot review a not_started milestone
            assert (
                tc.post(
                    f"/api/milestones/{m1_id}/review",
                    json={"decision": "approved"},
                    headers=client_u["headers"],
                ).status_code
                in (400, 409)
            )

            assert tc.post(f"/api/milestones/{m1_id}/start", headers=freelancer_u["headers"]).status_code == 200
            sub1 = tc.post(
                f"/api/milestones/{m1_id}/submit",
                json={
                    "notes": "Completed FastAPI analytics schema and endpoints.",
                    "links": [{"label": "PR #12", "url": "https://github.com/example/pr/12"}],
                    "attachments": [{"name": "openapi.json", "url": "https://files.example.com/openapi.json"}],
                },
                headers=freelancer_u["headers"],
            )
            assert sub1.status_code == 201, sub1.text
            assert sub1.json()["milestone"]["status"] == "submitted"
            assert len(sub1.json()["submissions"]) == 1

            # Requesting revision without feedback rejected
            assert (
                tc.post(
                    f"/api/milestones/{m1_id}/review",
                    json={"decision": "revision_requested", "feedback": ""},
                    headers=client_u["headers"],
                ).status_code
                == 400
            )

            rev_ms1 = tc.post(
                f"/api/milestones/{m1_id}/review",
                json={"decision": "revision_requested", "feedback": "Please add pagination cursor params."},
                headers=client_u["headers"],
            )
            assert rev_ms1.status_code == 200, rev_ms1.text
            assert rev_ms1.json()["milestone"]["status"] == "revision_requested"
            assert rev_ms1.json()["milestone"]["revisionCount"] == 1

            # Resubmit v2
            sub2 = tc.post(
                f"/api/milestones/{m1_id}/submit",
                json={
                    "notes": "Added cursor pagination + updated tests.",
                    "links": [{"label": "Commit abc", "url": "https://github.com/example/commit/abc"}],
                    "attachments": [],
                },
                headers=freelancer_u["headers"],
            )
            assert sub2.status_code == 201, sub2.text
            assert len(sub2.json()["submissions"]) == 2

            # Approve submission -> milestone approved, payment_status MUST STAY 'unpaid'
            app_ms1 = tc.post(
                f"/api/milestones/{m1_id}/review",
                json={"decision": "approved", "feedback": "Looks solid!"},
                headers=client_u["headers"],
            )
            assert app_ms1.status_code == 200, app_ms1.text
            assert app_ms1.json()["milestone"]["status"] == "approved"
            assert app_ms1.json()["milestone"]["paymentStatus"] == "unpaid"

            comp_ms1 = tc.post(f"/api/milestones/{m1_id}/complete", headers=client_u["headers"])
            assert comp_ms1.status_code == 200
            assert comp_ms1.json()["milestone"]["status"] == "completed"
            assert comp_ms1.json()["milestone"]["paymentStatus"] == "unpaid"

            # Complete Milestone 2 cleanly
            assert (
                tc.post(
                    f"/api/milestones/{m2_id}/submit",
                    json={"notes": "Dashboard + audit widget deployed.", "links": [], "attachments": []},
                    headers=freelancer_u["headers"],
                ).status_code
                == 201
            )
            assert (
                tc.post(
                    f"/api/milestones/{m2_id}/review",
                    json={"decision": "approved", "feedback": "All deliverables verified."},
                    headers=client_u["headers"],
                ).status_code
                == 200
            )

            # ------------------------------------------------------------------
            # 8. EXTERNAL PAYMENT TRACKING (UPI / BANK) & PROJECT CLOSURE
            # ------------------------------------------------------------------
            # Closure must fail before payments are recorded & confirmed
            pre_close = tc.get(f"/api/contracts/{contract_id}/closure-summary", headers=client_u["headers"]).json()
            assert pre_close["canClose"] is False
            assert pre_close["outstandingAmount"] == 2800.0
            assert tc.post(f"/api/contracts/{contract_id}/close", json={}, headers=client_u["headers"]).status_code in (400, 409)

            # Client records UPI payment for Milestone 1
            p1_res = tc.post(
                f"/api/contracts/{contract_id}/payments",
                json={
                    "milestone_id": m1_id,
                    "amount": 1200.0,
                    "currency": "USD",
                    "payment_method": "upi",
                    "payment_reference": "UPI-REF-99112233",
                    "payment_date": _iso_day(0),
                    "proof_url": "https://receipts.example.com/upi-1.png",
                    "notes": "Transferred via UPI",
                },
                headers=client_u["headers"],
            )
            assert p1_res.status_code == 201, p1_res.text
            p1_id = p1_res.json()["id"]
            assert p1_res.json()["confirmationStatus"] == "pending_confirmation"

            # Freelancer confirms UPI payment #1
            c1_res = tc.patch(
                f"/api/payments/{p1_id}/confirm",
                json={"action": "confirm", "note": "Received in HDFC account"},
                headers=freelancer_u["headers"],
            )
            assert c1_res.status_code == 200, c1_res.text
            assert c1_res.json()["confirmationStatus"] == "confirmed"

            # Client records Bank Transfer for Milestone 2 -> freelancer initially disputes, closure blocked -> then confirms
            p2_res = tc.post(
                f"/api/contracts/{contract_id}/payments",
                json={
                    "milestone_id": m2_id,
                    "amount": 1600.0,
                    "currency": "USD",
                    "payment_method": "bank_transfer",
                    "payment_reference": "NEFT-88442211",
                    "payment_date": _iso_day(0),
                },
                headers=client_u["headers"],
            )
            assert p2_res.status_code == 201, p2_res.text
            p2_id = p2_res.json()["id"]

            d2_res = tc.patch(
                f"/api/payments/{p2_id}/confirm",
                json={"action": "dispute", "note": "NEFT batch still clearing"},
                headers=freelancer_u["headers"],
            )
            assert d2_res.status_code == 200
            assert d2_res.json()["confirmationStatus"] == "disputed"
            assert tc.post(f"/api/contracts/{contract_id}/close", json={}, headers=client_u["headers"]).status_code in (400, 409)

            # Once bank transfer clears, freelancer confirms payment #2
            c2_res = tc.patch(
                f"/api/payments/{p2_id}/confirm",
                json={"action": "confirm", "note": "NEFT settled and verified"},
                headers=freelancer_u["headers"],
            )
            assert c2_res.status_code == 200
            assert c2_res.json()["confirmationStatus"] == "confirmed"

            # Now close contract & project
            close_res = tc.post(
                f"/api/contracts/{contract_id}/close",
                json={"closure_notes": "All deliverables verified and external payments confirmed."},
                headers=client_u["headers"],
            )
            assert close_res.status_code == 200, close_res.text
            closed_ws = close_res.json()
            assert closed_ws["contract"]["status"] == "completed"
            assert closed_ws["contract"]["projectStatus"] == "completed"
            assert closed_ws["closureSummary"]["finalContractVersion"] == 3
            assert closed_ws["closureSummary"]["confirmedAmount"] == 2800.0
            assert closed_ws["closureSummary"]["outstandingAmount"] == 0.0
        finally:
            _cleanup_test_entities(created_users, created_projects)
