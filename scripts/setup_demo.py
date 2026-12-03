"""One-time setup: creates the encryption key, database, demo accounts, demo
students and the trained models.

    python scripts/setup_demo.py            # create everything (keeps existing data)
    python scripts/setup_demo.py --reset    # delete database and key first

Demo accounts are for demonstration only. Change or remove them for any real use.
"""
import argparse
import json
import sys
from datetime import timedelta
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from specsys import config, db  # noqa: E402
from specsys.ml import data_gen, inference, schema, train  # noqa: E402
from specsys.security import audit, auth, crypto  # noqa: E402

ADMIN = ("ADMIN001", "System Administrator", "Admin@12345")
FACULTY = [("FAC001", "Dr. Ayesha Siddiqui", "Faculty@123"),
           ("FAC002", "Prof. Imran Qureshi", "Faculty@123")]
STUDENT_PASSWORD = "Student@123"
N_STUDENTS = 120
N_NO_MARKS = 6          # registered but marks not entered yet
N_NO_PREFS = 14         # marks entered, preferences not yet submitted

FIRST = ["Ali", "Ahmed", "Hassan", "Usman", "Bilal", "Hamza", "Zain", "Fahad", "Saad", "Omar",
         "Ayesha", "Fatima", "Zainab", "Maryam", "Hira", "Sana", "Noor", "Areeba", "Iqra", "Laiba",
         "Danish", "Shayan", "Talha", "Rameez", "Kinza", "Mahnoor", "Rabia", "Anum", "Haris", "Daniyal"]
LAST = ["Khan", "Ahmed", "Shaikh", "Memon", "Siddiqui", "Malik", "Qureshi", "Baloch", "Chandio",
        "Soomro", "Abbasi", "Raza", "Hussain", "Ansari", "Lashari", "Mirza", "Jatoi", "Rind"]

SPEC_DEFAULTS = {
    "Artificial Intelligence": ("Machine learning, intelligent systems and data-driven decision making.", 28, 2.4, "mathematics", 50),
    "Software Engineering":    ("Design, construction, testing and maintenance of software systems.", 30, 2.0, "programming", 45),
    "Cyber Security":          ("Protecting systems, networks and data from attacks and misuse.", 24, 2.2, "networking", 50),
    "Data Science":            ("Data analysis, databases, statistics and visualization.", 26, 2.3, "database", 50),
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    args = ap.parse_args()

    if args.reset:
        for p in (config.db_path(), config.key_file()):
            if p.exists():
                p.unlink()
    crypto.generate_key_file()
    crypto.reset_cache()
    db.init_db()

    if not inference.models_ready():
        print("Training models ...")
        train.train_all(n=1000, seed=42, save_dataset=str(config.BASE_DIR / "data" / "synthetic_students.csv"))

    with db.session() as conn:
        if conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]:
            print("Database already has users - nothing seeded. Use --reset for a fresh start.")
            return
        for name, (desc, seats, cg, key, km) in SPEC_DEFAULTS.items():
            conn.execute("INSERT INTO specializations(name, description, seats, min_cgpa, "
                         "key_subject, min_key_marks) VALUES (?, ?, ?, ?, ?, ?)",
                         (name, desc, seats, cg, key, km))

        print("Creating staff accounts ...")
        auth.create_user(*ADMIN[:1], ADMIN[1], ADMIN[2], "admin", conn=conn)
        for uid, nm, pw in FACULTY:
            auth.create_user(uid, nm, pw, "faculty", conn=conn)

        print(f"Creating {N_STUDENTS} demo students (bcrypt cost {config.BCRYPT_COST}) ...")
        rng = np.random.default_rng(2024)
        df = data_gen.generate_dataset(n=N_STUDENTS, seed=2024)
        spec_ids = {r["name"]: r["spec_id"] for r in conn.execute("SELECT spec_id, name FROM specializations")}
        base_time = db.utcnow() - timedelta(hours=6)
        for i, row in df.iterrows():
            sid = f"STU{i + 1:04d}"
            name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
            auth.create_user(sid, name, STUDENT_PASSWORD, "student", conn=conn)
            has_marks = i >= N_NO_MARKS
            skills = [s for s in row["skills"].split("|") if s]
            interests = [s for s in row["interests"].split("|") if s]
            conn.execute(
                "INSERT INTO student_profiles(student_id, email_enc, phone_enc, cgpa_enc, "
                "programming_enc, mathematics_enc, database_enc, networking_enc, skills, interests, "
                "marks_updated_at, marks_updated_by, profile_updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (sid, crypto.encrypt_text(f"{sid.lower()}@student.demo.edu"),
                 crypto.encrypt_text(f"03{rng.integers(0, 5)}{rng.integers(1000000, 9999999)}"),
                 crypto.encrypt_number(row["cgpa"]) if has_marks else None,
                 crypto.encrypt_number(row["programming_marks"]) if has_marks else None,
                 crypto.encrypt_number(row["mathematics_marks"]) if has_marks else None,
                 crypto.encrypt_number(row["database_marks"]) if has_marks else None,
                 crypto.encrypt_number(row["networking_marks"]) if has_marks else None,
                 json.dumps(sorted(skills)), json.dumps(sorted(interests)),
                 db.now_iso() if has_marks else None, "FAC001" if has_marks else None, db.now_iso()))
            if has_marks and i >= N_NO_MARKS + N_NO_PREFS:
                first = df.loc[i, "preferred_specialization"]
                others = [s for s in schema.SPECS if s != first]
                rng.shuffle(others)
                chosen = [first] + others[:2]
                ts = (base_time + timedelta(minutes=int(i) * 2)).isoformat(timespec="seconds")
                for rank, nm in enumerate(chosen, start=1):
                    conn.execute("INSERT INTO preferences(student_id, rank, spec_id, submitted_at) "
                                 "VALUES (?, ?, ?, ?)", (sid, rank, spec_ids[nm], ts))
    audit.log_event("SYSTEM_SEED", user_id="setup", role="system",
                    details=f"demo data created: 1 admin, {len(FACULTY)} faculty, {N_STUDENTS} students")
    print("\nDone.\n")
    print("Demo logins (demonstration only):")
    print(f"  Admin    : {ADMIN[0]} / {ADMIN[2]}")
    print(f"  Faculty  : {FACULTY[0][0]} / {FACULTY[0][2]}")
    print(f"  Student  : STU0030 / {STUDENT_PASSWORD}   (STU0001 has no marks yet; STU0010 has marks but no preferences)")
    print("\nStart the app with:  streamlit run app.py")


if __name__ == "__main__":
    main()
