# =============================================================================
# langgraph_vehicle_repair_full.py
#
# Agentic AI Vehicle Repair System — FULL 7-Agent LangGraph Implementation
# Final Year Project (FYP)
#
# Agents Implemented:
#   1. Service Workflow Agent   — Create job, assign mechanic, estimate time, priority
#   2. Spare Parts Agent        — Recommend parts & check SQLite inventory availability
#   3. Auto-Scheduling Agent    — Schedule repair slot based on priority & workshop load
#   4. Billing Agent            — Calculate actual cost of damage repair
#   5. Fleet Monitoring Agent   — Track vehicles & work progress across the fleet
#   6. Analytics Agent          — Most common damage, failure trends (stored in SQLite)
#   7. Mechanic Assistant Agent — Step-by-step repair guide for the mechanic
#
# Graph Flow (linear):
#   START
#     → service_workflow_agent
#     → spare_parts_agent
#     → scheduling_agent
#     → mechanic_assistant_agent
#     → billing_agent
#     → fleet_monitoring_agent
#     → analytics_agent
#   END
#
# Hardware: Runs locally on GPU via Ollama (qwen2.5:3b / qwen3:4b).
# Persistence: SQLite via LangGraph SqliteSaver + custom domain tables.
# =============================================================================

import os
import uuid
import sqlite3
import json
import random
import time
from datetime import datetime, timedelta
from typing import TypedDict, List, Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field


from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.sqlite import SqliteSaver
from vision import detect_damage, get_damage_labels

# RAG pipeline — imports all needed functions from our rag_pipeline.py
from rag_pipeline import build_vector_store, rag_answer, retrieve_context
# ---------------------------------------------------------------------------
# Environment
# ---------------------------------------------------------------------------
load_dotenv()

# All agents now use local Ollama models (qwen2.5:3b / qwen3:4b).
# No external API key is required to run this system offline.

# Resolve Ollama host — falls back to localhost for local dev, overridden in Docker via env var
_OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")

# Path to the single SQLite file used for BOTH LangGraph state AND domain data
DB_PATH = "vehicle_repair_system.db"

# ---------------------------------------------------------------------------
# RAG Vector Store — Initialised ONCE at module load (after env is confirmed).
#
# Points at the Suzuki Swift Workshop Manual PDF.  On first run it processes
# all 2,513 pages and saves the FAISS index to disk.  Every subsequent run
# loads the saved index in ~2 seconds.
#
# UPDATE THIS PATH to wherever the PDF lives on your machine:
# ---------------------------------------------------------------------------
_MANUAL_PDF_PATH = "Suzuki-Swift-2000-2010-workshop-manual.pdf"
VECTOR_STORE = None  # Start empty to save RAM

def get_vector_store():
    global VECTOR_STORE
    if VECTOR_STORE is None:
        print("[Startup] Loading RAG vector store from workshop manual...")
        VECTOR_STORE = build_vector_store(
            pdf_path       = _MANUAL_PDF_PATH,
            include_vision = False,
            save_path      = "swift_manual_faiss_index",
        )
        print("[Startup] ✓ RAG vector store ready.")
    return VECTOR_STORE
# Vector store is loaded lazily on first use via get_vector_store().
# Do NOT call build_vector_store() here — it runs on every import/restart.


# =============================================================================
# SECTION 1 — DOMAIN DATABASE SETUP
# =============================================================================
# These tables store real operational data (inventory, fleet, analytics).
# They are SEPARATE from the LangGraph checkpointer tables, but live in the
# same .db file for simplicity in an FYP context.
# =============================================================================

def init_domain_database(db_path: str = DB_PATH):
    """
    Initialise all domain-specific SQLite tables.
    Called once at startup — safe to call multiple times (IF NOT EXISTS).
    """
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # -- Spare Parts Inventory --
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS parts_inventory (
            part_id       INTEGER PRIMARY KEY AUTOINCREMENT,
            part_name     TEXT    NOT NULL,
            quantity      INTEGER NOT NULL DEFAULT 0,
            unit_cost_inr REAL    NOT NULL
        )
    """)

    # -- Mechanics Table --
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS mechanics (
            mechanic_id   INTEGER PRIMARY KEY AUTOINCREMENT,
            name          TEXT    NOT NULL,
            specialisation TEXT   NOT NULL,
            is_available  INTEGER NOT NULL DEFAULT 1   -- 1=available, 0=busy
        )
    """)

    # -- Repair Slots / Schedule --
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS repair_slots (
            slot_id       INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id        TEXT    NOT NULL,
            mechanic_id   INTEGER NOT NULL,
            scheduled_at  TEXT    NOT NULL,
            duration_hrs  REAL    NOT NULL
        )
    """)

    # -- Fleet / Job Tracking --
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS fleet_jobs (
            job_id        TEXT    PRIMARY KEY,
            vehicle_reg   TEXT    NOT NULL DEFAULT 'UNKNOWN',
            damage_labels TEXT    NOT NULL,   -- JSON string
            priority      TEXT    NOT NULL,
            status        TEXT    NOT NULL DEFAULT 'CREATED',  -- CREATED/IN_PROGRESS/COMPLETED
            total_cost_inr REAL   NOT NULL DEFAULT 0.0,        -- filled by billing agent
            created_at    TEXT    NOT NULL,
            updated_at    TEXT    NOT NULL
        )
    """)

    # Migrate existing DB: add total_cost_inr if it doesn't exist yet
    try:
        cursor.execute("ALTER TABLE fleet_jobs ADD COLUMN total_cost_inr REAL NOT NULL DEFAULT 0.0")
    except Exception:
        pass  # Column already exists — safe to ignore

    # -- Analytics: Damage Frequency Log --
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS damage_analytics (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            damage_label  TEXT    NOT NULL,
            job_id        TEXT    NOT NULL,
            logged_at     TEXT    NOT NULL
        )
    """)

    # -- Customer Ratings --
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS customer_ratings (
            rating_id     INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id        TEXT    NOT NULL,
            rating        REAL    NOT NULL CHECK(rating BETWEEN 1 AND 5),
            submitted_at  TEXT    NOT NULL
        )
    """)

    # -- Seed customer ratings if table is empty --
    cursor.execute("SELECT COUNT(*) FROM customer_ratings")
    if cursor.fetchone()[0] == 0:
        import random as _rnd
        from datetime import datetime as _dt, timedelta as _td
        sample_ratings = []
        for i in range(20):
            rating = round(_rnd.choices(
                [5.0, 4.5, 4.0, 3.5, 3.0],
                weights=[40, 30, 18, 8, 4]
            )[0], 1)
            days_ago = _rnd.randint(1, 120)
            submitted = (_dt.now() - _td(days=days_ago)).isoformat()
            sample_ratings.append((f"SEED-JOB-{i+1:03d}", rating, submitted))
        cursor.executemany(
            "INSERT INTO customer_ratings (job_id, rating, submitted_at) VALUES (?,?,?)",
            sample_ratings
        )

    # -- Seed mechanics if table is empty --
    cursor.execute("SELECT COUNT(*) FROM mechanics")
    if cursor.fetchone()[0] == 0:
        mechanics_seed = [
            ("Rajesh Kumar",  "Body & Paint",        1),
            ("Anil Sharma",   "Electrical Systems",  1),
            ("Suresh Patel",  "Engine & Drivetrain", 1),
            ("Vikram Singh",  "General Repairs",     1),
        ]
        cursor.executemany(
            "INSERT INTO mechanics (name, specialisation, is_available) VALUES (?,?,?)",
            mechanics_seed
        )

    # -- Seed inventory if table is empty --
    cursor.execute("SELECT COUNT(*) FROM parts_inventory")
    if cursor.fetchone()[0] == 0:
        parts_seed = [
            ("Front Bumper Assembly",  5,  4500.0),
            ("Rear Bumper Assembly",   3,  4200.0),
            ("Headlight Unit (Left)",  8,  2800.0),
            ("Headlight Unit (Right)", 7,  2800.0),
            ("Taillight Unit",         6,  1800.0),
            ("Windshield Glass",       4, 12000.0),
            ("Door Panel",             2,  6500.0),
            ("Hood Panel",             1, 15000.0),
            ("Side Mirror Assembly",  10,  1200.0),
            ("Tyre (195/65 R15)",      12,  3500.0),
            ("Engine Oil (5W-30) 4L",  20,   650.0),
            ("Brake Pads Set",         15,   950.0),
        ]
        cursor.executemany(
            "INSERT INTO parts_inventory (part_name, quantity, unit_cost_inr) VALUES (?,?,?)",
            parts_seed
        )

    conn.commit()
    conn.close()
    print("[DB] ✓ Domain database initialised.")


# =============================================================================
# SECTION 2 — LANGGRAPH STATE DEFINITION
# =============================================================================

class VehicleRepairState(TypedDict):
    """
    Central shared state flowing through all 7 agent nodes.

    Fields
    ------
    job_id           : Unique repair job identifier (UUID).
    vehicle_reg      : Vehicle registration number (e.g., 'MH12AB1234').
    damage_labels    : Raw YOLOv8 detection output — list of damage class names.
    priority         : Urgency level: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'.
    assigned_mechanic: Name of the mechanic assigned to this job.
    estimated_time_hrs: Estimated total repair time in hours.
    repair_plan      : Dict — diagnosis + ordered repair steps.
    parts_list       : List of (part_name, quantity_needed) tuples as dicts.
    parts_availability: Dict mapping part_name → availability status.
    scheduled_slot   : ISO datetime string for the scheduled repair start.
    total_cost_inr   : Final estimated repair cost in INR.
    billing_breakdown: Dict with line-item costs (labour, parts, taxes).
    fleet_status     : Current status of this job in the fleet tracker.
    analytics_summary: Dict summarising damage trends from historical data.
    """
    job_id             : str
    vehicle_reg        : str
    damage_labels      : List[str]
    priority           : str
    assigned_mechanic  : str
    estimated_time_hrs : float
    repair_plan        : dict
    parts_list         : List[dict]
    parts_availability : dict
    scheduled_slot     : str
    total_cost_inr     : float
    billing_breakdown  : dict
    fleet_status       : str
    analytics_summary  : dict


# =============================================================================
# SECTION 3 — PYDANTIC SCHEMAS FOR STRUCTURED LLM OUTPUT
# =============================================================================

# ----- Schema for Agent 1: Service Workflow -----
class ServiceWorkflowOutput(BaseModel):
    priority: str = Field(
        description="Repair urgency. MUST be one of: 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL'."
    )
    estimated_time_hrs: float = Field(
        description="Estimated total repair time in hours (e.g., 2.5)."
    )
    job_summary: str = Field(
        description="One-sentence summary of the repair job for the service record."
    )


# ----- Schema for Agent 2: Spare Parts -----
class PartRequirement(BaseModel):
    part_name      : str = Field(description="Exact name of the spare part needed.")
    quantity_needed: int = Field(description="Number of units required (usually 1).")


class SparePartsOutput(BaseModel):
    required_parts: List[PartRequirement] = Field(
        description="Complete list of spare parts and consumables needed for this repair."
    )


# ----- Schema for Agent 7: Mechanic Assistant -----
class RepairStep(BaseModel):
    step_number       : int = Field(default=1, description="Sequential step number starting at 1.")
    action            : str = Field(default="Inspect and assess damage", description="Clear, imperative repair action.")
    tool_needed       : str = Field(default="Visual inspection", description="Primary tool or equipment required.")
    time_estimate_mins: int = Field(default=15, description="Time in minutes to complete this step.")


class MechanicAssistantOutput(BaseModel):
    diagnosis     : str              = Field(
        default="Vehicle damage assessment complete — refer to damage labels for details.",
        description=(
            "A single concise paragraph (2-3 sentences) summarising the overall vehicle condition "
            "and what the repair job involves. Do NOT break it into per-damage sections. "
            "Write it as a professional mechanic's overall assessment."
        )
    )
    steps         : List[RepairStep] = Field(
        default_factory=lambda: [RepairStep()],
        description=(
            "Exactly 6 ordered repair steps. Each step action must be a full descriptive sentence "
            "explaining WHAT to do, HOW to do it, and WHY — referencing the specific damage. "
            "Time estimates should be realistic: 20-90 minutes per step."
        )
    )
    safety_warning: str              = Field(
        default="Wear appropriate PPE at all times during repair.",
        description="One specific safety instruction relevant to the detected damage types."
    )


# ----- Schema for Agent 5: Billing -----
class BillingOutput(BaseModel):
    labour_cost_inr : float = Field(description="Labour charge in INR based on time and complexity.")
    parts_cost_inr  : float = Field(description="Total cost of all required spare parts in INR.")
    tax_inr         : float = Field(description="GST (18%) on the total pre-tax amount.")
    total_cost_inr  : float = Field(description="Grand total cost in INR including all charges.")
    cost_justification: str = Field(description="One-sentence explanation of the major cost drivers.")


# =============================================================================
# SECTION 4 — LLM INITIALISATION
# =============================================================================
from langchain_ollama import ChatOllama

# ── Agents 1, 2, 5 — structured output (qwen2.5:3b — fast & reliable for JSON) ──
_local_llm = ChatOllama(
    model="qwen2.5:3b",
    temperature=0.2,
    format="json",
    num_predict=1024,
    base_url=_OLLAMA_HOST,
)

# ── Agents 4, 7 — reasoning & RAG (qwen3:4b — more capable) ──────────────
_qwen3_llm = ChatOllama(
    model="qwen3:4b",
    temperature=0.2,
    format="json",
    num_predict=2048,
    base_url=_OLLAMA_HOST,
)

# Structured chains → qwen2.5:3b (Agents 1, 2, 5)
workflow_chain   = _local_llm.with_structured_output(ServiceWorkflowOutput)
parts_chain      = _local_llm.with_structured_output(SparePartsOutput)
billing_chain    = _local_llm.with_structured_output(BillingOutput)

# Reasoning chains → qwen3:4b (Agents 4, 7)
mechanic_chain   = _qwen3_llm.with_structured_output(MechanicAssistantOutput)
analytics_llm    = _qwen3_llm

# =============================================================================
# SECTION 5 — AGENT NODE FUNCTIONS
# =============================================================================


# ---------------------------------------------------------------------------
# Agent 1 — Service Workflow Agent
# Responsibility: Assess priority, estimate repair time, assign mechanic,
#                 create the fleet job record in SQLite.
# ---------------------------------------------------------------------------

def service_workflow_agent(state: VehicleRepairState) -> dict:
    """
    Service Workflow Agent
    ----------------------
    - Decides priority and time estimate using the local Qwen LLM.
    - Queries SQLite to assign the first available mechanic.
    - Creates the initial fleet_jobs record.
    """
    print("\n[1/7] Service Workflow Agent → Assessing job...")

    damage_summary = ", ".join(state["damage_labels"])

    prompt = (
        f"You are a senior vehicle service advisor at an Indian automotive workshop.\n\n"
        f"A vehicle (Reg: {state['vehicle_reg']}) has the following YOLOv8-detected damage:\n"
        f"  {damage_summary}\n\n"
        f"Assess the repair priority, estimate total repair time, and provide a job summary."
    )

    result: ServiceWorkflowOutput = workflow_chain.invoke(prompt)

    # --- Mechanic Assignment: query SQLite for first available mechanic ---
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "SELECT mechanic_id, name FROM mechanics WHERE is_available = 1 LIMIT 1"
    )
    row = cursor.fetchone()

    if row:
        mechanic_id, mechanic_name = row
        # Mark mechanic as busy
        cursor.execute(
            "UPDATE mechanics SET is_available = 0 WHERE mechanic_id = ?",
            (mechanic_id,)
        )
    else:
        mechanic_name = "Unassigned (all mechanics busy)"

    # --- Create fleet job record ---
    now = datetime.now().isoformat()
    cursor.execute("""
        INSERT OR REPLACE INTO fleet_jobs
            (job_id, vehicle_reg, damage_labels, priority, status, total_cost_inr, created_at, updated_at)
        VALUES (?, ?, ?, ?, 'CREATED', 0.0, ?, ?)
    """, (
        state["job_id"],
        state["vehicle_reg"],
        json.dumps(state["damage_labels"]),
        result.priority,
        now, now
    ))

    conn.commit()
    conn.close()

    print(f"  ✓ Priority: {result.priority} | Time: {result.estimated_time_hrs}h | Mechanic: {mechanic_name}")
    time.sleep(4)  # Rate-limit guard between sequential LLM calls

    return {
        "priority"          : result.priority,
        "estimated_time_hrs": result.estimated_time_hrs,
        "assigned_mechanic" : mechanic_name,
    }


# ---------------------------------------------------------------------------
# Agent 2 — Spare Parts Agent
# Responsibility: Recommend required parts and check real SQLite inventory.
# ---------------------------------------------------------------------------

def spare_parts_agent(state: VehicleRepairState) -> dict:
    """
    Spare Parts Agent
    -----------------
    - Asks the local Qwen LLM which parts are needed for the detected damage.
    - Cross-references each part against the parts_inventory SQLite table.
    - Returns availability status for every recommended part.
    """
    print("\n[2/7] Spare Parts Agent → Recommending parts & checking inventory...")

    damage_summary = ", ".join(state["damage_labels"])

    prompt = (
        f"You are a spare parts specialist at an Indian vehicle workshop.\n\n"
        f"Detected vehicle damage: {damage_summary}\n"
        f"Repair priority: {state['priority']}\n\n"
        f"List ALL the actual replacement parts, fluids, and major consumables (like paint or body filler) needed for this repair job.\n"
        f"CRITICAL INSTRUCTION 1: Do NOT include mechanic tools, equipment, or Personal Protective Equipment (PPE) like repair gloves, safety glasses, shop towels, or generic solvents. Only list billable automotive parts.\n"
        f"CRITICAL INSTRUCTION 2: Do NOT guess or invent random body panels (like doors, fenders, or bumpers) unless the damage specifically mentions them. Since the damage is '{damage_summary}', only list parts strictly required to fix those specific items."
    )

    result: SparePartsOutput = parts_chain.invoke(prompt)

    # --- Inventory check against SQLite ---
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    parts_list_dicts = []
    availability_map = {}

    for part_req in result.required_parts:
        # Improved fuzzy match: try each word in the part name until a DB row is found
        inv_row = None
        words = part_req.part_name.split()
        for word in words:
            if len(word) < 3:   # skip short/common words like 'of', 'a'
                continue
            cursor.execute(
                "SELECT part_name, quantity, unit_cost_inr FROM parts_inventory "
                "WHERE LOWER(part_name) LIKE LOWER(?)",
                (f"%{word}%",)
            )
            inv_row = cursor.fetchone()
            if inv_row:
                break   # found a match — stop trying further words

        if inv_row:
            inv_name, qty, cost = inv_row
            status = "IN STOCK" if qty >= part_req.quantity_needed else "LOW STOCK"
        else:
            status = "NOT IN STOCK — ORDER REQUIRED"

        parts_list_dicts.append({
            "part_name"      : part_req.part_name,
            "quantity_needed": part_req.quantity_needed,
        })
        availability_map[part_req.part_name] = status
        print(f"  • {part_req.part_name} × {part_req.quantity_needed} → {status}")

    conn.close()

    time.sleep(4)  # Rate-limit guard
    return {
        "parts_list"        : parts_list_dicts,
        "parts_availability": availability_map,
    }


# ---------------------------------------------------------------------------
# Agent 3 — Auto-Scheduling Agent
# Responsibility: Schedule a repair slot based on priority and workshop load.
# ---------------------------------------------------------------------------

def scheduling_agent(state: VehicleRepairState) -> dict:
    """
    Auto-Scheduling Agent
    ----------------------
    - Schedules a repair slot based on priority using deterministic rules.
    - No LLM call needed — the mapping is fully rule-based.
    - Writes the slot into the repair_slots SQLite table.
    - Returns the scheduled datetime string.
    """
    print("\n[3/7] Auto-Scheduling Agent → Booking repair slot...")

    # Deterministic mapping — no Gemini call needed here
    priority_to_hours = {
        "CRITICAL": 1,
        "HIGH"    : 4,
        "MEDIUM"  : 24,
        "LOW"     : 48,
    }
    offset_hrs = priority_to_hours.get(state["priority"].upper(), 24)
    scheduling_note = f"{state['priority']} priority → slotted in {offset_hrs}h"
    scheduled_at = (datetime.now() + timedelta(hours=offset_hrs)).isoformat()

    # Write slot to SQLite
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Get the mechanic_id for the assigned mechanic name
    cursor.execute(
        "SELECT mechanic_id FROM mechanics WHERE name = ?",
        (state["assigned_mechanic"],)
    )
    row = cursor.fetchone()
    mechanic_id = row[0] if row else 1   # fallback to ID 1

    cursor.execute("""
        INSERT INTO repair_slots (job_id, mechanic_id, scheduled_at, duration_hrs)
        VALUES (?, ?, ?, ?)
    """, (state["job_id"], mechanic_id, scheduled_at, state["estimated_time_hrs"]))

    conn.commit()
    conn.close()

    print(f"  ✓ Slot booked: {scheduled_at}  ({scheduling_note})")

    return {"scheduled_slot": scheduled_at}


# ---------------------------------------------------------------------------
# Agent 7 — Mechanic Assistant Agent
# Responsibility: Produce a clean, step-by-step repair guide for the mechanic.
# ---------------------------------------------------------------------------

def mechanic_assistant_agent(state: VehicleRepairState) -> dict:
    """
    Mechanic Assistant Agent
    ------------------------
    - Generates a structured, step-by-step repair guide using the local Qwen LLM.
    - Uses YOLOv8 damage labels + parts list as context.
    - Output is formatted for the mechanic on the workshop floor.
    """
    print("\n[4/7] Mechanic Assistant Agent → Generating repair guide...")

    damage_summary = ", ".join(state["damage_labels"])
    parts_summary  = ", ".join([p["part_name"] for p in state["parts_list"]])

    prompt = (
        f"You are a senior automotive mechanic at an Indian workshop.\n\n"
        f"Vehicle Job Details:\n"
        f"  Damage Detected : {damage_summary}\n"
        f"  Priority        : {state['priority']}\n"
        f"  Parts Available : {parts_summary}\n\n"
        f"TASK 1 — DIAGNOSIS:\n"
        f"Write a single concise paragraph (2-3 sentences) summarising the vehicle's overall "
        f"condition. Mention the damage types collectively and the general repair scope. "
        f"Do NOT write separate sections per damage. Keep it professional and brief.\n\n"
        f"TASK 2 — REPAIR STEPS:\n"
        f"Write exactly 6 repair steps. Each step must:\n"
        f"  - Be a full descriptive sentence (not just a label) explaining what to do and how\n"
        f"  - Reference the actual damage ({damage_summary}) where relevant\n"
        f"  - Specify realistic tools used in Indian workshops\n"
        f"  - Have a time estimate between 20-90 minutes\n"
        f"  - Progress logically from assessment → disassembly → repair → reassembly → QC"
    )

    try:
        result: MechanicAssistantOutput = mechanic_chain.invoke(prompt)
    except Exception as e:
        print(f"  ⚠ Mechanic chain parsing failed, using fallback: {e}")
        result = MechanicAssistantOutput(
            diagnosis=(
                f"The vehicle presents with {damage_summary}, requiring a structured repair at "
                f"{state['priority']} priority. A thorough assessment and component-level repair "
                f"is needed to restore the vehicle to safe operating condition."
            ),
            steps=[
                RepairStep(step_number=1, action=f"Conduct a comprehensive workshop assessment — inspect and document the extent of {damage_summary} with photographs, noting all structural and cosmetic damage before any work begins", tool_needed="Inspection lamp, digital camera, damage report sheet", time_estimate_mins=25),
                RepairStep(step_number=2, action=f"Safely lift the vehicle on a hydraulic jack and secure it, then remove all trim panels, fasteners, and covers around the {state['damage_labels'][0] if state['damage_labels'] else 'damaged'} area to gain clear access for repair", tool_needed="Hydraulic jack, axle stands, trim removal kit, socket set", time_estimate_mins=30),
                RepairStep(step_number=3, action=f"Remove and replace the primary damaged component(s): {', '.join(state['damage_labels'][:2])} — carefully unbolt, disconnect wiring or fluid lines if present, and fit the new parts from inventory", tool_needed="Torque wrench, ring spanner set, wire connectors", time_estimate_mins=60),
                RepairStep(step_number=4, action=f"Treat and prepare all affected body panels — clean with panel wipe solvent, apply rust inhibitor to bare metal, fill surface imperfections with body filler, and sand to 240-grit for a smooth base", tool_needed="Body filler, orbital sander, panel wipe, 240-grit sandpaper", time_estimate_mins=45),
                RepairStep(step_number=5, action="Apply two coats of matched primer followed by topcoat paint using spray equipment; allow full cure time between coats and blend into adjacent panels to achieve seamless finish", tool_needed="Spray gun, colour-matched paint, masking tape, infrared curing lamp", time_estimate_mins=75),
                RepairStep(step_number=6, action="Reassemble all removed trim and panels, torque all fasteners to spec, then conduct a full functional check and road test — verify all systems operate normally and no warning lights are present", tool_needed="Torque wrench, OBD-II scanner, test drive route", time_estimate_mins=30),
            ],
            safety_warning=f"Wear full PPE including gloves, safety glasses, and dust mask throughout. Disconnect the vehicle battery before handling any electrical components near the {damage_summary} repair area.",
        )

    repair_plan = {
        "diagnosis"     : result.diagnosis,
        "steps"         : [s.model_dump() for s in result.steps],
        "safety_warning": result.safety_warning,
    }

    print(f"  ✓ Repair guide ready: {len(result.steps)} steps.")
    print(f"  ⚠ Safety: {result.safety_warning}")
    time.sleep(4)  # Rate-limit guard

    return {"repair_plan": repair_plan}


# ---------------------------------------------------------------------------
# Agent 5 — Billing Agent
# Responsibility: Calculate the actual cost of the repair.
# ---------------------------------------------------------------------------

def billing_agent(state: VehicleRepairState) -> dict:
    """
    Billing Agent
    -------------
    - Computes labour cost, parts cost, and GST using the local Qwen LLM.
    - Returns a complete billing breakdown dict.
    """
    print("\n[5/7] Billing Agent → Calculating repair cost...")

    import sys
    import os
    cost_model_path = os.path.join(os.path.dirname(__file__), "files", "cost_model", "cost_model")
    if cost_model_path not in sys.path:
        sys.path.append(cost_model_path)
        
    try:
        from files.cost_model.cost_model.src.predict import predict_repair_cost
        use_ml_model = True
    except ImportError:
        use_ml_model = False

    # Fetch actual part costs from inventory or ML model
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    parts_cost_detail = []
    calculated_parts_cost = 0.0
    any_unknown_cost = False
    
    # Infer severity from damage_labels
    severity_str = "Moderate"
    for label in state.get("damage_labels", []):
        label_lower = label.lower()
        if "severe" in label_lower or "smash" in label_lower or "broken" in label_lower:
            severity_str = "Severe"
            break
        if "minor" in label_lower or "scratch" in label_lower:
            severity_str = "Minor"

    applied_ml_parts = set()

    for part in state["parts_list"]:
        unit_cost = None
        is_duplicate_ml = False
        qty = part['quantity_needed']
        
        # 1. Try ML Cost Model first (for body panels)
        if use_ml_model:
            lower_name = part['part_name'].lower()
            mapped_part = None
            new_ml_parts = [
                "crack", "damaged_bumper", "damaged_door", "damaged_fender", 
                "damaged_trunk", "damaged-head-light", "damaged-hood", "dent", 
                "glass shatter", "lamp broken", "missing_grille", "RunningBoard-Dent", 
                "scratch", "shattered-glass", "Sidemirror Damage", "tire flat"
            ]
            
            for np in new_ml_parts:
                # Check if ML label is in the part name (e.g., 'damaged bumper' in 'front damaged bumper')
                # OR if the part name is inside the ML label (e.g., 'tire' in 'tire flat', 'lamp' in 'lamp broken')
                np_clean = np.lower().replace("_", " ").replace("-", " ")
                if np_clean in lower_name or lower_name in np_clean:
                    mapped_part = np
                    break
                    
            if not mapped_part:
                # Try word-by-word intersection for tricky names
                for np in new_ml_parts:
                    np_clean = np.lower().replace("_", " ").replace("-", " ")
                    llm_words = set(lower_name.split())
                    ml_words = set(np_clean.split())
                    if llm_words.intersection(ml_words):
                        mapped_part = np
                        break
                    
            if not mapped_part:
                if "bumper" in lower_name: mapped_part = "Bumper"
                elif "light" in lower_name: mapped_part = "Light"
                elif "door" in lower_name: mapped_part = "Door"
                elif "fender" in lower_name: mapped_part = "Fender"
                elif "windshield" in lower_name or "glass" in lower_name: mapped_part = "Windshield"
                elif "hood" in lower_name or "bonnet" in lower_name: mapped_part = "Bonnet"
                elif "dickey" in lower_name or "boot" in lower_name or "trunk" in lower_name: mapped_part = "Dickey"
            
            if mapped_part:
                if mapped_part in applied_ml_parts:
                    unit_cost = 0.0
                    is_duplicate_ml = True
                    print(f"    [ML Model] Skipping recurring cost for {mapped_part} (already priced)")
                else:
                    try:
                        # Using default make/model 'HONDA City' for demo, car age 5 years
                        unit_cost = predict_repair_cost("HONDA", "City", mapped_part, severity=severity_str, car_age=5)
                        print(f"    [ML Model] Predicted cost for {mapped_part} ({severity_str}): ₹{unit_cost:,.0f}")
                        applied_ml_parts.add(mapped_part)
                    except Exception as e:
                        print(f"    [ML Model error] for {mapped_part}: {e}")
                        unit_cost = None

        # 2. Fallback to SQLite Inventory
        if unit_cost is None:
            words = part['part_name'].split()
            for word in words:
                if len(word) < 3:   # skip short/common words
                    continue
                cursor.execute(
                    "SELECT unit_cost_inr FROM parts_inventory "
                    "WHERE LOWER(part_name) LIKE LOWER(?)",
                    (f"%{word}%",)
                )
                row = cursor.fetchone()
                if row:
                    unit_cost = row[0]
                    break

        if unit_cost is not None:
            if is_duplicate_ml:
                parts_cost_detail.append(
                    f"{part['part_name']} × {qty} @ ₹0 (cost covered in main ML estimate)"
                )
            else:
                parts_cost_detail.append(
                    f"{part['part_name']} × {qty} @ ₹{unit_cost:.0f}"
                )
                calculated_parts_cost += (unit_cost * qty)
        else:
            # Cost unknown — signal LLM to estimate it
            print(f"    [LLM Fallback] Price unknown for {part['part_name']}, LLM will estimate.")
            any_unknown_cost = True
            parts_cost_detail.append(
                f"{part['part_name']} × {qty} @ price unknown (estimate based on Indian market 2025)"
            )
            
    conn.close()

    parts_detail_str = "\n  ".join(parts_cost_detail) if parts_cost_detail else "None"

    # Add explicit instruction for LLM to ONLY output the sum of estimated parts
    estimate_note = (
        "\nIMPORTANT: Some parts are marked 'price unknown'. Estimate a realistic cost for them. "
        "In your 'parts_cost_inr' output, provide ONLY the sum of your estimated costs for these unknown parts. "
        "Do NOT include the costs of the parts that already have prices listed."
        if any_unknown_cost else "Since all parts have known prices, output 0 for 'parts_cost_inr'."
    )

    prompt = (
        f"You are an automotive billing specialist at an Indian workshop.\n\n"
        f"Job Summary:\n"
        f"  Damage        : {', '.join(state['damage_labels'])}\n"
        f"  Parts Required:\n  {parts_detail_str}\n\n"
        f"Labour rate: ₹600/hr. Estimated time: {state['estimated_time_hrs']} hrs.\n{estimate_note}\n\n"
        f"Output 'labour_cost_inr' as {state['estimated_time_hrs'] * 600}, 'tax_inr' as 0, and 'total_cost_inr' as 0 (math will be done later). "
        f"Provide a brief, one-sentence professional justification of the overall repair costs."
    )

    try:
        result: BillingOutput = billing_chain.invoke(prompt)
        llm_estimated_parts = result.parts_cost_inr
        cost_note = result.cost_justification
    except Exception as e:
        print(f"    [LLM Error] Failed to parse billing output: {e}")
        llm_estimated_parts = 0.0
        cost_note = "Costs reflect ML predictions and standard Indian workshop rates. LLM estimation for unknown parts failed."

    # --- Combine ML Known Costs + LLM Estimated Costs + Python Math ---
    final_parts_cost = calculated_parts_cost + llm_estimated_parts
    final_labour_cost = state['estimated_time_hrs'] * 600.0
    final_tax = (final_parts_cost + final_labour_cost) * 0.18
    final_total = final_parts_cost + final_labour_cost + final_tax

    breakdown = {
        "labour_cost_inr": round(final_labour_cost, 2),
        "parts_cost_inr" : round(final_parts_cost, 2),
        "tax_inr"        : round(final_tax, 2),
        "total_cost_inr" : round(final_total, 2),
        "note"           : cost_note,
    }

    # --- Persist total cost back to fleet_jobs so Admin Analytics can query it ---
    conn2 = sqlite3.connect(DB_PATH)
    cursor2 = conn2.cursor()
    cursor2.execute("""
        UPDATE fleet_jobs
        SET total_cost_inr = ?, updated_at = ?
        WHERE job_id = ?
    """, (final_total, datetime.now().isoformat(), state["job_id"]))
    conn2.commit()
    conn2.close()

    print(f"  ✓ Total Cost: ₹{final_total:,.0f}  (Labour: ₹{final_labour_cost:,.0f} | Parts: ₹{final_parts_cost:,.0f} [ML: ₹{calculated_parts_cost:,.0f} + LLM Est: ₹{llm_estimated_parts:,.0f}] | GST: ₹{final_tax:,.0f})")
    time.sleep(4)  # Rate-limit guard

    return {
        "total_cost_inr"  : final_total,
        "billing_breakdown": breakdown,
    }


# ---------------------------------------------------------------------------
# Agent 6 — Fleet Monitoring Agent
# Responsibility: Update this job's status; report overall fleet workload.
# ---------------------------------------------------------------------------

def fleet_monitoring_agent(state: VehicleRepairState) -> dict:
    """
    Fleet Monitoring Agent
    ----------------------
    - Updates the fleet_jobs table status to IN_PROGRESS.
    - Queries the DB for a summary of all active jobs.
    - Pure data / DB agent — no LLM call.
    """
    print("\n[6/7] Fleet Monitoring Agent → Updating fleet records...")

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Update current job status
    now = datetime.now().isoformat()
    cursor.execute("""
        UPDATE fleet_jobs
        SET status = 'IN_PROGRESS', updated_at = ?
        WHERE job_id = ?
    """, (now, state["job_id"]))

    # Report on overall fleet
    cursor.execute("SELECT status, COUNT(*) FROM fleet_jobs GROUP BY status")
    fleet_counts = {row[0]: row[1] for row in cursor.fetchall()}

    cursor.execute("SELECT COUNT(*) FROM fleet_jobs WHERE priority IN ('HIGH','CRITICAL')")
    urgent_count = cursor.fetchone()[0]

    conn.commit()
    conn.close()

    print(f"  ✓ Fleet status: {fleet_counts}  |  Urgent jobs: {urgent_count}")

    return {"fleet_status": "IN_PROGRESS"}


# ---------------------------------------------------------------------------
# Agent 7b — Analytical Dashboard Agent
# Responsibility: Log damage data; surface failure trends from historical SQLite data.
# ---------------------------------------------------------------------------

def analytics_agent(state: VehicleRepairState) -> dict:
    """
    Analytical Dashboard Agent
    ---------------------------
    - Logs each detected damage label into the damage_analytics table.
    - Queries the table for the most common damage types.
    - Uses the local Qwen LLM to interpret the trends.
    """
    print("\n[7/7] Analytics Agent → Logging damage & generating insights...")

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Log damage for this job
    now = datetime.now().isoformat()
    for label in state["damage_labels"]:
        cursor.execute("""
            INSERT INTO damage_analytics (damage_label, job_id, logged_at)
            VALUES (?, ?, ?)
        """, (label, state["job_id"], now))

    # Query top 5 most common damage labels across all jobs
    cursor.execute("""
        SELECT damage_label, COUNT(*) as freq
        FROM damage_analytics
        GROUP BY damage_label
        ORDER BY freq DESC
        LIMIT 5
    """)
    top_damages = cursor.fetchall()

    # Total jobs processed
    cursor.execute("SELECT COUNT(DISTINCT job_id) FROM damage_analytics")
    total_jobs = cursor.fetchone()[0]

    conn.commit()
    conn.close()

    # Format for LLM prompt
    trend_lines = "\n".join(
        [f"  {i+1}. {label} — {freq} occurrence(s)" for i, (label, freq) in enumerate(top_damages)]
    )

    prompt = (
        f"You are a vehicle fleet analytics expert.\n\n"
        f"Based on data from {total_jobs} repair job(s), the top recurring damage types are:\n"
        f"{trend_lines}\n\n"
        f"In 2-3 sentences, describe the key failure trends and one actionable preventive "
        f"recommendation for the workshop manager. Be concise."
    )

    # Use plain LLM — just need a text insight, not structured output
    trend_response = analytics_llm.invoke(prompt)
    raw = trend_response.content if hasattr(trend_response, "content") else str(trend_response)

    # qwen3:4b with format="json" wraps output in JSON — extract just the text value
    try:
        parsed = _json.loads(raw)
        if isinstance(parsed, dict):
            # Grab the first string value found in the dict
            trend_text = next(
                (v for v in parsed.values() if isinstance(v, str) and len(v) > 20),
                raw
            )
        else:
            trend_text = raw
    except Exception:
        trend_text = raw

    analytics_summary = {
        "total_jobs_analysed": total_jobs,
        "top_damage_types"   : [{"label": l, "count": c} for l, c in top_damages],
        "trend_insight"      : trend_text,
    }

    print(f"  ✓ Damage analytics logged. Top damage: {top_damages[0][0] if top_damages else 'N/A'}")

    return {"analytics_summary": analytics_summary}




# =============================================================================
# SECTION 6 — GRAPH COMPILATION
# =============================================================================

# Module-level cache — graph is built once and reused across all run_system() calls
_GRAPH_CACHE = None
_SAVER_CACHE = None

def build_graph() -> tuple:
    global _GRAPH_CACHE, _SAVER_CACHE
    if _GRAPH_CACHE is not None:
        return _GRAPH_CACHE, _SAVER_CACHE

    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    checkpointer = SqliteSaver(conn)

    builder = StateGraph(VehicleRepairState)

    # Register nodes
    builder.add_node("service_workflow_agent",  service_workflow_agent)
    builder.add_node("spare_parts_agent",       spare_parts_agent)
    builder.add_node("scheduling_agent",        scheduling_agent)
    builder.add_node("mechanic_assistant_agent", mechanic_assistant_agent)
    builder.add_node("billing_agent",           billing_agent)
    builder.add_node("fleet_monitoring_agent",  fleet_monitoring_agent)
    builder.add_node("analytics_agent",         analytics_agent)
  # --- THE PARALLEL EDGES ---
    
    # 1. Start the workflow
    builder.add_edge(START, "service_workflow_agent")

    # 2. FAN OUT: Run Parts, Scheduling, and Fleet concurrently!
    builder.add_edge("service_workflow_agent", "spare_parts_agent")
    builder.add_edge("service_workflow_agent", "scheduling_agent")
    builder.add_edge("service_workflow_agent", "fleet_monitoring_agent")

    # 3. Fast Branches go straight to END
    builder.add_edge("scheduling_agent", END)
    builder.add_edge("fleet_monitoring_agent", END)

    # 4. The Main Heavy Branch continues sequentially
    builder.add_edge("spare_parts_agent", "mechanic_assistant_agent")
    builder.add_edge("mechanic_assistant_agent", "billing_agent")
    builder.add_edge("billing_agent", "analytics_agent")

    # 5. Main branch ends
    builder.add_edge("analytics_agent", END)

    compiled_graph = builder.compile(checkpointer=checkpointer)

    print("[Graph] ✓ All 7 agent nodes registered.")
    print(f"[Graph] ✓ SQLite persistence → '{DB_PATH}'")

    _GRAPH_CACHE = compiled_graph
    _SAVER_CACHE = checkpointer
    return compiled_graph, checkpointer


# =============================================================================
# SECTION 7 — MOCK EXECUTION
# =============================================================================

if __name__ == "__main__":

    print("=" * 70)
    print("  Agentic Vehicle Repair System — Full 7-Agent LangGraph Demo")
    print("=" * 70)

    # Initialise domain DB tables + seed data
    init_domain_database()

    # Build and compile the graph
    graph, saver = build_graph()

    # --- Simulate YOLOv8 detections ---
    image_path = "test.jpg"   # or your actual image

    raw_detections = detect_damage(image_path)
    damage_labels = get_damage_labels(raw_detections)

    # --- Initial State ---
    job_id = str(uuid.uuid4())
    initial_state: VehicleRepairState = {
        "job_id"             : job_id,
        "vehicle_reg"        : "MH12AB1234",
        "damage_labels"      : damage_labels,
        "priority"           : "",
        "assigned_mechanic"  : "",
        "estimated_time_hrs" : 0.0,
        "repair_plan"        : {},
        "parts_list"         : [],
        "parts_availability" : {},
        "scheduled_slot"     : "",
        "total_cost_inr"     : 0.0,
        "billing_breakdown"  : {},
        "fleet_status"       : "CREATED",
        "analytics_summary"  : {},
    }

    run_config = {"configurable": {"thread_id": job_id}}

    print(f"\n[Main] Job ID   : {job_id}")
    print(f"[Main] Vehicle  : {initial_state['vehicle_reg']}")
    print(f"[Main] Damage   : {damage_labels}\n")
    print("-" * 70)

    # Invoke the full 7-agent graph
    final_state = graph.invoke(initial_state, config=run_config)

    # =========================================================================
    # FINAL REPORT
    # =========================================================================
    print("\n" + "=" * 70)
    print("  COMPLETE REPAIR JOB REPORT")
    print("=" * 70)

    print(f"\n  📋 Job ID         : {final_state['job_id']}")
    print(f"  🚗 Vehicle        : {final_state['vehicle_reg']}")
    print(f"  🔴 Priority       : {final_state['priority']}")
    print(f"  👷 Mechanic       : {final_state['assigned_mechanic']}")
    print(f"  ⏱  Est. Time      : {final_state['estimated_time_hrs']} hrs")
    print(f"  📅 Scheduled At   : {final_state['scheduled_slot']}")

    print(f"\n  🔧 DIAGNOSIS:")
    print(f"     {final_state['repair_plan'].get('diagnosis', 'N/A')}")

    print(f"\n  📝 REPAIR STEPS:")
    for step in final_state["repair_plan"].get("steps", []):
        print(f"     {step['step_number']}. {step['action']}")
        print(f"        Tool: {step['tool_needed']}  |  Time: {step['time_estimate_mins']} min")

    print(f"\n  ⚠  SAFETY WARNING:")
    print(f"     {final_state['repair_plan'].get('safety_warning', 'N/A')}")

    print(f"\n  🔩 PARTS & AVAILABILITY:")
    for part_name, status in final_state["parts_availability"].items():
        print(f"     • {part_name:35s} → {status}")

    print(f"\n  💰 BILLING BREAKDOWN:")
    bd = final_state["billing_breakdown"]
    print(f"     Labour  : ₹{bd.get('labour_cost_inr', 0):>8,.0f}")
    print(f"     Parts   : ₹{bd.get('parts_cost_inr', 0):>8,.0f}")
    print(f"     GST 18% : ₹{bd.get('tax_inr', 0):>8,.0f}")
    print(f"     ─────────────────────")
    print(f"     TOTAL   : ₹{bd.get('total_cost_inr', 0):>8,.0f}")
    print(f"     Note    : {bd.get('note', '')}")

    print(f"\n  🚘 FLEET STATUS   : {final_state['fleet_status']}")

    print(f"\n  📊 ANALYTICS INSIGHT:")
    print(f"     {final_state['analytics_summary'].get('trend_insight', 'N/A')}")

    print("\n" + "=" * 70)
    print("  All data persisted to:", DB_PATH)
    print("=" * 70)

def run_system(image_path=None):
    """
    Entry point for the Vehicle Repair System diagnostic pipeline.
    Runs the full 7-agent LangGraph pipeline on a vehicle image.
    The RAG chatbot is independent and handled separately in app.py.
    """
    # Ensure DB schema is up-to-date (safe to call repeatedly — idempotent)
    init_domain_database()
    graph, _ = build_graph()
    
    # PHASE 1: NEW DIAGNOSTIC RUN
    if image_path:
        detections = detect_damage(image_path)
        if len(detections) == 0:
            return "No damage detected. Please upload a clearer image."

        damage_labels = get_damage_labels(detections)
        new_job_id = str(uuid.uuid4())
        
        initial_state = {
            "job_id": new_job_id,
            "vehicle_reg": "MH12AB1234",
            "damage_labels": damage_labels,
            "priority": "",
            "assigned_mechanic": "",
            "estimated_time_hrs": 0.0,
            "repair_plan": {},
            "parts_list": [],
            "parts_availability": {},
            "scheduled_slot": "",
            "total_cost_inr": 0.0,
            "billing_breakdown": {},
            "fleet_status": "CREATED",
            "analytics_summary": {},
        }
        
        run_config = {"configurable": {"thread_id": new_job_id}}
        final_result = graph.invoke(initial_state, config=run_config)
        return final_result

