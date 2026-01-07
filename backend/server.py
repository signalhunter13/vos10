from __future__ import annotations

import io
import json
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

from dotenv import load_dotenv
from fastapi import APIRouter, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.cors import CORSMiddleware

from emergentintegrations.llm.chat import LlmChat, UserMessage
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter


# =========================
# Env + DB
# =========================
ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / ".env")

mongo_url = os.environ["MONGO_URL"]
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ.get("DB_NAME", "test_database")]


# =========================
# App
# =========================
app = FastAPI()
api_router = APIRouter(prefix="/api")

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("valuation_os")


# =========================
# Helpers
# =========================
Industry = Literal["industrials", "energy"]
Mode = Literal["dcf", "comps", "multiples"]
Scenario = Literal["base", "bull", "bear"]
DocClass = Literal[
    "annual_report",
    "investor_presentation",
    "earnings_transcript",
    "peer_list",
    "other",
]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id() -> str:
    return str(uuid.uuid4())


def require_project_id(project_id: str) -> None:
    if not project_id or len(project_id) < 10:
        raise HTTPException(status_code=400, detail="Invalid project_id")


def ensure_scenario(s: Optional[str]) -> Scenario:
    if s in (None, ""):
        return "base"
    if s not in ("base", "bull", "bear"):
        raise HTTPException(status_code=400, detail="Invalid scenario")
    return s  # type: ignore


def ensure_mode(m: str) -> Mode:
    if m not in ("dcf", "comps", "multiples"):
        raise HTTPException(status_code=400, detail="Invalid mode")
    return m  # type: ignore


def ensure_industry(industry: str) -> Industry:
    if industry not in ("industrials", "energy"):
        raise HTTPException(status_code=400, detail="Invalid industry")
    return industry  # type: ignore


def coerce_bool(v: Any) -> bool:
    return bool(v) is True


def is_empty_value(v: Any) -> bool:
    if v is None:
        return True
    if isinstance(v, str) and v.strip() == "":
        return True
    return False


def required_progress(assumptions: AssumptionsDoc, scenario: Scenario) -> Dict[str, Any]:
    """Compute required assumptions counts and completeness.

    - required assumptions are defined per card (card.required == True)
    - scenario_scope == 'Base' requirements apply to Bull/Bear gating as 'base-complete' rule in UI.
    """
    total = 0
    locked = 0
    filled = 0

    missing_required_keys: List[str] = []
    missing_value_keys: List[str] = []

    for cards in assumptions.groups.values():
        for c in cards:
            if getattr(c, "required", False) is not True:
                continue
            total += 1
            if not is_empty_value(getattr(c, "value", None)):
                filled += 1
            else:
                missing_value_keys.append(c.key)
            if getattr(c, "locked", False) is True:
                locked += 1
            else:
                missing_required_keys.append(c.key)

    return {
        "required_total": total,
        "required_locked": locked,
        "required_filled": filled,
        "missing_required_locked": missing_required_keys,
        "missing_required_values": missing_value_keys,
        "required_complete": (total > 0 and locked == total),
        "required_fill_complete": (total > 0 and filled == total),
    }



# =========================
# Schemas
# =========================
class ProjectCreate(BaseModel):
    name: str
    industry: Industry


class Project(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=new_id)
    name: str
    industry: Industry
    created_at: str = Field(default_factory=now_iso)
    updated_at: str = Field(default_factory=now_iso)


class ProjectUpdate(BaseModel):
    name: Optional[str] = None
    industry: Optional[Industry] = None


class DocumentMeta(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str
    project_id: str
    filename: str
    mime: str
    doc_class: DocClass
    uploaded_at: str


class Historicals(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=new_id)
    project_id: str
    currency: str = "USD"
    years: List[int] = Field(default_factory=list)
    income_statement: Dict[str, List[Optional[float]]] = Field(default_factory=dict)
    balance_sheet: Dict[str, List[Optional[float]]] = Field(default_factory=dict)
    created_at: str = Field(default_factory=now_iso)
    updated_at: str = Field(default_factory=now_iso)


class AssumptionCard(BaseModel):
    model_config = ConfigDict(extra="ignore")

    key: str
    label: str
    value: Any
    unit: str = ""

    # Suggestions (never auto-lock)
    suggested_min: Optional[float] = None
    suggested_max: Optional[float] = None
    confidence: Optional[float] = None
    source: str = ""

    # Human control
    locked: bool = False

    # Internal metadata (drives gating + counts)
    required: bool = False
    materiality: Literal["high", "medium", "low"] = "medium"
    mode: Literal["DCF", "Comps", "Multiples"] = "DCF"
    scenario_scope: Literal["Base", "Bull", "Bear"] = "Base"

    # Override marker (if analyst edits an AI-suggested value)
    override_by: Optional[str] = None


class AssumptionsDoc(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=new_id)
    project_id: str
    mode: Mode
    scenario: Scenario
    groups: Dict[str, List[AssumptionCard]]

    # Export freeze semantics
    frozen: bool = False
    model_version: Optional[str] = None
    exported_at: Optional[str] = None

    updated_at: str = Field(default_factory=now_iso)


class AssumptionsUpdate(BaseModel):
    groups: Dict[str, List[AssumptionCard]]


class RunResult(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=new_id)
    project_id: str
    mode: Mode
    scenario: Scenario
    status: Literal["success", "failed"]
    validation: Dict[str, Any] = Field(default_factory=dict)
    results: Dict[str, Any] = Field(default_factory=dict)
    created_at: str = Field(default_factory=now_iso)


class ValuationSummary(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=new_id)
    project_id: str
    narrative: str = ""
    updated_at: str = Field(default_factory=now_iso)


class PeerRow(BaseModel):
    key: str = Field(default_factory=new_id)
    name: str
    ev: Optional[float] = None
    ebitda: Optional[float] = None
    net_income: Optional[float] = None
    shares: Optional[float] = None


class PeersDoc(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str = Field(default_factory=new_id)
    project_id: str
    peers: List[PeerRow] = Field(default_factory=list)
    updated_at: str = Field(default_factory=now_iso)


# =========================
# Templates (Assumptions)
# =========================

def base_dcf_template(industry: Industry) -> Dict[str, List[AssumptionCard]]:
    # Group names must match spec exactly
    rev_cards: List[AssumptionCard] = []

    # Revenue drivers (industry conditioned)
    if industry == "industrials":
        rev_cards = [
            AssumptionCard(
                key="capacity_base",
                label="Capacity (Base Year)",
                value=100.0,
                unit="units",
                suggested_min=50,
                suggested_max=500,
                confidence=0.35,
                source="Analyst input",
                locked=False,
                required=True,
                materiality="high",
                mode="DCF",
                scenario_scope="Base",
            ),
            AssumptionCard(
                key="utilization",
                label="Utilisation",
                value=0.75,
                unit="%",
                suggested_min=0.5,
                suggested_max=0.95,
                confidence=0.4,
                source="Analyst input",
                locked=False,
                required=True,
                materiality="high",
                mode="DCF",
                scenario_scope="Base",
            ),
            AssumptionCard(
                key="price_base",
                label="Realised Price (Base Year)",
                value=1.0,
                unit="$ / unit",
                suggested_min=0.5,
                suggested_max=5.0,
                confidence=0.3,
                source="Analyst input",
                locked=False,
                required=True,
                materiality="high",
                mode="DCF",
                scenario_scope="Base",
            ),
            AssumptionCard(
                key="capacity_growth",
                label="Capacity Growth (YoY)",
                value=0.03,
                unit="%",
                suggested_min=-0.02,
                suggested_max=0.10,
                confidence=0.35,
                source="AI estimate (industry prior)",
                locked=False,
                required=True,
                materiality="medium",
                mode="DCF",
                scenario_scope="Base",
            ),
            AssumptionCard(
                key="price_growth",
                label="Price Growth (YoY)",
                value=0.02,
                unit="%",
                suggested_min=-0.03,
                suggested_max=0.08,
                confidence=0.35,
                source="AI estimate (industry prior)",
                locked=False,
                required=True,
                materiality="medium",
                mode="DCF",
                scenario_scope="Base",
            ),
        ]
    else:
        rev_cards = [
            AssumptionCard(
                key="mw",
                label="Installed MW",
                value=500.0,
                unit="MW",
                suggested_min=50,
                suggested_max=5000,
                confidence=0.35,
                source="Analyst input",
                locked=False,
                required=True,
                materiality="high",
                mode="DCF",
                scenario_scope="Base",
            ),
            AssumptionCard(
                key="plf",
                label="PLF",
                value=0.6,
                unit="%",
                suggested_min=0.3,
                suggested_max=0.9,
                confidence=0.4,
                source="Analyst input",
                locked=False,
                required=True,
                materiality="high",
                mode="DCF",
                scenario_scope="Base",
            ),
            AssumptionCard(
                key="tariff",
                label="Tariff",
                value=60.0,
                unit="$ / MWh",
                suggested_min=20,
                suggested_max=150,
                confidence=0.35,
                source="Analyst input",
                locked=False,
                required=True,
                materiality="high",
                mode="DCF",
                scenario_scope="Base",
            ),
            AssumptionCard(
                key="tariff_escalation",
                label="Tariff Escalation (YoY)",
                value=0.02,
                unit="%",
                suggested_min=0.0,
                suggested_max=0.06,
                confidence=0.35,
                source="AI estimate (industry prior)",
                locked=False,
                required=True,
                materiality="medium",
                mode="DCF",
                scenario_scope="Base",
            ),
        ]

    # Shared DCF core (Base)
    return {
        "revenue_drivers": rev_cards,
        "margins_costs": [
            AssumptionCard(
                key="ebit_margin",
                label="EBIT Margin",
                value=0.12,
                unit="%",
                suggested_min=0.03,
                suggested_max=0.30,
                confidence=0.4,
                source="AI estimate (industry prior)",
                locked=False,
                required=True,
                materiality="high",
                mode="DCF",
                scenario_scope="Base",
            ),
            AssumptionCard(
                key="tax_rate",
                label="Tax Rate",
                value=0.25,
                unit="%",
                suggested_min=0.18,
                suggested_max=0.32,
                confidence=0.5,
                source="AI estimate (industry prior)",
                locked=False,
                required=True,
                materiality="medium",
                mode="DCF",
                scenario_scope="Base",
            ),
        ],
        "reinvestment": [
            AssumptionCard(
                key="capex_pct_revenue",
                label="Capex (% of Revenue)",
                value=0.05,
                unit="%",
                suggested_min=0.01,
                suggested_max=0.15,
                confidence=0.35,
                source="AI estimate (industry prior)",
                locked=False,
                required=True,
                materiality="high",
                mode="DCF",
                scenario_scope="Base",
            ),
            AssumptionCard(
                key="da_pct_revenue",
                label="D&A (% of Revenue)",
                value=0.03,
                unit="%",
                suggested_min=0.01,
                suggested_max=0.10,
                confidence=0.35,
                source="AI estimate (industry prior)",
                locked=False,
                required=True,
                materiality="medium",
                mode="DCF",
                scenario_scope="Base",
            ),
        ],
        "working_capital": [
            AssumptionCard(
                key="nwc_pct_revenue",
                label="NWC (% of Revenue)",
                value=0.08,
                unit="%",
                suggested_min=0.0,
                suggested_max=0.25,
                confidence=0.3,
                source="AI estimate (industry prior)",
                locked=False,
                required=True,
                materiality="medium",
                mode="DCF",
                scenario_scope="Base",
            )
        ],
        "cost_of_capital": [
            AssumptionCard(
                key="rf",
                label="Risk-Free Rate",
                value=0.04,
                unit="%",
                suggested_min=0.02,
                suggested_max=0.06,
                confidence=0.5,
                source="Analyst input",
                locked=False,
                required=True,
                materiality="high",
                mode="DCF",
                scenario_scope="Base",
            ),
            AssumptionCard(
                key="erp",
                label="Equity Risk Premium",
                value=0.05,
                unit="%",
                suggested_min=0.03,
                suggested_max=0.07,
                confidence=0.5,
                source="Analyst input",
                locked=False,
                required=True,
                materiality="high",
                mode="DCF",
                scenario_scope="Base",
            ),
            AssumptionCard(
                key="beta",
                label="Levered Beta",
                value=1.0,
                unit="x",
                suggested_min=0.6,
                suggested_max=1.6,
                confidence=0.45,
                source="Analyst input",
                locked=False,
                required=True,
                materiality="high",
                mode="DCF",
                scenario_scope="Base",
            ),
            AssumptionCard(
                key="cost_of_debt",
                label="Pre-tax Cost of Debt",
                value=0.06,
                unit="%",
                suggested_min=0.03,
                suggested_max=0.10,
                confidence=0.45,
                source="Analyst input",
                locked=False,
                required=True,
                materiality="medium",
                mode="DCF",
                scenario_scope="Base",
            ),
            AssumptionCard(
                key="debt_weight",
                label="Debt Weight (D/(D+E))",
                value=0.30,
                unit="%",
                suggested_min=0.0,
                suggested_max=0.70,
                confidence=0.4,
                source="Analyst input",
                locked=False,
                required=True,
                materiality="medium",
                mode="DCF",
                scenario_scope="Base",
            ),
        ],
        "terminal_assumptions": [
            AssumptionCard(
                key="terminal_method",
                label="Terminal Method (Gordon|Exit)",
                value="Gordon",
                unit="",
                confidence=0.8,
                source="Analyst input",
                locked=False,
                required=True,
                materiality="high",
                mode="DCF",
                scenario_scope="Base",
            ),
            AssumptionCard(
                key="terminal_growth",
                label="Terminal Growth Rate",
                value=0.03,
                unit="%",
                suggested_min=0.0,
                suggested_max=0.05,
                confidence=0.45,
                source="Analyst input",
                locked=False,
                required=True,
                materiality="high",
                mode="DCF",
                scenario_scope="Base",
            ),
            AssumptionCard(
                key="terminal_exit_multiple",
                label="Exit Multiple (EV/EBITDA)",
                value=10.0,
                unit="x",
                suggested_min=5,
                suggested_max=18,
                confidence=0.3,
                source="Analyst input",
                locked=False,
                required=False,
                materiality="low",
                mode="DCF",
                scenario_scope="Base",
            ),
            AssumptionCard(
                key="ebitda_margin",
                label="EBITDA Margin (for Exit TV)",
                value=0.15,
                unit="%",
                suggested_min=0.05,
                suggested_max=0.35,
                confidence=0.3,
                source="Analyst input",
                locked=False,
                required=False,
                materiality="low",
                mode="DCF",
                scenario_scope="Base",
            ),
        ],
        "scenario_controls": [
            AssumptionCard(
                key="forecast_years",
                label="Forecast Years",
                value=5,
                unit="#",
                confidence=0.95,
                source="System",
                locked=False,
                required=False,
                materiality="low",
                mode="DCF",
                scenario_scope="Base",
            ),
            AssumptionCard(
                key="scenario_note",
                label="Scenario Note",
                value="",
                unit="",
                confidence=0.0,
                source="Analyst input",
                locked=False,
                required=False,
                materiality="low",
                mode="DCF",
                scenario_scope="Base",
            ),
        ],
    }


def base_comps_template() -> Dict[str, List[AssumptionCard]]:
    return {
        "revenue_drivers": [],
        "margins_costs": [],
        "reinvestment": [],
        "working_capital": [],
        "cost_of_capital": [],
        "terminal_assumptions": [],
        "scenario_controls": [
            AssumptionCard(
                key="multiple_basis",
                label="Multiple Basis (Trailing|Forward)",
                value="Trailing",
                unit="",
                confidence=0.8,
                source="Analyst input",
                locked=False,
                required=True,
                materiality="medium",
                mode="Comps",
                scenario_scope="Base",
            ),
            AssumptionCard(
                key="primary_multiple",
                label="Primary Multiple (EV/EBITDA|P/E)",
                value="EV/EBITDA",
                unit="",
                confidence=0.8,
                source="Analyst input",
                locked=False,
                required=True,
                materiality="high",
                mode="Comps",
                scenario_scope="Base",
            ),
        ],
    }


def base_multiples_template() -> Dict[str, List[AssumptionCard]]:
    return {
        "revenue_drivers": [],
        "margins_costs": [],
        "reinvestment": [],
        "working_capital": [],
        "cost_of_capital": [],
        "terminal_assumptions": [],
        "scenario_controls": [
            AssumptionCard(
                key="current_price",
                label="Current Price",
                value=0.0,
                unit="$",
                confidence=0.7,
                source="Analyst input",
                locked=False,
                required=True,
                materiality="high",
                mode="Multiples",
                scenario_scope="Base",
            ),
        ],
    }


def build_assumptions_template(mode: Mode, industry: Industry) -> Dict[str, List[AssumptionCard]]:
    if mode == "dcf":
        return base_dcf_template(industry)
    if mode == "comps":
        return base_comps_template()
    return base_multiples_template()


def flatten_assumptions(groups: Dict[str, List[AssumptionCard]]) -> Dict[str, AssumptionCard]:
    flat: Dict[str, AssumptionCard] = {}
    for _, cards in groups.items():
        for c in cards:
            flat[c.key] = c
    return flat


# =========================
# Root
# =========================
@api_router.get("/")
async def root() -> Dict[str, str]:
    return {"message": "valuation-os-backend"}


# =========================
# Projects
# =========================
@api_router.post("/projects", response_model=Project)
async def create_project(payload: ProjectCreate) -> Project:
    project = Project(name=payload.name.strip(), industry=payload.industry)
    await db.projects.insert_one(project.model_dump())

    # Initialize assumptions docs for all modes + scenarios
    for mode in ("dcf", "comps", "multiples"):
        for scenario in ("base", "bull", "bear"):
            groups = build_assumptions_template(mode, project.industry)
            doc = AssumptionsDoc(
                project_id=project.id,
                mode=mode,  # type: ignore
                scenario=scenario,  # type: ignore
                groups=groups,
            )
            await db.assumptions.insert_one(doc.model_dump())

    # Initialize peers doc
    peers_doc = PeersDoc(project_id=project.id)
    await db.comps_peers.insert_one(peers_doc.model_dump())

    # Initialize valuation summary doc
    summary = ValuationSummary(project_id=project.id, narrative="")
    await db.valuation_summary.insert_one(summary.model_dump())

    return project


@api_router.get("/projects", response_model=List[Project])
async def list_projects() -> List[Project]:
    docs = await db.projects.find({}, {"_id": 0}).sort("created_at", -1).to_list(500)
    return [Project(**d) for d in docs]


@api_router.get("/projects/{project_id}", response_model=Project)
async def get_project(project_id: str) -> Project:
    require_project_id(project_id)
    doc = await db.projects.find_one({"id": project_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Project not found")
    return Project(**doc)


@api_router.put("/projects/{project_id}", response_model=Project)
async def update_project(project_id: str, payload: ProjectUpdate) -> Project:
    require_project_id(project_id)
    existing = await db.projects.find_one({"id": project_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Project not found")

    updates: Dict[str, Any] = {"updated_at": now_iso()}
    if payload.name is not None:
        updates["name"] = payload.name.strip()

    industry_changed = False
    if payload.industry is not None:
        updates["industry"] = payload.industry
        industry_changed = payload.industry != existing.get("industry")

    await db.projects.update_one({"id": project_id}, {"$set": updates})

    # Re-condition on industry change: reset assumptions templates
    if industry_changed:
        new_industry = ensure_industry(updates["industry"])
        for mode in ("dcf", "comps", "multiples"):
            for scenario in ("base", "bull", "bear"):
                groups = build_assumptions_template(mode, new_industry)  # type: ignore[arg-type]

                # Convert AssumptionCard objects to dictionaries properly
                groups_dict: Dict[str, List[Dict[str, Any]]] = {}
                for group_name, cards in groups.items():
                    groups_dict[group_name] = []
                    for card in cards:
                        if hasattr(card, "model_dump"):
                            groups_dict[group_name].append(card.model_dump())
                        elif isinstance(card, dict):
                            groups_dict[group_name].append(card)
                        else:
                            groups_dict[group_name].append({"key": str(card), "label": str(card), "value": str(card)})

                await db.assumptions.update_one(
                    {"project_id": project_id, "mode": mode, "scenario": scenario},
                    {"$set": {"groups": groups_dict, "updated_at": now_iso()}},
                    upsert=True,
                )

        # Clear runs (optional but cleaner for MVP)
        await db.runs.delete_many({"project_id": project_id})

    updated = await db.projects.find_one({"id": project_id}, {"_id": 0})
    return Project(**updated)


@api_router.get("/projects/{project_id}/modes/{mode}/gating")
async def get_mode_gating(project_id: str, mode: str, scenario: Optional[str] = None) -> Dict[str, Any]:
    require_project_id(project_id)
    mode_t = ensure_mode(mode)
    scen = ensure_scenario(scenario)

    assumptions = await get_assumptions(project_id, mode_t, scen)

    prog = required_progress(assumptions, scen)

    # Base completeness is used to gate editing Bull/Bear on the frontend
    base_assumptions = await get_assumptions(project_id, mode_t, "base")
    base_prog = required_progress(base_assumptions, "base")

    return {
        "status": "ok",
        "mode": mode_t,
        "scenario": scen,
        "required": prog,
        "base_required": base_prog,


@api_router.post("/projects/{project_id}/modes/{mode}/freeze")
async def freeze_mode(project_id: str, mode: str, scenario: Optional[str] = None) -> Dict[str, Any]:
    require_project_id(project_id)
    mode_t = ensure_mode(mode)
    scen = ensure_scenario(scenario)

    assumptions = await get_assumptions(project_id, mode_t, scen)

    # Simple semantic: freeze for this mode+scenario, set v1.0 the first time.
    version = assumptions.model_version or "v1.0"

    await db.assumptions.update_one(
        {"project_id": project_id, "mode": mode_t, "scenario": scen},
        {
            "$set": {
                "frozen": True,
                "model_version": version,
                "exported_at": now_iso(),
                "updated_at": now_iso(),
            }
        },
        upsert=True,
    )

    return {
        "status": "ok",
        "mode": mode_t,
        "scenario": scen,
        "frozen": True,
        "model_version": version,
    }

        "frozen": bool(getattr(assumptions, "frozen", False)),
        "model_version": getattr(assumptions, "model_version", None),
        "exported_at": getattr(assumptions, "exported_at", None),
    }


# =========================
# Documents
# =========================
@api_router.post("/projects/{project_id}/documents", response_model=DocumentMeta)
async def upload_document(
    project_id: str,
    file: UploadFile = File(...),
    doc_class: DocClass = Form(...),
) -> DocumentMeta:
    require_project_id(project_id)
    b = await file.read()
    doc_id = new_id()
    doc = {
        "id": doc_id,
        "project_id": project_id,
        "filename": file.filename or "document",
        "mime": file.content_type or "application/octet-stream",
        "doc_class": doc_class,
        "bytes": b,
        "uploaded_at": now_iso(),
    }
    await db.documents.insert_one(doc)
    return DocumentMeta(**{k: v for k, v in doc.items() if k != "bytes"})


@api_router.get("/projects/{project_id}/documents", response_model=List[DocumentMeta])
async def list_documents(project_id: str) -> List[DocumentMeta]:
    require_project_id(project_id)
    docs = await db.documents.find({"project_id": project_id}, {"_id": 0, "bytes": 0}).sort(
        "uploaded_at", -1
    ).to_list(500)
    return [DocumentMeta(**d) for d in docs]


@api_router.delete("/documents/{doc_id}")
async def delete_document(doc_id: str) -> Dict[str, str]:
    await db.documents.delete_one({"id": doc_id})
    return {"status": "ok"}


# =========================
# Historicals
# =========================

def default_historicals(project_id: str) -> Historicals:
    current_year = datetime.now().year
    years = [current_year - 4, current_year - 3, current_year - 2, current_year - 1, current_year]
    income_statement = {
        "revenue": [None] * 5,
        "ebit": [None] * 5,
        "da": [None] * 5,
    }
    balance_sheet = {
        "debt": [None] * 5,
        "cash": [None] * 5,
        "shares": [None] * 5,
        "nwc": [None] * 5,
    }
    return Historicals(
        project_id=project_id,
        years=years,
        income_statement=income_statement,
        balance_sheet=balance_sheet,
    )


@api_router.get("/projects/{project_id}/historicals", response_model=Historicals)
async def get_historicals(project_id: str) -> Historicals:
    require_project_id(project_id)
    doc = await db.historicals.find_one({"project_id": project_id}, {"_id": 0})
    if not doc:
        h = default_historicals(project_id)
        await db.historicals.insert_one(h.model_dump())
        return h
    return Historicals(**doc)


@api_router.put("/projects/{project_id}/historicals", response_model=Historicals)
async def put_historicals(project_id: str, payload: Historicals) -> Historicals:
    require_project_id(project_id)
    if payload.project_id != project_id:
        raise HTTPException(status_code=400, detail="project_id mismatch")

    doc = payload.model_dump()
    doc["updated_at"] = now_iso()
    await db.historicals.update_one({"project_id": project_id}, {"$set": doc}, upsert=True)
    saved = await db.historicals.find_one({"project_id": project_id}, {"_id": 0})
    return Historicals(**saved)


# =========================
# Assumptions
# =========================
@api_router.get(
    "/projects/{project_id}/modes/{mode}/assumptions", response_model=AssumptionsDoc
)
async def get_assumptions(project_id: str, mode: str, scenario: Optional[str] = None) -> AssumptionsDoc:
    require_project_id(project_id)
    mode_t = ensure_mode(mode)
    scen = ensure_scenario(scenario)

    doc = await db.assumptions.find_one(
        {"project_id": project_id, "mode": mode_t, "scenario": scen}, {"_id": 0}
    )
    if not doc:
        proj = await db.projects.find_one({"id": project_id}, {"_id": 0})
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found")
        groups = build_assumptions_template(mode_t, ensure_industry(proj["industry"]))
        new_doc = AssumptionsDoc(project_id=project_id, mode=mode_t, scenario=scen, groups=groups)
        await db.assumptions.insert_one(new_doc.model_dump())
        return new_doc
    return AssumptionsDoc(**doc)


@api_router.put(
    "/projects/{project_id}/modes/{mode}/assumptions", response_model=AssumptionsDoc
)
async def put_assumptions(
    project_id: str, mode: str, payload: AssumptionsUpdate, scenario: Optional[str] = None
) -> AssumptionsDoc:
    require_project_id(project_id)
    mode_t = ensure_mode(mode)
    scen = ensure_scenario(scenario)

    existing = await db.assumptions.find_one(
        {"project_id": project_id, "mode": mode_t, "scenario": scen}, {"_id": 0}
    )
    if existing and bool(existing.get("frozen")) is True:
        raise HTTPException(status_code=409, detail="Assumptions are frozen for this version. Exported model is immutable.")

    # Convert AssumptionCard objects to dictionaries properly
    groups_dict: Dict[str, List[Dict[str, Any]]] = {}
    for group_name, cards in payload.groups.items():
        groups_dict[group_name] = []
        for card in cards:
            if hasattr(card, "model_dump"):
                groups_dict[group_name].append(card.model_dump())
            elif isinstance(card, dict):
                groups_dict[group_name].append(card)
            else:
                groups_dict[group_name].append({"key": str(card), "label": str(card), "value": str(card)})

    to_save = {
        "project_id": project_id,
        "mode": mode_t,
        "scenario": scen,
        "groups": groups_dict,
        "updated_at": now_iso(),
    }

    if existing:
        await db.assumptions.update_one({"id": existing["id"]}, {"$set": to_save})
        doc = await db.assumptions.find_one({"id": existing["id"]}, {"_id": 0})
        return AssumptionsDoc(**doc)

    new_doc = AssumptionsDoc(project_id=project_id, mode=mode_t, scenario=scen, groups=payload.groups)
    await db.assumptions.insert_one({**new_doc.model_dump(), **to_save})
    doc2 = await db.assumptions.find_one({"project_id": project_id, "mode": mode_t, "scenario": scen}, {"_id": 0})
    return AssumptionsDoc(**doc2)


def _safe_json_loads(s: str) -> Optional[dict]:
    try:
        return json.loads(s)
    except Exception:
        return None


@api_router.post(
    "/projects/{project_id}/modes/{mode}/assumptions/suggest",
)
async def suggest_assumptions(project_id: str, mode: str, scenario: Optional[str] = None) -> Dict[str, Any]:
    require_project_id(project_id)
    mode_t = ensure_mode(mode)
    scen = ensure_scenario(scenario)

    proj = await db.projects.find_one({"id": project_id}, {"_id": 0})
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")

    assumptions = await get_assumptions(project_id, mode_t, scen)
    historicals = await get_historicals(project_id)

    api_key = os.environ.get("EMERGENT_LLM_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="LLM key not configured")

    system_message = (
        "You are a junior equity research analyst. Provide mechanical suggestions only. "
        "Never lock anything. Output ONLY valid JSON." 
        "Return a JSON object: {suggestions: {assumption_key: {suggested_min, suggested_max, confidence, source, suggested_value}}}."
    )

    prompt = {
        "industry": proj["industry"],
        "mode": mode_t,
        "scenario": scen,
        "assumptions": json.loads(json.dumps(assumptions.model_dump(), default=str)),
        "historicals": json.loads(json.dumps(historicals.model_dump(), default=str)),
        "instructions": [
            "If unsure, keep wide ranges and low confidence.",
            "Use institutional neutral tone in source.",
            "Do not include commentary outside JSON.",
        ],
    }

    chat = LlmChat(api_key=api_key, session_id=f"suggest-{project_id}-{mode_t}-{scen}", system_message=system_message).with_model(
        "openai", "gpt-5.2"
    )

    try:
        resp = await chat.send_message(UserMessage(text=json.dumps(prompt)))
        raw = resp if isinstance(resp, str) else getattr(resp, "text", str(resp))
        parsed = _safe_json_loads(raw.strip())
        if not parsed:
            # Try extracting JSON block
            start = raw.find("{")
            end = raw.rfind("}")
            parsed = _safe_json_loads(raw[start : end + 1]) if start >= 0 and end >= 0 else None

        if not parsed or "suggestions" not in parsed:
            raise ValueError("LLM did not return expected JSON")

        # Return suggestions only; do not persist
        return {"status": "ok", "suggestions": parsed["suggestions"], "raw": raw[:2000]}
    except Exception as e:
        logger.exception("LLM suggest failed")
        return {"status": "error", "error": str(e)}


# =========================
# Comps peers
# =========================
@api_router.get("/projects/{project_id}/comps/peers", response_model=PeersDoc)
async def get_peers(project_id: str) -> PeersDoc:
    require_project_id(project_id)
    doc = await db.comps_peers.find_one({"project_id": project_id}, {"_id": 0})
    if not doc:
        peers_doc = PeersDoc(project_id=project_id)
        await db.comps_peers.insert_one(peers_doc.model_dump())
        return peers_doc
    return PeersDoc(**doc)


@api_router.put("/projects/{project_id}/comps/peers", response_model=PeersDoc)
async def put_peers(project_id: str, payload: PeersDoc) -> PeersDoc:
    require_project_id(project_id)
    if payload.project_id != project_id:
        raise HTTPException(status_code=400, detail="project_id mismatch")
    doc = payload.model_dump()
    doc["updated_at"] = now_iso()
    await db.comps_peers.update_one({"project_id": project_id}, {"$set": doc}, upsert=True)
    saved = await db.comps_peers.find_one({"project_id": project_id}, {"_id": 0})
    return PeersDoc(**saved)


# =========================
# Run logic
# =========================

def validate_locked_required(assumptions: AssumptionsDoc, required_keys: List[str]) -> Tuple[bool, List[str]]:
    flat = flatten_assumptions(assumptions.groups)
    missing: List[str] = []
    for k in required_keys:
        c = flat.get(k)
        if not c or c.locked is not True:
            missing.append(k)
    return (len(missing) == 0, missing)


def num(v: Any, default: float = 0.0) -> float:
    try:
        if v is None:
            return default
        if isinstance(v, bool):
            return float(default)
        return float(v)
    except Exception:
        return default


def last_non_null(xs: List[Optional[float]]) -> Optional[float]:
    for v in reversed(xs):
        if v is not None:
            return v
    return None


async def compute_dcf(project_id: str, scenario: Scenario) -> RunResult:
    proj = await db.projects.find_one({"id": project_id}, {"_id": 0})
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")
    industry = ensure_industry(proj["industry"])

    assumptions = await get_assumptions(project_id, "dcf", scenario)
    historicals = await get_historicals(project_id)

    flat = flatten_assumptions(assumptions.groups)

    # Required keys (must be human locked)
    required = [
        "ebit_margin",
        "tax_rate",
        "capex_pct_revenue",
        "da_pct_revenue",
        "nwc_pct_revenue",
        "rf",
        "erp",
        "beta",
        "cost_of_debt",
        "debt_weight",
        "terminal_method",
        "terminal_growth",
    ]
    if industry == "industrials":
        required += ["capacity_base", "utilization", "price_base", "capacity_growth", "price_growth"]
    else:
        required += ["mw", "plf", "tariff", "tariff_escalation"]

    ok, missing = validate_locked_required(assumptions, required)
    if not ok:
        return RunResult(
            project_id=project_id,
            mode="dcf",
            scenario=scenario,
            status="failed",
            validation={"missing_locked": missing, "notes": ["Lock all required assumptions before running."]},
            results={},
        )

    years = historicals.years
    last_rev = last_non_null(historicals.income_statement.get("revenue", []))
    if last_rev is None:
        return RunResult(
            project_id=project_id,
            mode="dcf",
            scenario=scenario,
            status="failed",
            validation={"missing_locked": ["historicals.revenue"], "notes": ["Enter historical revenue (at least latest year)."]},
            results={},
        )

    forecast_years = int(num(flat.get("forecast_years").value if flat.get("forecast_years") else 5, 5))

    ebit_margin = num(flat["ebit_margin"].value)
    tax = num(flat["tax_rate"].value)
    capex_pct = num(flat["capex_pct_revenue"].value)
    da_pct = num(flat["da_pct_revenue"].value)
    nwc_pct = num(flat["nwc_pct_revenue"].value)

    rf = num(flat["rf"].value)
    erp = num(flat["erp"].value)
    beta = num(flat["beta"].value)
    cod = num(flat["cost_of_debt"].value)
    dw = num(flat["debt_weight"].value)
    ew = max(0.0, 1.0 - dw)
    ke = rf + beta * erp
    wacc = ew * ke + dw * cod * (1.0 - tax)

    terminal_method = str(flat["terminal_method"].value)
    terminal_g = num(flat.get("terminal_growth").value)
    terminal_exit_multiple = num(flat.get("terminal_exit_multiple").value, 10.0)
    ebitda_margin = num(flat.get("ebitda_margin").value, ebit_margin + da_pct)

    # Latest balance sheet for net debt + shares
    last_debt = last_non_null(historicals.balance_sheet.get("debt", []))
    last_cash = last_non_null(historicals.balance_sheet.get("cash", []))
    last_shares = last_non_null(historicals.balance_sheet.get("shares", []))
    net_debt = (last_debt or 0.0) - (last_cash or 0.0)

    # Revenue build
    revenue: List[float] = []
    if industry == "industrials":
        cap0 = num(flat["capacity_base"].value)
        util = num(flat["utilization"].value)
        price0 = num(flat["price_base"].value)
        cap_g = num(flat["capacity_growth"].value)
        price_g = num(flat["price_growth"].value)
        for t in range(1, forecast_years + 1):
            cap_t = cap0 * ((1 + cap_g) ** t)
            price_t = price0 * ((1 + price_g) ** t)
            revenue.append(cap_t * util * price_t)
    else:
        mw = num(flat["mw"].value)
        plf = num(flat["plf"].value)
        tariff = num(flat["tariff"].value)
        esc = num(flat["tariff_escalation"].value)
        hours = 8760
        for t in range(1, forecast_years + 1):
            tariff_t = tariff * ((1 + esc) ** t)
            # $ = MWh * $/MWh ; MWh = MW * hours * PLF
            revenue.append(mw * hours * plf * tariff_t)

    # If user revenue is wildly off scale, anchor on last_rev
    # (manual-first environment; this keeps model usable)
    if abs(last_rev) > 0 and sum(revenue) > 0:
        scale = last_rev / revenue[0] if revenue[0] != 0 else 1.0
        # Only scale if within a broad sanity bound
        if 0.1 <= abs(scale) <= 10:
            revenue = [r * scale for r in revenue]

    ebit = [r * ebit_margin for r in revenue]
    nopat = [x * (1 - tax) for x in ebit]
    da = [r * da_pct for r in revenue]
    capex = [r * capex_pct for r in revenue]
    nwc = [r * nwc_pct for r in revenue]

    # delta NWC: first year vs last historical if available; else assume 0
    last_nwc = last_non_null(historicals.balance_sheet.get("nwc", []))
    delta_nwc: List[float] = []
    for i, nwc_t in enumerate(nwc):
        if i == 0:
            delta_nwc.append(nwc_t - (last_nwc or 0.0))
        else:
            delta_nwc.append(nwc_t - nwc[i - 1])

    fcff = [nopat[i] + da[i] - capex[i] - delta_nwc[i] for i in range(forecast_years)]

    disc = [1 / ((1 + wacc) ** (i + 1)) for i in range(forecast_years)]
    pv_fcff = [fcff[i] * disc[i] for i in range(forecast_years)]

    # Terminal
    if terminal_method.lower().startswith("exit"):
        ebitda_n = revenue[-1] * ebitda_margin
        tv = ebitda_n * terminal_exit_multiple
    else:
        # Gordon
        tv = (fcff[-1] * (1 + terminal_g)) / max(1e-6, (wacc - terminal_g))

    pv_tv = tv * disc[-1]
    ev = sum(pv_fcff) + pv_tv
    equity_value = ev - net_debt
    per_share = equity_value / (last_shares or 1.0) if (last_shares and last_shares != 0) else None

    result = RunResult(
        project_id=project_id,
        mode="dcf",
        scenario=scenario,
        status="success",
        validation={"missing_locked": [], "notes": []},
        results={
            "headline": {
                "wacc": wacc,
                "enterprise_value": ev,
                "equity_value": equity_value,
                "equity_value_per_share": per_share,
            },
            "forecast": {
                "years": list(range(years[-1] + 1, years[-1] + 1 + forecast_years)),
                "revenue": revenue,
                "ebit": ebit,
                "fcff": fcff,
                "pv_fcff": pv_fcff,
                "terminal_value": tv,
                "pv_terminal_value": pv_tv,
            },
        },
    )
    await db.runs.insert_one(result.model_dump())
    return result


async def compute_comps(project_id: str, scenario: Scenario) -> RunResult:
    assumptions = await get_assumptions(project_id, "comps", scenario)
    peers_doc = await get_peers(project_id)

    flat = flatten_assumptions(assumptions.groups)

    required = ["multiple_basis", "primary_multiple"]
    ok, missing = validate_locked_required(assumptions, required)
    if not ok:
        return RunResult(
            project_id=project_id,
            mode="comps",
            scenario=scenario,
            status="failed",
            validation={"missing_locked": missing, "notes": ["Lock required assumptions before running."]},
            results={},
        )

    primary = str(flat["primary_multiple"].value)

    rows = []
    multiples: List[float] = []

    for p in peers_doc.peers:
        ev = num(p.ev, 0)
        ebitda = num(p.ebitda, 0)
        ni = num(p.net_income, 0)
        shares = num(p.shares, 0)
        pe = None
        ev_ebitda = None
        if ebitda and ebitda != 0:
            ev_ebitda = ev / ebitda
        if ni and shares and shares != 0:
            price = (ev - 0.0) / shares  # no net debt in comps table for MVP
            pe = price / (ni / shares) if (ni / shares) != 0 else None

        rows.append({"peer": p.name, "ev": ev, "ebitda": ebitda, "net_income": ni, "shares": shares, "ev_ebitda": ev_ebitda, "pe": pe})
        if primary == "EV/EBITDA" and ev_ebitda is not None:
            multiples.append(ev_ebitda)
        if primary == "P/E" and pe is not None:
            multiples.append(pe)

    if not multiples:
        return RunResult(
            project_id=project_id,
            mode="comps",
            scenario=scenario,
            status="failed",
            validation={"missing_locked": [], "notes": ["Enter peer data sufficient to compute multiples."]},
            results={},
        )

    multiples_sorted = sorted(multiples)
    low = multiples_sorted[max(0, int(len(multiples_sorted) * 0.25) - 1)]
    mid = multiples_sorted[int(len(multiples_sorted) * 0.5)]
    high = multiples_sorted[min(len(multiples_sorted) - 1, int(len(multiples_sorted) * 0.75))]

    result = RunResult(
        project_id=project_id,
        mode="comps",
        scenario=scenario,
        status="success",
        validation={"missing_locked": [], "notes": []},
        results={
            "headline": {"primary_multiple": primary, "range_low": low, "range_mid": mid, "range_high": high},
            "table": rows,
        },
    )
    await db.runs.insert_one(result.model_dump())
    return result


async def compute_multiples(project_id: str, scenario: Scenario) -> RunResult:
    assumptions = await get_assumptions(project_id, "multiples", scenario)
    flat = flatten_assumptions(assumptions.groups)

    required = ["current_price"]
    ok, missing = validate_locked_required(assumptions, required)
    if not ok:
        return RunResult(
            project_id=project_id,
            mode="multiples",
            scenario=scenario,
            status="failed",
            validation={"missing_locked": missing, "notes": ["Lock required assumptions before running."]},
            results={},
        )

    historicals = await get_historicals(project_id)
    last_shares = last_non_null(historicals.balance_sheet.get("shares", []))
    last_debt = last_non_null(historicals.balance_sheet.get("debt", []))
    last_cash = last_non_null(historicals.balance_sheet.get("cash", []))
    last_ebit = last_non_null(historicals.income_statement.get("ebit", []))
    last_da = last_non_null(historicals.income_statement.get("da", []))

    price = num(flat["current_price"].value)
    mkt_cap = price * (last_shares or 0.0)
    net_debt = (last_debt or 0.0) - (last_cash or 0.0)
    ev = mkt_cap + net_debt
    ebitda = (last_ebit or 0.0) + (last_da or 0.0)

    ev_ebitda = ev / ebitda if ebitda else None

    result = RunResult(
        project_id=project_id,
        mode="multiples",
        scenario=scenario,
        status="success",
        validation={"missing_locked": [], "notes": []},
        results={
            "headline": {
                "price": price,
                "market_cap": mkt_cap,
                "enterprise_value": ev,
                "ev_ebitda": ev_ebitda,
            }
        },
    )
    await db.runs.insert_one(result.model_dump())
    return result


@api_router.post("/projects/{project_id}/modes/dcf/run", response_model=RunResult)
async def run_dcf(project_id: str, scenario: Optional[str] = None) -> RunResult:
    scen = ensure_scenario(scenario)
    return await compute_dcf(project_id, scen)


@api_router.post("/projects/{project_id}/modes/comps/run", response_model=RunResult)
async def run_comps(project_id: str, scenario: Optional[str] = None) -> RunResult:
    scen = ensure_scenario(scenario)
    return await compute_comps(project_id, scen)


@api_router.post("/projects/{project_id}/modes/multiples/run", response_model=RunResult)
async def run_multiples(project_id: str, scenario: Optional[str] = None) -> RunResult:
    scen = ensure_scenario(scenario)
    return await compute_multiples(project_id, scen)


@api_router.get("/projects/{project_id}/modes/{mode}/latest-run", response_model=Optional[RunResult])
async def latest_run(project_id: str, mode: str, scenario: Optional[str] = None) -> Optional[RunResult]:
    require_project_id(project_id)
    mode_t = ensure_mode(mode)
    scen = ensure_scenario(scenario)
    doc = await db.runs.find({"project_id": project_id, "mode": mode_t, "scenario": scen}, {"_id": 0}).sort(
        "created_at", -1
    ).to_list(1)
    if not doc:
        return None
    return RunResult(**doc[0])


# =========================
# Valuation Summary
# =========================
@api_router.get("/projects/{project_id}/valuation-summary")
async def get_valuation_summary(project_id: str) -> Dict[str, Any]:
    require_project_id(project_id)
    summary = await db.valuation_summary.find_one({"project_id": project_id}, {"_id": 0})
    if not summary:
        s = ValuationSummary(project_id=project_id)
        await db.valuation_summary.insert_one(s.model_dump())
        summary = s.model_dump()

    dcf = await latest_run(project_id, "dcf", "base")
    comps = await latest_run(project_id, "comps", "base")

    return {
        "status": "ok",
        "narrative": summary.get("narrative", ""),
        "dcf": (dcf.model_dump() if dcf else None),
        "comps": (comps.model_dump() if comps else None),
    }


class ValuationSummaryUpdate(BaseModel):
    narrative: str


@api_router.put("/projects/{project_id}/valuation-summary")
async def put_valuation_summary(project_id: str, payload: ValuationSummaryUpdate) -> Dict[str, Any]:
    require_project_id(project_id)
    await db.valuation_summary.update_one(
        {"project_id": project_id},
        {"$set": {"narrative": payload.narrative, "updated_at": now_iso()}},
        upsert=True,
    )
    return {"status": "ok"}


# =========================
# Excel Export
# =========================

def style_sheet(ws):
    ws.sheet_view.showGridLines = True
    ws.freeze_panes = "B2"


def set_col_widths(ws, widths: Dict[int, float]):
    for col_idx, w in widths.items():
        ws.column_dimensions[get_column_letter(col_idx)].width = w


def cell(ws, r: int, c: int, value=None, bold=False, fill=None, num_format=None, align=None):
    x = ws.cell(row=r, column=c, value=value)
    if bold:
        x.font = Font(bold=True, color="1F2933")
    if fill:
        x.fill = fill
    if num_format:
        x.number_format = num_format
    if align:
        x.alignment = align
    return x


HEADER_FILL = PatternFill("solid", fgColor="E8EEF9")
SECTION_FILL = PatternFill("solid", fgColor="F1F5F9")
THIN = Side(style="thin", color="CBD5E1")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def apply_table_border(ws, start_row: int, start_col: int, end_row: int, end_col: int):
    for r in range(start_row, end_row + 1):
        for c in range(start_col, end_col + 1):
            ws.cell(row=r, column=c).border = BORDER


def build_dcf_workbook(project: dict, historicals: Historicals, assumptions: AssumptionsDoc) -> Workbook:
    wb = Workbook()

    # Tab order per spec
    tab_names = [
        "Assumptions",
        "Historical Financials",
        "Revenue Build",
        "Operating Costs",
        "Income Statement",
        "Working Capital",
        "Capex",
        "FCFF",
        "DCF Valuation",
        "Sensitivities",
    ]

    # Create sheets
    ws0 = wb.active
    ws0.title = tab_names[0]
    sheets = {tab_names[0]: ws0}
    for name in tab_names[1:]:
        sheets[name] = wb.create_sheet(title=name)

    # ============ Assumptions ============
    ws = sheets["Assumptions"]
    style_sheet(ws)
    set_col_widths(ws, {1: 34, 2: 18, 3: 12, 4: 22, 5: 14})

    cell(ws, 1, 1, f"Project: {project['name']}", bold=True)
    cell(ws, 1, 3, f"Industry: {project['industry']}", bold=True)
    cell(ws, 1, 5, f"Scenario: {assumptions.scenario}", bold=True)

    r = 3
    for group_label, cards in assumptions.groups.items():
        # section header
        cell(ws, r, 1, group_label.replace("_", " ").title(), bold=True, fill=SECTION_FILL)
        for c in range(1, 6):
            ws.cell(row=r, column=c).fill = SECTION_FILL
        r += 1
        cell(ws, r, 1, "Assumption", bold=True, fill=HEADER_FILL)
        cell(ws, r, 2, "Value", bold=True, fill=HEADER_FILL)
        cell(ws, r, 3, "Unit", bold=True, fill=HEADER_FILL)
        cell(ws, r, 4, "Suggested Range", bold=True, fill=HEADER_FILL)
        cell(ws, r, 5, "Locked", bold=True, fill=HEADER_FILL)
        r += 1
        start = r
        for a in cards:
            cell(ws, r, 1, a.label)
            cell(ws, r, 2, a.value)
            cell(ws, r, 3, a.unit)
            rng = ""
            if a.suggested_min is not None or a.suggested_max is not None:
                rng = f"{a.suggested_min if a.suggested_min is not None else ''} to {a.suggested_max if a.suggested_max is not None else ''}"
            cell(ws, r, 4, rng)
            cell(ws, r, 5, "Y" if a.locked else "N")
            r += 1
        end = r - 1
        apply_table_border(ws, start - 2, 1, end, 5)
        r += 2

    # ============ Historical Financials ============
    ws = sheets["Historical Financials"]
    style_sheet(ws)
    set_col_widths(ws, {1: 28, 2: 14, 3: 14, 4: 14, 5: 14, 6: 14})

    years = historicals.years
    cell(ws, 1, 1, "Historical Financials (Manual Inputs)", bold=True)
    for i, y in enumerate(years):
        cell(ws, 2, 2 + i, y, bold=True, fill=HEADER_FILL, align=Alignment(horizontal="center"))

    metrics = [
        ("Revenue", ("income_statement", "revenue"), "#,##0"),
        ("EBIT", ("income_statement", "ebit"), "#,##0"),
        ("D&A", ("income_statement", "da"), "#,##0"),
        ("Debt", ("balance_sheet", "debt"), "#,##0"),
        ("Cash", ("balance_sheet", "cash"), "#,##0"),
        ("Shares", ("balance_sheet", "shares"), "#,##0"),
        ("NWC", ("balance_sheet", "nwc"), "#,##0"),
    ]

    r = 3
    for label, (section, key), fmt in metrics:
        cell(ws, r, 1, label, bold=True)
        values = getattr(historicals, section).get(key, [None] * len(years))
        for i, v in enumerate(values):
            cell(ws, r, 2 + i, v, num_format=fmt)
        r += 1
    apply_table_border(ws, 2, 1, r - 1, 1 + len(years))

    # ============ Revenue Build (formulas) ============
    ws = sheets["Revenue Build"]
    style_sheet(ws)
    set_col_widths(ws, {1: 28, 2: 14, 3: 14, 4: 14, 5: 14, 6: 14, 7: 14})

    # Forecast years derived from last historical year
    forecast_years = 5
    last_y = years[-1]
    fc_years = [last_y + i for i in range(1, forecast_years + 1)]

    cell(ws, 1, 1, "Revenue Build", bold=True)
    for i, y in enumerate(fc_years):
        cell(ws, 2, 2 + i, y, bold=True, fill=HEADER_FILL, align=Alignment(horizontal="center"))

    # Put references to Assumptions sheet
    # We will reference by row lookups (simple MVP). To keep auditable, we keep the assumption values copied into this sheet.
    flat = flatten_assumptions(assumptions.groups)
    industry = project["industry"]

    r = 3
    if industry == "industrials":
        rows = [
            ("Capacity", "capacity_base", "units"),
            ("Utilisation", "utilization", "%"),
            ("Price", "price_base", "$ / unit"),
        ]
        for label, key, unit in rows:
            cell(ws, r, 1, label, bold=True)
            base_val = num(flat[key].value)
            growth_key = "capacity_growth" if key == "capacity_base" else "price_growth" if key == "price_base" else None
            growth = num(flat[growth_key].value) if growth_key else 0.0

            for i in range(forecast_years):
                if key == "utilization":
                    cell(ws, r, 2 + i, base_val, num_format="0.00%")
                else:
                    # base * (1+g)^t
                    cell(ws, r, 2 + i, f"={base_val}*(1+{growth})^{i+1}")
            r += 1

        # Revenue row
        cell(ws, r, 1, "Revenue", bold=True)
        for i in range(forecast_years):
            # Capacity * Util * Price
            cell(ws, r, 2 + i, "=B3*B4*B5".replace("B", get_column_letter(2 + i)), num_format="#,##0")
        r += 1

    else:
        rows = [
            ("MW", "mw", "MW"),
            ("PLF", "plf", "%"),
            ("Tariff", "tariff", "$ / MWh"),
        ]
        for label, key, unit in rows:
            cell(ws, r, 1, label, bold=True)
            base_val = num(flat[key].value)
            esc = num(flat["tariff_escalation"].value) if key == "tariff" else 0.0
            for i in range(forecast_years):
                if key == "plf":
                    cell(ws, r, 2 + i, base_val, num_format="0.00%")
                elif key == "tariff":
                    cell(ws, r, 2 + i, f"={base_val}*(1+{esc})^{i+1}")
                else:
                    cell(ws, r, 2 + i, base_val)
            r += 1

        cell(ws, r, 1, "Revenue", bold=True)
        for i in range(forecast_years):
            col = get_column_letter(2 + i)
            # MW * 8760 * PLF * Tariff
            cell(ws, r, 2 + i, f"={col}3*8760*{col}4*{col}5", num_format="#,##0")
        r += 1

    apply_table_border(ws, 2, 1, r - 1, 1 + forecast_years)

    # ============ Operating Costs / IS / WC / Capex / FCFF / DCF Valuation ============
    # MVP: keep clean, auditable cross-sheet formulas
    ws_is = sheets["Income Statement"]
    ws_fcff = sheets["FCFF"]
    ws_val = sheets["DCF Valuation"]
    for w in (ws_is, ws_fcff, ws_val):
        style_sheet(w)
        set_col_widths(w, {1: 28, 2: 14, 3: 14, 4: 14, 5: 14, 6: 14, 7: 14})

    for i, y in enumerate(fc_years):
        cell(ws_is, 2, 2 + i, y, bold=True, fill=HEADER_FILL, align=Alignment(horizontal="center"))
        cell(ws_fcff, 2, 2 + i, y, bold=True, fill=HEADER_FILL, align=Alignment(horizontal="center"))
        cell(ws_val, 2, 2 + i, y, bold=True, fill=HEADER_FILL, align=Alignment(horizontal="center"))

    # Income Statement
    cell(ws_is, 1, 1, "Forecast Income Statement", bold=True)
    cell(ws_is, 3, 1, "Revenue", bold=True)
    cell(ws_is, 4, 1, "EBIT Margin", bold=True)
    cell(ws_is, 5, 1, "EBIT", bold=True)

    ebit_margin = num(flat["ebit_margin"].value)
    for i in range(forecast_years):
        col = get_column_letter(2 + i)
        cell(ws_is, 3, 2 + i, f"='Revenue Build'!{col}6", num_format="#,##0")
        cell(ws_is, 4, 2 + i, ebit_margin, num_format="0.00%")
        cell(ws_is, 5, 2 + i, f"={col}3*{col}4", num_format="#,##0")
    apply_table_border(ws_is, 2, 1, 5, 1 + forecast_years)

    # FCFF build
    cell(ws_fcff, 1, 1, "FCFF Forecast", bold=True)
    rows = [
        ("EBIT", "='Income Statement'!B5"),
        ("Tax Rate", str(num(flat["tax_rate"].value))),
        ("NOPAT", "=B3*(1-B4)"),
        ("D&A (% Rev)", str(num(flat["da_pct_revenue"].value))),
        ("D&A", "='Revenue Build'!B6*B6"),
        ("Capex (% Rev)", str(num(flat["capex_pct_revenue"].value))),
        ("Capex", "='Revenue Build'!B6*B8"),
        ("NWC (% Rev)", str(num(flat["nwc_pct_revenue"].value))),
        ("NWC", "='Revenue Build'!B6*B10"),
        ("ΔNWC", "=B11-IFERROR(A11,0)"),
        ("FCFF", "=B5+B7-B9-B12"),
    ]

    # Put labels
    for idx, (label, _) in enumerate(rows):
        cell(ws_fcff, 3 + idx, 1, label, bold=True)

    for i in range(forecast_years):
        col = get_column_letter(2 + i)
        # Place EBIT formula reference in row 3
        ws_fcff[f"{col}3"] = f"='Income Statement'!{col}5"
        ws_fcff[f"{col}4"] = num(flat["tax_rate"].value)
        ws_fcff[f"{col}5"] = f"={col}3*(1-{col}4)"
        ws_fcff[f"{col}6"] = num(flat["da_pct_revenue"].value)
        ws_fcff[f"{col}7"] = f"='Revenue Build'!{col}6*{col}6"
        ws_fcff[f"{col}8"] = num(flat["capex_pct_revenue"].value)
        ws_fcff[f"{col}9"] = f"='Revenue Build'!{col}6*{col}8"
        ws_fcff[f"{col}10"] = num(flat["nwc_pct_revenue"].value)
        ws_fcff[f"{col}11"] = f"='Revenue Build'!{col}6*{col}10"
        # ΔNWC: current NWC minus prior year NWC (use previous column)
        if i == 0:
            ws_fcff[f"{col}12"] = f"={col}11-IFERROR('Historical Financials'!{get_column_letter(1+len(years))}9,0)"
        else:
            prev = get_column_letter(1 + i)
            ws_fcff[f"{col}12"] = f"={col}11-{prev}11"
        ws_fcff[f"{col}13"] = f"={col}5+{col}7-{col}9-{col}12"

        # Formats
        for rr in range(3, 14):
            ws_fcff[f"{col}{rr}"].number_format = "#,##0" if rr in (3, 5, 7, 9, 11, 12, 13) else "0.00%"

    apply_table_border(ws_fcff, 2, 1, 13, 1 + forecast_years)

    # Valuation
    cell(ws_val, 1, 1, "DCF Valuation", bold=True)
    labels = [
        "WACC",
        "Discount Factor",
        "FCFF",
        "PV(FCFF)",
        "Terminal Value",
        "PV(Terminal)",
    ]


# (freeze endpoint defined in API section below)

    for i, lab in enumerate(labels):
        cell(ws_val, 3 + i, 1, lab, bold=True)

    # WACC constant
    rf = num(flat["rf"].value)
    erp = num(flat["erp"].value)
    beta = num(flat["beta"].value)
    cod = num(flat["cost_of_debt"].value)
    tax = num(flat["tax_rate"].value)
    dw = num(flat["debt_weight"].value)
    ew = 1 - dw
    ke = rf + beta * erp
    wacc = ew * ke + dw * cod * (1 - tax)

    for i in range(forecast_years):
        col = get_column_letter(2 + i)
        ws_val[f"{col}3"] = wacc
        ws_val[f"{col}3"].number_format = "0.00%"
        ws_val[f"{col}4"] = f"=1/(1+{col}3)^{i+1}"
        ws_val[f"{col}4"].number_format = "0.000"
        ws_val[f"{col}5"] = f"='FCFF'!{col}13"
        ws_val[f"{col}5"].number_format = "#,##0"
        ws_val[f"{col}6"] = f"={col}5*{col}4"
        ws_val[f"{col}6"].number_format = "#,##0"

    # Terminal value (use last year)
    terminal_method = str(flat["terminal_method"].value)
    terminal_g = num(flat["terminal_growth"].value)
    terminal_multiple = num(flat["terminal_exit_multiple"].value, 10.0)
    ebitda_margin = num(flat["ebitda_margin"].value, ebit_margin + num(flat["da_pct_revenue"].value))

    last_col = get_column_letter(1 + forecast_years)
    if terminal_method.lower().startswith("exit"):
        # EBITDA = Revenue * EBITDA margin
        tv_formula = f"=('Revenue Build'!{last_col}6*{ebitda_margin})*{terminal_multiple}"
    else:
        tv_formula = f"=({last_col}5*(1+{terminal_g}))/({last_col}3-{terminal_g})"

    ws_val[f"{last_col}7"] = tv_formula
    ws_val[f"{last_col}7"].number_format = "#,##0"
    ws_val[f"{last_col}8"] = f"={last_col}7*{last_col}4"
    ws_val[f"{last_col}8"].number_format = "#,##0"

    cell(ws_val, 9, 1, "Enterprise Value", bold=True)
    ws_val["B9"] = f"=SUM(B6:{last_col}6)+{last_col}8"
    ws_val["B9"].number_format = "#,##0"

    # Equity bridge uses last historical debt/cash/shares
    cell(ws_val, 11, 1, "Net Debt (Debt - Cash)", bold=True)
    ws_val["B11"] = "='Historical Financials'!F6-'Historical Financials'!F7"
    ws_val["B11"].number_format = "#,##0"

    cell(ws_val, 12, 1, "Equity Value", bold=True)
    ws_val["B12"] = "=B9-B11"
    ws_val["B12"].number_format = "#,##0"

    cell(ws_val, 13, 1, "Shares", bold=True)
    ws_val["B13"] = "='Historical Financials'!F8"

    cell(ws_val, 14, 1, "Equity Value / Share", bold=True)
    ws_val["B14"] = "=IFERROR(B12/B13,\"\")"
    ws_val["B14"].number_format = "$#,##0.00"

    apply_table_border(ws_val, 2, 1, 14, 1 + forecast_years)

    # Sensitivities (simple table)
    ws = sheets["Sensitivities"]
    style_sheet(ws)
    set_col_widths(ws, {1: 18, 2: 14, 3: 14, 4: 14, 5: 14, 6: 14})
    cell(ws, 1, 1, "Sensitivity: Equity Value / Share", bold=True)
    cell(ws, 2, 1, "WACC \\ g", bold=True, fill=HEADER_FILL)

    g_vals = [max(0.0, terminal_g - 0.01), terminal_g, terminal_g + 0.01]
    wacc_vals = [max(0.0, wacc - 0.01), wacc, wacc + 0.01]

    for j, g in enumerate(g_vals):
        cell(ws, 2, 2 + j, g, bold=True, fill=HEADER_FILL)
        ws.cell(row=2, column=2 + j).number_format = "0.00%"

    for i, w in enumerate(wacc_vals):
        cell(ws, 3 + i, 1, w, bold=True, fill=HEADER_FILL)
        ws.cell(row=3 + i, column=1).number_format = "0.00%"
        for j, g in enumerate(g_vals):
            # Use TV gordon sensitivity against same last-year FCFF from FCFF tab
            # EV/share approx = (PV fcff + PV tv) / shares (keep net debt constant)
            last_col = get_column_letter(1 + forecast_years)
            tv = f"=('FCFF'!{last_col}13*(1+{g}))/({w}-{g})"
            pv_tv = f"({tv})*'DCF Valuation'!{last_col}4"
            ev = f"SUM('DCF Valuation'!B6:{last_col}6)+{pv_tv}"
            eq = f"({ev})-'DCF Valuation'!B11"
            per = f"IFERROR(({eq})/'DCF Valuation'!B13,\"\")"
            ws.cell(row=3 + i, column=2 + j, value=f"={per}")

    apply_table_border(ws, 2, 1, 5, 4)

    return wb


def build_comps_workbook(project: dict, peers: PeersDoc, assumptions: AssumptionsDoc) -> Workbook:
    wb = Workbook()
    ws = wb.active
    ws.title = "Comps"
    style_sheet(ws)
    set_col_widths(ws, {1: 28, 2: 14, 3: 14, 4: 14, 5: 14, 6: 14, 7: 14})

    cell(ws, 1, 1, f"Trading Comparables — {project['name']}", bold=True)

    headers = ["Peer", "EV", "EBITDA", "EV/EBITDA", "Net Income", "Shares", "P/E"]
    for i, h in enumerate(headers):
        cell(ws, 3, 1 + i, h, bold=True, fill=HEADER_FILL)

    r = 4
    for p in peers.peers:
        cell(ws, r, 1, p.name)
        cell(ws, r, 2, p.ev, num_format="#,##0")
        cell(ws, r, 3, p.ebitda, num_format="#,##0")
        ws.cell(row=r, column=4, value=f"=IFERROR(B{r}/C{r},\"\")").number_format = "0.00x"
        cell(ws, r, 5, p.net_income, num_format="#,##0")
        cell(ws, r, 6, p.shares, num_format="#,##0")
        ws.cell(row=r, column=7, value=f"=IFERROR((B{r}/F{r})/(E{r}/F{r}),\"\")").number_format = "0.00x"
        r += 1

    apply_table_border(ws, 3, 1, r - 1, 7)

    # Summary range
    cell(ws, r + 1, 1, "Summary", bold=True, fill=SECTION_FILL)
    cell(ws, r + 2, 1, "EV/EBITDA (Median)", bold=True)
    ws.cell(row=r + 2, column=2, value=f"=MEDIAN(D4:D{r-1})").number_format = "0.00x"
    cell(ws, r + 3, 1, "P/E (Median)", bold=True)
    ws.cell(row=r + 3, column=2, value=f"=MEDIAN(G4:G{r-1})").number_format = "0.00x"

    return wb


def build_multiples_workbook(project: dict, historicals: Historicals, assumptions: AssumptionsDoc) -> Workbook:
    wb = Workbook()
    ws = wb.active
    ws.title = "Equity Multiples"
    style_sheet(ws)
    set_col_widths(ws, {1: 32, 2: 18, 3: 16})

    cell(ws, 1, 1, f"Equity Multiples — {project['name']}", bold=True)

    flat = flatten_assumptions(assumptions.groups)
    price = num(flat.get("current_price").value if flat.get("current_price") else 0.0)

    # Latest historical fields
    debt = last_non_null(historicals.balance_sheet.get("debt", [])) or 0.0
    cash = last_non_null(historicals.balance_sheet.get("cash", [])) or 0.0
    shares = last_non_null(historicals.balance_sheet.get("shares", [])) or 0.0
    ebit = last_non_null(historicals.income_statement.get("ebit", [])) or 0.0
    da = last_non_null(historicals.income_statement.get("da", [])) or 0.0

    cell(ws, 3, 1, "Current Price", bold=True)
    cell(ws, 3, 2, price, num_format="$#,##0.00")

    cell(ws, 4, 1, "Shares", bold=True)
    cell(ws, 4, 2, shares, num_format="#,##0")

    cell(ws, 5, 1, "Market Cap", bold=True)
    ws["B5"] = "=B3*B4"

    cell(ws, 6, 1, "Net Debt", bold=True)
    cell(ws, 6, 2, debt - cash, num_format="#,##0")

    cell(ws, 7, 1, "Enterprise Value", bold=True)
    ws["B7"] = "=B5+B6"

    cell(ws, 8, 1, "EBITDA", bold=True)
    cell(ws, 8, 2, ebit + da, num_format="#,##0")

    cell(ws, 9, 1, "EV/EBITDA", bold=True)
    ws["B9"] = "=IFERROR(B7/B8,\"\")"

    apply_table_border(ws, 3, 1, 9, 2)
    return wb


@api_router.get("/projects/{project_id}/modes/{mode}/export.xlsx")
async def export_xlsx(project_id: str, mode: str, scenario: Optional[str] = None):
    require_project_id(project_id)
    mode_t = ensure_mode(mode)
    scen = ensure_scenario(scenario)

    proj = await db.projects.find_one({"id": project_id}, {"_id": 0})
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found")

    if mode_t == "dcf":
        historicals = await get_historicals(project_id)
        assumptions = await get_assumptions(project_id, "dcf", scen)
        wb = build_dcf_workbook(proj, historicals, assumptions)
        filename = f"{proj['name']}-DCF-{scen}.xlsx"
    elif mode_t == "comps":
        peers = await get_peers(project_id)
        assumptions = await get_assumptions(project_id, "comps", scen)
        wb = build_comps_workbook(proj, peers, assumptions)
        filename = f"{proj['name']}-Comps-{scen}.xlsx"
    else:
        historicals = await get_historicals(project_id)
        assumptions = await get_assumptions(project_id, "multiples", scen)
        wb = build_multiples_workbook(proj, historicals, assumptions)
        filename = f"{proj['name']}-Multiples-{scen}.xlsx"

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=\"{filename}\""},
    )


# =========================
# Attach router
# =========================
app.include_router(api_router)


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
