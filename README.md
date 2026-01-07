# VOS-10 — Valuation Orchestration System

Analyst-grade, **human-in-the-loop** equity valuation workspace.

- Industries (MVP): **Industrials**, **Energy & Power**
- Models (MVP): **DCF (FCFF)**, **Trading Comparables**, **Equity Multiples**
- **Excel-first** exports (no PDF)
- **No authentication** (MVP)

## System Principle (non-negotiable)
The interface behaves like a **junior analyst that proposes, but never decides**:
- AI may suggest ranges/values.
- Humans must approve + lock required assumptions.
- Models are gated until required assumptions are locked.
- Exports freeze assumptions for that version.

---

## Tech Stack
- Frontend: React + Tailwind + shadcn/ui
- Backend: FastAPI
- Database: MongoDB (Motor)
- Excel generation: openpyxl
- LLM (suggested ranges): OpenAI via `emergentintegrations`

---

## Environment Variables (NO SECRETS IN REPO)
Create local `.env` files (not committed). Required keys:

### Backend (`/app/backend/.env`)
- `MONGO_URL` (Mongo connection string)
- `EMERGENT_LLM_KEY` (Emergent universal key used for OpenAI via emergentintegrations)

### Frontend (`/app/frontend/.env`)
- `REACT_APP_BACKEND_URL` (base URL for backend)

> Note: In Emergent, these are typically pre-provisioned.

---

## Run Locally (Emergent environment)
This repository is designed for Emergent’s supervisor-based setup.

- Restart services after dependency or env changes:
  - `sudo supervisorctl restart backend`
  - `sudo supervisorctl restart frontend`

---

## Architecture Notes (MVP)
- **Projects**: industry selection conditions assumption templates.
- **Assumptions**: persisted per project + mode + scenario. Each assumption has internal metadata:
  - `required`, `materiality`, `mode`, `scenario_scope`
- **Gating**:
  - Backend enforces gating for runs.
  - UI mirrors gating pre-emptively (Run disabled, banner + tooltip).
- **Freeze semantics**:
  - Export triggers a freeze (`v1.0`) that makes assumptions immutable for that version.

---

## Repository Portability
To continue on another Emergent account:
1. Clone the repo
2. Add the required `.env` files (see above)
3. Install dependencies (backend pip, frontend yarn)
4. Restart services via supervisor

---

## Non-goals (explicit)
- No auto valuation conclusions
- No auto-locking assumptions
- No PDF export
- No additional industries
- No LBO/FIG/SOTP
- No authentication/collaboration
