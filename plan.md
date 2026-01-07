# Analyst-Grade Valuation OS (MVP) — Plan

## User Choices (Locked)
- Industries: **Industrials**, **Energy & Power**
- Modes: **DCF (FCFF)**, **Trading Comparables**, **Equity Multiples**
- Data ingestion: **Manual-first + AI suggestions**
- LLM: **OpenAI via Emergent universal key**
- Outputs: **Excel (.xlsx) only**
- Auth: **None**

---

## 1) Architecture (MVP)
### Frontend
- React + Tailwind + shadcn/ui
- Layout: **Left navigation** (workflow steps) + **Main workspace** + **Persistent right-side Assumptions Control Panel** (always visible)
- Project-based workflow (no login): user creates a project, selects industry, uploads docs, enters historicals, edits/locks assumptions, runs mode, exports Excel.

### Backend
- FastAPI (routes under `/api`)
- MongoDB (Motor) for persistence
- Optional LLM suggestion endpoint (OpenAI via `emergentintegrations`), **never auto-lock** and **never overwrite locked assumptions**.
- Excel generation with **openpyxl** (formulas + formatting).

### Storage
- Uploaded docs stored in Mongo as bytes (Binary) with metadata (name, mime, type).
- Generated Excel stored transiently (generated on demand) or cached (optional). MVP will generate **on demand** for correctness + auditability.

---

## 2) Core Data Model (MongoDB)
### `projects`
```json
{
  "_id": "uuid",
  "name": "string",
  "industry": "industrials|energy",
  "created_at": "iso",
  "updated_at": "iso"
}
```

### `documents`
```json
{
  "_id": "uuid",
  "project_id": "uuid",
  "filename": "string",
  "mime": "string",
  "doc_class": "annual_report|investor_presentation|earnings_transcript|peer_list|other",
  "bytes": "<binary>",
  "uploaded_at": "iso"
}
```

### `historicals`
Manual historicals (base layer shared across modes)
```json
{
  "_id": "uuid",
  "project_id": "uuid",
  "currency": "string",
  "years": [2021, 2022, 2023, 2024, 2025],
  "income_statement": {
    "revenue": [..],
    "cogs": [..],
    "opex": [..],
    "ebit": [..],
    "da": [..],
    "interest": [..],
    "tax": [..]
  },
  "balance_sheet": {
    "nwc": [..],
    "net_ppe": [..],
    "debt": [..],
    "cash": [..],
    "shares": [..]
  },
  "created_at": "iso",
  "updated_at": "iso"
}
```

### `assumptions`
Per project + mode + scenario.
```json
{
  "_id": "uuid",
  "project_id": "uuid",
  "mode": "dcf|comps|multiples",
  "scenario": "base|bull|bear",
  "groups": {
    "revenue_drivers": [{"key":"...","label":"...","value":0.0,"unit":"%|x|#","suggested_min":0,"suggested_max":0,"confidence":0.0,"source":"string","locked":false}],
    "margins_costs": [...],
    "reinvestment": [...],
    "working_capital": [...],
    "cost_of_capital": [...],
    "terminal_assumptions": [...],
    "scenario_controls": [...]
  },
  "updated_at": "iso"
}
```

### `runs`
Run artifacts / results for each mode (no hard conclusions).
```json
{
  "_id": "uuid",
  "project_id": "uuid",
  "mode": "dcf|comps|multiples",
  "scenario": "base|bull|bear",
  "status": "success|failed",
  "validation": {"missing_locked": ["assumption_key"], "notes": ["string"]},
  "results": {"headline": {"equity_value_per_share": 0, "ev": 0, "implied_range_low": 0, "implied_range_high": 0}, "tables": {}},
  "created_at": "iso"
}
```

### `valuation_summary`
```json
{
  "_id": "uuid",
  "project_id": "uuid",
  "narrative": "string",
  "updated_at": "iso"
}
```

---

## 3) APIs (MVP)
### Projects
- `POST /api/projects` create `{name, industry}`
- `GET /api/projects` list
- `GET /api/projects/{project_id}`
- `PUT /api/projects/{project_id}` update `{name?, industry?}` (industry change triggers re-template on backend)

### Documents
- `POST /api/projects/{project_id}/documents` (multipart) `file`, `doc_class`
- `GET /api/projects/{project_id}/documents`
- `DELETE /api/documents/{doc_id}`

### Historicals
- `GET /api/projects/{project_id}/historicals`
- `PUT /api/projects/{project_id}/historicals` set/replace

### Assumptions
- `GET /api/projects/{project_id}/modes/{mode}/assumptions?scenario=base`
- `PUT /api/projects/{project_id}/modes/{mode}/assumptions?scenario=base` update values/locks
- `POST /api/projects/{project_id}/modes/{mode}/assumptions/suggest?scenario=base` returns AI suggestions only (no persistence unless user applies)

### Run + Export
- `POST /api/projects/{project_id}/modes/dcf/run?scenario=base`
- `POST /api/projects/{project_id}/modes/comps/run?scenario=base`
- `POST /api/projects/{project_id}/modes/multiples/run?scenario=base`
- `GET /api/projects/{project_id}/modes/{mode}/export.xlsx?scenario=base`

### Valuation Summary (composition)
- `GET /api/projects/{project_id}/valuation-summary` (returns latest DCF + comps headline outputs + narrative)
- `PUT /api/projects/{project_id}/valuation-summary` set narrative

---

## 4) Mode Logic (MVP)
### DCF (FCFF)
- Validate required assumptions are **locked** (WACC inputs, terminal growth / exit multiple, revenue driver template, margin/capex/WC drivers).
- Forecast 5 years using driver-based approach:
  - Revenue: industry template (Industrials: capacity x utilization x price; Energy: MW x PLF x tariff)
  - Operating costs via margin assumptions (EBIT margin or gross margin + opex)
  - Reinvestment: Capex % revenue; D&A % revenue; WC % revenue and ΔNWC
  - FCFF = EBIT*(1-tax) + D&A - Capex - ΔNWC
  - WACC bottom-up (rf, ERP, beta, cost of debt, tax, D/E)
  - Terminal via Gordon growth or exit multiple (user-controlled)
  - Sensitivities (WACC vs g)

### Trading Comparables
- Manual peer list (optional upload later) + manual entry table (ticker, EV, EBITDA, NI, shares) for MVP.
- Compute EV/EBITDA and P/E, allow trailing/forward toggle (assumption).
- Output implied valuation range.

### Equity Multiples
- Read-only quick view derived from comps + current inputs (user-entered current price, shares, net debt, EBITDA/NI).

---

## 5) Frontend Flows
1. **Project Setup**: create project + choose industry.
2. **Upload Hub**: upload docs once (classified by user) + show sufficiency badges per mode.
3. **Historicals**: 5-year table entry (shared).
4. **Modes**:
   - Left mode navigation: DCF / Comps / Multiples / Summary.
   - Center: mode workspace (run status, key outputs, tables).
   - Right: assumptions panel (accordion groups) with lock status.
5. **Run gating**: “Run Model” disabled until all required assumptions locked; missing list shown.
6. **Export**: primary action button `Export Excel` for each mode.
7. **Summary**: show DCF range + Comps range side-by-side + editable narrative.

---

## 6) Excel Output Approach
- Use openpyxl to generate recruiter-safe models:
  - Clear tab names (per spec)
  - Institutional formatting (light gridlines, consistent number formats)
  - No hardcoding in output tabs: formulas reference assumptions/historicals
  - Assumptions tab is the single source of truth

MVP deliverables:
- DCF workbook with required tabs
- Comps workbook with comps table + implied valuation
- Multiples workbook with quick summary

---

## 7) Testing Approach
- Backend: validate gating (cannot run if assumptions not locked), CRUD flows, Excel export returns file.
- Frontend: create project → set industry → enter historicals → edit/lock assumptions → run each mode → export.
- Visual: ensure neutral theme (#F7F8FA) and single accent (#1E3A8A), right assumptions panel persistent.
- Data-testid coverage: all inputs, buttons, headers, outputs, alerts.
