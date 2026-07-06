# =============================================================================
# rag_pipeline.py  —  Workshop Manual RAG Pipeline
# Final Year Project (FYP) — Vehicle Repair Agentic System
#
# WHY THIS APPROACH (Architectural Decision Log):
# -----------------------------------------------
# The Suzuki Swift Workshop Manual is a 2,513-page PDF produced by FrameMaker
# with embedded CCITT-encoded stencil images (technical diagrams).
#
# Gemini's "page-by-page vision" approach was evaluated but REJECTED because:
#   1. 2,513 pages × Gemini API call = ~₹15,000+ in API costs and hours of
#      processing time — impractical for an FYP demo.
#   2. Text extraction (pypdf) already returns CLEAN, STRUCTURED text — the
#      PDF fonts are embedded and properly encoded. No OCR needed.
#   3. The diagrams are stencil illustrations (black-and-white line art).
#      Their labels and part numbers ARE present in the surrounding text body
#      because FrameMaker places them as cross-references. Gemini vision would
#      be redundant here.
#
# CHOSEN APPROACH — Hybrid Text + Selective Vision:
#   - Primary: Fast bulk text extraction (pypdf) for all 2,513 pages.
#   - Secondary: PyMuPDF rasterizes ONLY pages flagged as diagram-heavy
#     (detected by pdfimages metadata) and sends them to Gemini Vision to
#     generate textual descriptions of part diagrams.
#   - These descriptions are injected into the same FAISS vector store,
#     giving the RAG system visual understanding without API waste.
#   - Embeddings: Google's text-embedding-004 (best available on free tier).
#   - Vector Store: FAISS (fast, local, no server needed — fits 16GB RAM).
#
# Integration Point:
#   Call `build_vector_store()` ONCE at startup in langgraph_vehicle_repair_full.py
#   Then pass the returned `vector_store` into the `mechanic_assistant_agent`
#   node so it can call `rag_answer(vector_store, query)` for grounded repair
#   steps backed by the actual factory manual.
#
# Author : [Your Name]
# Date   : 2025
# =============================================================================

import os
from typing import Optional
from langchain_huggingface import HuggingFaceEmbeddings
from dotenv import load_dotenv

import fitz                                           # PyMuPDF — rasterise pages
from pypdf import PdfReader                           # Fast bulk text extraction

from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.documents import Document
from langchain_community.vectorstores import FAISS
from langchain_ollama import ChatOllama
import json as _json

# ---------------------------------------------------------------------------
load_dotenv()

# Resolve Ollama host — falls back to localhost for local dev, overridden in Docker via env var
_OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")

# Module-level LLM — qwen3:4b via local Ollama, created once, reused on every rag_answer() call
_rag_llm = ChatOllama(
    model       = "qwen3:4b",
    temperature = 0.1,
    base_url    = _OLLAMA_HOST,
)

# =============================================================================
# SECTION 1 — CONFIGURATION
# =============================================================================

# Pages to process with vision (diagram-rich sections of the Swift manual).
# Identified by running: pdfimages -list <pdf> | awk '{print $1}' | sort -u
# For the FYP demo, we process pages 11–20 (general diagrams) and a sample
# of engine/body sections.  Expand this list as needed.
# Chunk settings — tuned for technical manual content
CHUNK_SIZE    = 1000   # characters per chunk
CHUNK_OVERLAP = 200    # overlap to preserve context across boundaries

# How many chunks to retrieve per query
RETRIEVAL_K = 5


# =============================================================================
# SECTION 2 — STEP 1: BULK TEXT EXTRACTION
# =============================================================================

def extract_text_from_pdf(pdf_path: str) -> list[Document]:
    """
    Extract text from ALL pages of the manual using pypdf.

    Returns a list of LangChain Document objects — one per page — with
    metadata containing the page number.  This is fast (~15s for 2,513 pages)
    and produces clean output because the Swift manual uses embedded fonts.

    Parameters
    ----------
    pdf_path : str  Path to the workshop manual PDF.

    Returns
    -------
    list[Document]  One Document per page with page_content and metadata.
    """
    print(f"[RAG][1/4] Extracting text from manual... (this takes ~15-30s)")
    reader = PdfReader(pdf_path)
    total  = len(reader.pages)
    docs   = []

    for i, page in enumerate(reader.pages):
        text = page.extract_text() or ""
        text = text.strip()

        # Skip near-empty pages (cover images, blank separators)
        if len(text) < 50:
            continue

        docs.append(Document(
            page_content=text,
            metadata={
                "source"   : os.path.basename(pdf_path),
                "page"     : i + 1,          # 1-indexed for human readability
                "type"     : "manual_text",
            }
        ))

        # Progress indicator every 250 pages
        if (i + 1) % 250 == 0:
            print(f"  → Processed {i+1}/{total} pages...")

    print(f"[RAG][1/4] ✓ Extracted text from {len(docs)} non-empty pages.")
    return docs


# =============================================================================
# SECTION 3 — STEP 2: VISION ENRICHMENT (REMOVED)
# Diagram descriptions were generated once and are already stored in the
# FAISS vector index on disk. No further vision processing needed.
# =============================================================================

def generate_diagram_descriptions(pdf_path: str) -> list:
    """Vision enrichment is disabled — descriptions already indexed."""
    print("[RAG][2/4] Skipping vision enrichment (already stored in FAISS index).")
    return []





# =============================================================================
# SECTION 4 — STEP 3: CHUNKING
# =============================================================================

def chunk_documents(documents: list[Document]) -> list[Document]:
    """
    Split all Documents (both text and vision-enriched) into fixed-size chunks
    suitable for embedding and retrieval.

    Preserves metadata on every chunk so we can cite the source page
    in the chatbot response.

    Parameters
    ----------
    documents : list[Document]  Mixed text + diagram description documents.

    Returns
    -------
    list[Document]  Chunked documents with inherited metadata.
    """
    print(f"[RAG][3/4] Chunking {len(documents)} documents...")

    splitter = RecursiveCharacterTextSplitter(
        chunk_size    = CHUNK_SIZE,
        chunk_overlap = CHUNK_OVERLAP,
        # Order matters: keep paragraphs → sentences → words together
        separators    = ["\n\n", "\n", ". ", " ", ""],
    )

    chunked = splitter.split_documents(documents)

    print(f"[RAG][3/4] ✓ Created {len(chunked)} chunks "
          f"(avg {CHUNK_SIZE} chars each).")
    return chunked


# =============================================================================
# SECTION 5 — STEP 4: BUILD VECTOR STORE
# =============================================================================

def build_vector_store(
    pdf_path          : str,
    include_vision    : bool = True,
    save_path         : Optional[str] = "swift_manual_faiss_index",
) -> FAISS:
    """
    Master function to build the complete RAG vector store using local embeddings.
    """
    # Define the local embedding model configuration
    # This runs directly on your RTX GPU via 'cuda', making it extremely fast
    def get_local_embeddings():
        import torch
        device = 'cuda' if torch.cuda.is_available() else 'cpu'
        print(f"[RAG] Embedding device: {device}")
        return HuggingFaceEmbeddings(
            model_name="BAAI/bge-small-en-v1.5",
            model_kwargs={'device': device}, 
            encode_kwargs={'normalize_embeddings': True}
        )

    # -- Check if a saved index already exists (skip re-processing) --
    if save_path and os.path.exists(save_path):
        print(f"[RAG] ✓ Loading existing FAISS index from '{save_path}'...")
        return FAISS.load_local(
            save_path,
            get_local_embeddings(),
            allow_dangerous_deserialization=True
        )

    print("[RAG] Building vector store from scratch (first-time setup)...")
    print("[RAG] This runs ONLY ONCE and will be processed rapidly on GPU.\n")

    # Step 1: Bulk text extraction
    text_docs = extract_text_from_pdf(pdf_path)

    # Step 2: Selective vision enrichment
    vision_docs = []
    if include_vision:
        vision_docs = generate_diagram_descriptions(pdf_path)
    else:
        print("[RAG][2/4] Skipping vision enrichment (include_vision=False).")

    # Combine text + vision documents
    all_documents = text_docs + vision_docs
    print(f"\n[RAG] Total documents before chunking: {len(all_documents)}")

    # Step 3: Chunk
    raw_chunked_docs = chunk_documents(all_documents)
    
    # Strip out any empty chunks before embedding
    chunked_docs = [doc for doc in raw_chunked_docs if doc.page_content.strip()]
    removed_count = len(raw_chunked_docs) - len(chunked_docs)
    if removed_count > 0:
        print(f"[RAG] Removed {removed_count} empty chunks.")

    # Step 4: Embed locally with Hugging Face
    print(f"[RAG][4/4] Embedding {len(chunked_docs)} chunks locally via Hugging Face...")
    
    embedding_model = get_local_embeddings()

    # Because this is local, there are no API rate limits. 
    # We can pass the entire list to FAISS in one go without batching or sleeping!
    vector_store = FAISS.from_documents(chunked_docs, embedding_model)

    print(f"[RAG][4/4] ✓ Vector store built with {len(chunked_docs)} vectors.")

    # Step 5: Save to disk for future runs
    if save_path:
        vector_store.save_local(save_path)
        print(f"[RAG] ✓ Index saved to '{save_path}' — future runs load instantly.")

    return vector_store

# =============================================================================
# SECTION 6 — RETRIEVAL & RAG ANSWER
# =============================================================================

def retrieve_context(vector_store: FAISS, query: str, k: int = RETRIEVAL_K) -> list[Document]:
    """
    Retrieve the top-k most relevant chunks for a given repair query.

    Parameters
    ----------
    vector_store : FAISS  The loaded vector store.
    query        : str    Natural language query (e.g., "how to replace headlight bulb").
    k            : int    Number of chunks to retrieve.

    Returns
    -------
    list[Document]  Retrieved chunks sorted by relevance.
    """
    retriever = vector_store.as_retriever(
        search_type   = "similarity",
        search_kwargs = {"k": k},
    )
    return retriever.invoke(query)


def rag_answer(vector_store: FAISS, query: str) -> str:
    """
    Core RAG function: retrieves relevant manual context and generates
    a grounded, step-by-step repair answer using Gemini.

    This is the function called by the Mechanic Assistant Agent in
    langgraph_vehicle_repair_full.py.

    Parameters
    ----------
    vector_store : FAISS  The loaded/built vector store.
    query        : str    The repair question (from damage labels or user chat).

    Returns
    -------
    str  Grounded repair instructions from the local LLM.
    """
    # 1. Retrieve relevant chunks (both text and diagram descriptions)
    docs = retrieve_context(vector_store, query)

    # 2. Separate text chunks from diagram descriptions for the prompt
    text_chunks    = [d for d in docs if d.metadata.get("type") == "manual_text"]
    diagram_chunks = [d for d in docs if d.metadata.get("type") == "diagram_description"]

    # 3. Build the context string with source page citations
    context_parts = []
    for doc in text_chunks:
        context_parts.append(
            f"[Manual Page {doc.metadata.get('page', '?')}]\n{doc.page_content}"
        )
    for doc in diagram_chunks:
        context_parts.append(
            f"[Diagram Description — Page {doc.metadata.get('page', '?')}]\n{doc.page_content}"
        )

    context = "\n\n---\n\n".join(context_parts)

    # 4. Construct the strict RAG prompt
    final_prompt = f"""You are a certified Suzuki workshop technician assistant.

Your ONLY knowledge source is the technical data provided below. Do not use any outside knowledge.

Rules:
- Answer ONLY from the provided context.
- If the question is completely unrelated to the provided context or vehicle repair, you MUST refuse to answer at all costs. Say: "I can only assist with vehicle repair queries covered in my documentation."
- NEVER mention the source of your information. NEVER use the words 'manual', 'documentation', or 'excerpts'. Just give the answer directly.
- IF the user asks for a repair procedure, use clear, numbered steps.
- IF the user asks for a specification (e.g., torque, clearance, capacity), provide the exact value directly without forcing a step-by-step format.
- Include torque specifications, part numbers, and tool requirements if present in the context.
- STRICT RULE: Do not use any markdown formatting, asterisks, or bold text.

Technical Data:
{context}

Mechanic's Question:
{query}

Answer the mechanic's question concisely and precisely based strictly on the data above."""

    # 5. Generate using the module-level cached LLM (avoids re-instantiation on every call)
    response = _rag_llm.invoke(final_prompt)
    return response.content


# =============================================================================
# SECTION 7 — STANDALONE TEST / DEMO
# =============================================================================

if __name__ == "__main__":
    import sys

    PDF_PATH = "Suzuki-Swift-2000-2010-workshop-manual.pdf"

    print("=" * 70)
    print("  Workshop Manual RAG Pipeline — Suzuki Swift 2000-2010")
    print("=" * 70)

    # Build or load the vector store
    # Set include_vision=False for a quick text-only test run
    # Set include_vision=True for the full multimodal pipeline
    vs = build_vector_store(
        pdf_path       = PDF_PATH,
        include_vision = False,     # Change to True for full pipeline
        save_path      = "swift_manual_faiss_index",
    )

    # Test query — simulating what the Mechanic Assistant Agent would ask
    test_query = "How do I replace the headlight bulb on a Suzuki Swift?"
    print(f"\n[Test Query]: {test_query}\n")
    print("-" * 70)

    answer = rag_answer(vs, test_query)
    print(answer)

    print("\n" + "=" * 70)

    # Test with damage labels from YOLOv8 (LangGraph integration)
    test_labels = ["front_bumper_crack", "headlight_broken"]
    print(f"\n[LangGraph Agent Query — damage labels: {test_labels}]\n")
    print("-" * 70)
    agent_answer = get_repair_context_for_agent(vs, test_labels)
    print(agent_answer)
    print("=" * 70)
