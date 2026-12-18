import os
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv("backend/.env")
engine = create_engine(os.getenv("DATABASE_URL"))

NOTIFICATIONS_DATA = [
    {
        "title": "Proposal Accepted by Amazon",
        "content": "Congratulations! Your proposal for 'AI Powered ethics & civic app development' has been accepted. The initial escrow milestone ($420.00) has been funded.",
        "type": "proposal_accepted",
        "is_read": False
    },
    {
        "title": "New Job Invitation from Google",
        "content": "Google talent team has reviewed your profile and invited you to interview for 'Next.js Dashboard for AI Analytics' ($1,500 budget).",
        "type": "new_invitation",
        "is_read": False
    },
    {
        "title": "Payment Released: $1,200.00",
        "content": "Escrow funds for Milestone 1 of 'Autonomous Multi-Agent Orchestration with LangGraph' have been released to your balance.",
        "type": "payment_received",
        "is_read": False
    },
    {
        "title": "Milestone Review in Progress",
        "content": "Your code deliverables for 'Fine-Tuning Llama 3 for Legal Document Analysis' were received by the client and are under final QA review.",
        "type": "milestone_submitted",
        "is_read": True
    },
    {
        "title": "Security Notice: Successful Login",
        "content": "Your account was signed in from Chrome on Windows (IP: 172.16.23.58). If this was you, no action is needed.",
        "type": "security_alert",
        "is_read": True
    },
    {
        "title": "Client Feedback & Rating Received",
        "content": "Stripe Ventures left you a 5-star rating: 'Exceptional domain expertise in streaming LLM architectures! Great work.'",
        "type": "review_received",
        "is_read": False
    }
]

def seed_notifications():
    with engine.begin() as conn:
        print("Connected to database...")
        # Get all users in the system
        users = conn.execute(text("SELECT id, email, name, role FROM users")).fetchall()
        print(f"Found {len(users)} users in the database.")

        inserted_count = 0
        for u in users:
            uid = u[0]
            # Check existing notifications count for this user
            existing = conn.execute(
                text("SELECT count(*) FROM notifications WHERE user_id = :uid"),
                {"uid": uid}
            ).scalar()

            if existing == 0:
                for notif in NOTIFICATIONS_DATA:
                    conn.execute(text("""
                        INSERT INTO notifications (user_id, title, content, type, is_read, created_at)
                        VALUES (:uid, :title, :content, :type, :is_read, NOW() - (INTERVAL '1 hour' * floor(random() * 48)))
                    """), {
                        "uid": uid,
                        "title": notif["title"],
                        "content": notif["content"],
                        "type": notif["type"],
                        "is_read": notif["is_read"]
                    })
                    inserted_count += 1

        print(f"Successfully inserted {inserted_count} notifications across users!")

        total = conn.execute(text("SELECT count(*) FROM notifications")).scalar()
        print(f"Total notifications in database now: {total}")

        # Show sample
        sample = conn.execute(text("SELECT id, user_id, title, type, is_read, created_at FROM notifications LIMIT 6")).fetchall()
        print("\nSample notifications in database:")
        for s in sample:
            print(f"  ID={s[0]} | UserID={s[1]} | Title='{s[2]}' | Type={s[3]} | IsRead={s[4]}")

if __name__ == "__main__":
    seed_notifications()

