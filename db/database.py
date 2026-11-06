import socket
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from core.config import settings

# Safe DNS fallback for cloud PostgreSQL hosts (e.g. Neon) if local ISP/router DNS refuses
_orig_getaddrinfo = socket.getaddrinfo
def _fallback_getaddrinfo(host, port, *args, **kwargs):
    try:
        return _orig_getaddrinfo(host, port, *args, **kwargs)
    except socket.gaierror:
        if "neon.tech" in str(host):
            try:
                import urllib.request, json
                with urllib.request.urlopen(f"https://dns.google/resolve?name={host}&type=A", timeout=5) as resp:
                    data = json.loads(resp.read().decode())
                    ips = [ans["data"] for ans in data.get("Answer", []) if ans.get("type") == 1]
                    if ips:
                        return _orig_getaddrinfo(ips[0], port, *args, **kwargs)
            except Exception:
                pass
        raise

socket.getaddrinfo = _fallback_getaddrinfo

# Heroku injects "postgres://" but SQLAlchemy 2 requires "postgresql://"
database_url = settings.DATABASE_URL
if database_url and database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)

engine = create_engine(database_url)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
