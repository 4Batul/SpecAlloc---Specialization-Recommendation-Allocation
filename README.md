# Student Specialization Recommendation and Allocation System

A university web application that helps students choose a specialization with explainable AI
guidance and allocates final specializations by merit, preferences, eligibility and seats,
with security built in. One project for the **Artificial Intelligence** and **Information Security** courses.

**Institution:** Hyderabad Institute of Technology and Management Sciences, Faculty of Computing and Emerging Technologies, Department of Computer Science and Related Studies  
**Section:** 24 CS A

| Team member | 
|---|
| Arhama Batool |
| Nabeeha Noor | 
| Abdul Rehman | 
| Huzaifa | 

**Stack:** Python · Streamlit · scikit-learn · Pandas/NumPy · Plotly · SQLite · bcrypt · `cryptography` (Fernet)

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python scripts/setup_demo.py                           # key + database + demo data + trained models
streamlit run app.py
```

`setup_demo.py --reset` deletes the database and key and starts fresh. Run `pytest` to run the tests.

### Demo accounts (demonstration only, change them for any real use)

| Role | User ID | Password | Notes |
|---|---|---|---|
| Administrator | `ADMIN001` | `Admin@12345` | |
| Faculty | `FAC001` / `FAC002` | `Faculty@123` | |
| Student | `STU0030` | `Student@123` | full data, preferences submitted |
| Student | `STU0010` | `Student@123` | marks entered, no preferences yet |
| Student | `STU0001` | `Student@123` | registered, marks not entered yet |

Students `STU0001`-`STU0120` all use `Student@123`. Suggested demo flow: log in as the student and read the
recommendation, then as faculty enter marks for `STU0001`, then as admin run the allocation, finalize it, and open the Audit Log.

Model experiments and data exploration can be done in Jupyter Notebook or Google Colab; the application itself runs from the scripts below.

## The eight features and where they live

| # | Feature | Code | In the UI |
|---|---|---|---|
| 1 | AI-based recommendation | `specsys/ml/inference.py` (`recommend`), `services/recommendations.py` | Student: AI Recommendation |
| 2 | Decision Tree | `specsys/ml/train.py` (`train_decision_tree`), `ml/data_gen.py` | Analytics: Model evaluation |
| 3 | K-Means clustering | `specsys/ml/train.py` (`train_kmeans`), `inference.assign_cluster` | Peer group tab, Analytics: Clusters |
| 4 | Explainable AI | `specsys/ml/inference.py` (`explain`, `decision_path`) | "Why this recommendation" tab |
| 5 | Secure authentication (bcrypt) | `specsys/security/auth.py`, `security/session.py` | Login, registration, Account |
| 6 | RBAC | `specsys/security/rbac.py` (enforced in every service) | Account, Users & Roles |
| 7 | Data encryption (Fernet) | `specsys/security/crypto.py`, `services/students.py` | (transparent; see tests) |
| 8 | Audit logging | `specsys/security/audit.py` | Admin: Audit Log |

Recommendation and allocation are separate: `specsys/allocation/engine.py` is a pure, rule-based module
(eligibility, merit, ranked preferences, seats) that never calls the model.

## Roles

| | Student | Faculty | Administrator |
|---|---|---|---|
| Own profile, skills, interests, preferences | yes | | |
| Enter marks and CGPA | | yes | |
| View student academics, recommendations | own | all (read-only) | all (read-only) |
| Specializations, seats, eligibility, preference window | | | yes |
| Run / finalize / change allocation | | | yes |
| Analytics and reports | | yes | yes |
| Users and audit log | | | yes |

## Security design

* **bcrypt** (cost 12, random salt per hash), only the hash is stored; password policy 8-64 characters with upper, lower, digit.
* One generic login error; **5 failed attempts lock the account for 15 minutes**; **20-minute inactivity timeout**.
* **RBAC** is checked inside every service function (default deny, plus an object-level "own record" check), not only in the UI.
* **Fernet** (AES-128-CBC + HMAC-SHA256) encrypts CGPA, marks, contact details, merit values and stored recommendations.
  The key is kept in `secrets/fernet.key` (git-ignored) or `SSRS_ENCRYPTION_KEY`; the app refuses to start without it.
* **Audit log** records logins, failures, lockouts, profile and marks updates (field names only), administrative actions,
  allocation runs and changes (old and new value), refused access attempts, and views of the log. The module has add and read functions only.
* All SQL uses bound parameters. Inputs are validated (ranges, lengths, allowed lists).

**Known limitations (state them in your report):** the demo runs over plain HTTP on localhost (a real deployment needs HTTPS
behind a TLS proxy); there is no key rotation; SQLite has no per-user database permissions, so audit-log integrity depends on the
application and file permissions; this is self-tested, not a professional penetration test.

## AI notes

* **Data is synthetic** (`ml/data_gen.py`, 1,000 records, documented generation rule, ~7% label noise). It does not represent real students,
  and the label rule is ours, so the tree partly relearns it. Results show the method works, not real-world accuracy.
* Decision Tree: stratified 80/20 split, 5-fold cross-validated tuning on the training set only, metrics on the held-out test set
  (accuracy, per-class precision/recall/F1, macro F1, confusion matrix, top-3 accuracy, majority-class baseline). Typical run:
  about 70% test accuracy and about 94% top-3 accuracy; see the Analytics page for the exact figures of your run.
* K-Means on CGPA + 4 marks + 4 skill-area counts (standardised); k chosen from 3-5 by silhouette; the silhouette is low because profiles overlap.
* XAI: the exact decision path for the student, strengths versus the batch average, reasons for alternatives, and global feature importance.

## Layout

```
app.py                     Streamlit entry point (routing, session timeout)
specsys/config.py, db.py   constants, SQLite schema
specsys/security/          auth, rbac, crypto, audit, session
specsys/ml/                data_gen, train, inference (recommend, cluster, explain)
specsys/allocation/        engine.py (pure allocation rules)
specsys/services/          students, specializations, recommendations, allocation_service, analytics, users
specsys/ui/                theme, components, pages for student / faculty / admin / analytics
scripts/                   setup_demo.py, train_model.py
tests/                     security, RBAC, encryption, audit, ML, allocation, workflow, UI smoke tests
```
