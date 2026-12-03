"""Central configuration and constants for the Student Specialization
Recommendation and Allocation System.

Paths are resolved lazily from environment variables so that tests can
point the application at temporary files.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

APP_NAME = "Student Specialization Recommendation and Allocation System"
APP_SHORT = "SpecAlloc"

# Times are stored in UTC and shown in this time zone (override with SSRS_TIMEZONE).
DISPLAY_TZ = os.environ.get("SSRS_TIMEZONE", "Asia/Karachi")

INSTITUTION = "Hyderabad Institute of Technology and Management Sciences"
FACULTY = "Faculty of Computing and Emerging Technologies"
DEPARTMENT = "Department of Computer Science and Related Studies"
SECTION = "24 CS A"
TEAM = [
    ("Arhama Batool", "24BSCS144"),
    ("Nabeeha Noor", "24BSCS131"),
    ("Abdul Rehman", "24BSCS134"),
    ("Huzaifa", "24BSCS012"),
]

# ----------------------------------------------------------------- paths
def db_path() -> Path:
    return Path(os.environ.get("SSRS_DB_PATH", BASE_DIR / "data" / "specalloc.db"))


def models_dir() -> Path:
    return Path(os.environ.get("SSRS_MODELS_DIR", BASE_DIR / "models"))


def key_file() -> Path:
    return Path(os.environ.get("SSRS_KEY_FILE", BASE_DIR / "secrets" / "fernet.key"))


# -------------------------------------------------------------- security
BCRYPT_COST = int(os.environ.get("SSRS_BCRYPT_COST", "12"))
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_MINUTES = 15
SESSION_TIMEOUT_MINUTES = 20
PASSWORD_MIN_LEN = 8
PASSWORD_MAX_LEN = 64  # bcrypt only uses the first 72 bytes

ROLES = ("student", "faculty", "admin")

# ------------------------------------------------------------ academic
SUBJECTS = {
    "programming": "Programming",
    "mathematics": "Mathematics",
    "database": "Database",
    "networking": "Networking",
}
SUBJECT_KEYS = tuple(SUBJECTS.keys())

SPECIALIZATIONS = [
    "Artificial Intelligence",
    "Software Engineering",
    "Cyber Security",
    "Data Science",
]

# Skills are grouped in four skill areas that mirror the four subjects.
SKILL_AREAS = {
    "programming": ["Python Programming", "Web Development"],
    "mathematics": ["Problem Solving", "Statistics & Data Analysis"],
    "database": ["SQL & Database Design", "Data Visualization"],
    "networking": ["Computer Networks", "Cyber Security Basics"],
}
SKILLS = [s for area in SKILL_AREAS.values() for s in area]
INTERESTS = [
    "AI & Machine Learning",
    "Software Development",
    "Cyber Security",
    "Data Analysis",
]

CGPA_MAX = 4.0
MAX_PREFERENCES = 3
