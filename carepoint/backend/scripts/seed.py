"""python -m scripts.seed   (run from backend/) creates the tables and loads the synthetic demo data."""
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.config import load_settings
from app.db import Base, make_engine
from app.models import User
from app.seed import DEMO_PASSWORD, seed_demo

settings = load_settings()
if settings.env == "prod":
    raise SystemExit("Refusing to load demo data with CAREPOINT_ENV=prod")
engine = make_engine(settings.database_url)
Base.metadata.create_all(engine)
with sessionmaker(engine)() as db:
    if db.scalar(select(User.id).limit(1)):
        raise SystemExit("Database already has users; nothing seeded.")
    seed_demo(db, datetime.now(timezone.utc).replace(tzinfo=None))
print(f"Seeded. Log in as admin@carepoint.test, dr rao: rao@carepoint.test, patient: anita@carepoint.test  password: {DEMO_PASSWORD}")
