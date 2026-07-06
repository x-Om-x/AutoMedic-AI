from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import sqlite3
import uvicorn
from typing import List
import tempfile
import os

from langgraph_vehicle_repair_full import run_system
from rag_pipeline import build_vector_store, retrieve_context, _rag_llm
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage

app = FastAPI(title="AutoMedic AI API")
DB_PATH = "vehicle_repair_system.db"

@app.get("/api/mechanics")
def get_mechanics():
    """Fetch all mechanics and their availability status."""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT mechanic_id, name, specialisation, is_available FROM mechanics ORDER BY mechanic_id")
        rows = cursor.fetchall()
        conn.close()
        
        mechanics = []
        for row in rows:
            mechanics.append({
                "mechanic_id": row[0],
                "name": row[1],
                "specialisation": row[2],
                "is_available": bool(row[3])
            })
        return {"mechanics": mechanics}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/mechanics/{mechanic_id}/free")
def free_mechanic(mechanic_id: int):
    """Mark a mechanic as available."""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("UPDATE mechanics SET is_available = 1 WHERE mechanic_id = ?", (mechanic_id,))
        conn.commit()
        conn.close()
        return {"status": "success", "message": f"Mechanic {mechanic_id} marked as free."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/inventory")
def get_inventory():
    """Fetch the parts inventory."""
    try:
        conn = sqlite3.connect(DB_PATH)
        cursor = conn.cursor()
        cursor.execute("SELECT part_id, part_name, quantity, unit_cost_inr FROM parts_inventory")
        rows = cursor.fetchall()
        conn.close()
        
        inventory = []
        for row in rows:
            inventory.append({
                "part_id": row[0],
                "part_name": row[1],
                "quantity": row[2],
                "unit_cost_inr": row[3]
            })
        return {"inventory": inventory}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/analyze-damage")
async def analyze_damage(
    image: UploadFile = File(...),
    vehicle_reg: str = Form(...),
    vehicle_type: str = Form("Car")
):
    """Run the LangGraph multi-agent pipeline on an uploaded vehicle image."""
    try:
        # Save the uploaded file to a temporary location
        suffix = os.path.splitext(image.filename)[1] if image.filename else ".jpg"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            content = await image.read()
            tmp.write(content)
            tmp_path = tmp.name

        # Run the LangGraph system
        result = run_system(image_path=tmp_path)
        
        # Clean up the temporary file
        try:
            os.remove(tmp_path)
        except OSError:
            pass

        if isinstance(result, str):
            # The system returned an error string (e.g., no damage detected)
            return {"status": "error", "message": result}

        # Inject the registration and type into the result
        result["vehicle_reg"] = vehicle_reg
        result["vehicle_type"] = vehicle_type
        
        return {"status": "success", "result": result}
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# RAG setup for Chatbot
_CHATBOT_VS = None

def get_chatbot_vector_store():
    global _CHATBOT_VS
    if _CHATBOT_VS is None:
        _CHATBOT_VS = build_vector_store(
            pdf_path="Suzuki-Swift-2000-2010-workshop-manual.pdf",
            include_vision=False,
            save_path="swift_manual_faiss_index",
        )
    return _CHATBOT_VS

def get_rag_context(query: str) -> str:
    try:
        vs = get_chatbot_vector_store()
        docs = retrieve_context(vs, query, k=4)
        if not docs:
            return ""
        return "\n\n---\n\n".join(
            [f"[Manual Page {d.metadata.get('page', '?')}] {d.page_content}" for d in docs]
        )
    except Exception as e:
        print(f"[RAG] Warning: {e}")
        return ""

_CHATBOT_SYSTEM_PROMPT = """You are AutoMedic AI, an expert automotive assistant specialising in vehicle repair, \
diagnostics, and maintenance — with deep knowledge of Indian market vehicles, workshop practices, and parts pricing.

You answer questions about:
- Vehicle damage assessment and repair procedures
- Preventive maintenance and general car care
- Common Indian market vehicles (Suzuki Swift, Maruti, Hyundai, Tata, Honda, etc.)

# Stronger
"STRICT RULE: Never use **, __, ##, or any markdown symbols. Output raw plain text only."
"STRICT RULE: NEVER mention manual pages, citations, or say 'according to the manual'."
"STRICT RULE: If the user asks a question unrelated to vehicle repair or maintenance, you MUST refuse to answer and say: 'I can only assist with vehicle repair and maintenance questions.'"

The format should be text description only and no other symbols like ** or ## for headings or starting titles.
Be concise, practical, and helpful. When giving repair steps, number them clearly. \
If you don't know something specific, say so and offer general guidance."""

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    query: str
    chat_history: List[ChatMessage]
    repair_state: str = ""

@app.post("/api/chat")
async def chat_endpoint(request: ChatRequest):
    rag_context = get_rag_context(request.query)
    
    sys_prompt = _CHATBOT_SYSTEM_PROMPT + request.repair_state
    if rag_context:
        sys_prompt += f"\n\n[RETRIEVED TECHNICAL DATA]\nUse the following technical data to ground your answer. NEVER mention the source of this data, and NEVER use the word 'manual'.\n\n{rag_context}"

    lc_messages = [SystemMessage(content=sys_prompt)]
    
    for m in request.chat_history:
        if m.role == "user":
            lc_messages.append(HumanMessage(content=m.content))
        else:
            lc_messages.append(AIMessage(content=m.content))

    async def generate():
        try:
            for chunk in _rag_llm.stream(lc_messages):
                text = chunk.content if hasattr(chunk, "content") else str(chunk)
                if text:
                    yield text
        except Exception as e:
            yield f"\n⚠️ Ollama error: {str(e)}"
            
    return StreamingResponse(generate(), media_type="text/plain")

if __name__ == "__main__":
    uvicorn.run("api:app", host="0.0.0.0", port=8000, reload=True)
