import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:
    import bcrypt  # noqa: F401
    REAL_BCRYPT = True
except ImportError:  # pragma: no cover - only when bcrypt is not installed
    from tests import stub_bcrypt
    sys.modules["bcrypt"] = stub_bcrypt
    REAL_BCRYPT = False

from specsys import config, db  # noqa: E402
from specsys.ml import inference, train  # noqa: E402
from specsys.security import auth, crypto  # noqa: E402


@pytest.fixture(scope="session")
def models_dir(tmp_path_factory):
    d = tmp_path_factory.mktemp("models")
    import os
    os.environ["SSRS_MODELS_DIR"] = str(d)
    train.train_all(n=600, seed=42, out_dir=d)
    inference.clear_cache()
    return d


@pytest.fixture()
def env(tmp_path, monkeypatch, models_dir):
    """Fresh database + key for every test."""
    monkeypatch.setenv("SSRS_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("SSRS_KEY_FILE", str(tmp_path / "key"))
    monkeypatch.setenv("SSRS_MODELS_DIR", str(models_dir))
    monkeypatch.delenv("SSRS_ENCRYPTION_KEY", raising=False)
    monkeypatch.setattr(config, "BCRYPT_COST", 4)
    crypto.reset_cache()
    crypto.generate_key_file()
    inference.clear_cache()
    db.init_db()
    return tmp_path


PW = "Passw0rdX"


def make_user(user_id, role, name=None, password=PW):
    with db.session() as conn:
        auth.create_user(user_id, name or user_id, password, role, conn=conn)
        if role == "student":
            conn.execute("INSERT INTO student_profiles(student_id, profile_updated_at) VALUES (?, ?)",
                         (user_id, db.now_iso()))
    return {"user_id": user_id, "full_name": name or user_id, "role": role}


@pytest.fixture()
def actors(env):
    return {
        "admin": make_user("ADMIN1", "admin"),
        "faculty": make_user("FAC1", "faculty"),
        "s1": make_user("STU0001", "student"),
        "s2": make_user("STU0002", "student"),
    }


def seed_specs(admin, seats=(2, 2)):
    from specsys.services import specializations as sp
    sp.create_specialization(admin, "Artificial Intelligence", "AI", seats[0], 2.5, "mathematics", 50)
    sp.create_specialization(admin, "Software Engineering", "SE", seats[1], 2.0, "programming", 40)
    return {s["name"]: s["spec_id"] for s in sp.list_specializations()}
