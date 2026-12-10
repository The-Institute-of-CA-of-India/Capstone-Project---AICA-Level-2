# 🇮🇳 Bharat TaxPlanner: Full-Stack Multi-Assessee Family Tax Comparison Engine (AY 2027-28)
### ⭐ **Developed by CA Vineeta Mantri** (Fellow Chartered Accountant)

A full-stack Indian Income Tax comparison and client workspace web application built with **Python (Starlette + Uvicorn + Pydantic + SQLite)** on the backend and a responsive multi-assessee studio UI on the frontend.

---

## 🏗️ Full-Stack Architecture

- **Backend (`backend/`)**:
  - `backend/main.py`: Starlette ASGI server serving REST APIs (`/api/*`) and frontend static assets (`/` & `/static/*`).
  - `backend/tax_engine.py`: Authoritative server-side Indian Income Tax Computation Engine (Income Tax Act, 1961) across `FY 2026-27 (AY 2027-28)` down to `FY 2023-24 (AY 2024-25)`.
  - `backend/database.py`: SQLite schema (`users`, `sessions`, `family_plans`, `assessees`, `plan_snapshots`) stored in `data/taxplanner.db`.
  - `backend/auth.py` & `backend/routes_auth.py`: PBKDF2-HMAC-SHA256 password hashing and HTTP-only session authentication (`/api/auth/register`, `/api/auth/login`, `/api/auth/logout`, `/api/auth/me`).
  - `backend/routes_plans.py`: Multi-plan CRUD, server-side family regime optimization, scenario snapshots (save & restore), CSV comparison matrix export, and JSON backup export/import.
  - `backend/routes_tax.py`: Stateless computation & CSV export endpoints (`/api/tax/years`, `/api/tax/calculate`, `/api/tax/export/csv`).
- **Frontend (`frontend/`)**:
  - `frontend/index.html`, `frontend/styles.css`, `frontend/api.js`, `frontend/taxCalculator.js`, `frontend/app.js`.
  - Works immediately in **Guest Sandbox** mode or with **Signed-In Cloud/DB Persistence** (including a 1-click **Demo CA Account**: `demo@bharattaxplanner.in` / `Demo@1234`).

---

## 🚀 How to Run

1. **Start the full-stack server**:
   ```powershell
   python run.py
   ```
   Or double-click [Launch_Tax_Tool.bat](file:///c:/Users/Veeni/OneDrive/Desktop/Antigravity/Tax%20Comparison%20Tool/Launch_Tax_Tool.bat).
2. Open **http://127.0.0.1:8000** in your browser.
3. Run the automated test suite:
   ```powershell
   python -m unittest discover -s tests -v
   ```
