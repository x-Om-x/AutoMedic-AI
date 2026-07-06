# AutoMedic AI: Autonomous Vehicle Repair System

![Status](https://img.shields.io/badge/Status-Deployment%20Ready-success) ![Python](https://img.shields.io/badge/Python-3.9%2B-blue) ![FastAPI](https://img.shields.io/badge/Backend-FastAPI-009688) ![Streamlit](https://img.shields.io/badge/Frontend-Streamlit-FF4B4B) ![LangGraph](https://img.shields.io/badge/Orchestration-LangGraph-orange) ![Ollama](https://img.shields.io/badge/LLM-Ollama%20Local-black)

**AutoMedic AI** is a fully-offline, multi-agent AI system designed to automate end-to-end vehicle repair workflows. From the moment a damaged vehicle arrives at the workshop, the system automatically detects damage via computer vision, dynamically estimates repair costs using Machine Learning, allocates mechanics, and generates factory-grounded repair guides via RAG.

---

## Table of Contents
- [Architecture Overview](#%EF%B8%8F-architecture-overview)
- [Key Features](#-key-features)
- [Under the Hood](#-under-the-hood)
- [Technology Stack](#-technology-stack)
- [Installation & Setup](#-installation--setup)
- [Repository Structure](#-repository-structure)

---

## Architecture Overview

The project uses a decoupled Client-Server architecture to prevent memory bloat and ensure high scalability. The lightweight Streamlit frontend acts purely as a UI, communicating via HTTP with the heavy FastAPI backend where all AI inference happens.

```mermaid
graph LR
    A[User / Mechanic] -->|Interacts| B[Streamlit UI]
    B -->|HTTP POST| C[FastAPI Backend]
    C --> D[YOLOv8 Vision]
    C --> E[LangGraph 7-Agent Pipeline]
    C --> F[RAG / FAISS]
    E --> G[(SQLite Database)]
    F --> H[Local Qwen Models]
```

---

## Key Features

*   **Computer Vision (YOLOv8):** Automatically scans vehicle images to detect specific damage types (e.g., dents, shattered glass, broken bumpers) with dynamic confidence thresholding.
*   **7-Agent LangGraph Pipeline:** A sophisticated autonomous workflow that handles routing, parts inventory extraction, and scheduling without human intervention.
*   **Fully Offline LLMs:** Powered entirely by local **Ollama** models (`qwen2.5:3b` & `qwen3:4b`). No API keys, no subscription fees, and 100% data privacy.
*   **Hybrid RAG Chatbot:** A responsive AI Assistant hosted on FastAPI that queries a 2,500-page factory Workshop Manual using local FAISS embeddings to give mechanics exact, grounded repair instructions via HTTP streaming.
*   **ML Cost Prediction:** Integrates a custom-trained **Gradient Boosting Regressor** (97% accuracy) to calculate hyper-accurate, dynamic billing reports based on damage severity, vehicle age, and labor—moving beyond static pricing tables.
*   **Secure Multi-User Concurrency:** Features `bcrypt` password hashing and a custom SQLite session caching system via URL parameters, guaranteeing perfect state isolation between multiple logged-in mechanics.

---

## Under the Hood

### The 7-Agent Pipeline
When damage is detected, a state dictionary flows through 7 specialized agents running on the FastAPI backend:
1.  **Service Workflow:** Assesses priority, estimates time, and assigns a mechanic.
2.  **Spare Parts:** Cross-references required OEM parts against the local SQLite inventory.
3.  **Auto-Scheduling:** Slots the vehicle into the workshop calendar.
4.  **Mechanic Assistant:** Converts damage labels into natural language and queries the RAG vector store for step-by-step factory repair guides.
5.  **Billing (Hybrid):** Calculates final invoice using the trained ML model.
6.  **Fleet Monitoring:** Updates the central operational database.
7.  **Analytics:** Logs damage trends for the admin dashboard.

### RAG Pipeline (`rag_pipeline.py`)
To avoid the immense cost and latency of passing thousands of pages through a Vision API, the system uses `pypdf` to extract structured text directly from the embedded fonts in the factory manual. The text is chunked and embedded locally using HuggingFace (`BAAI/bge-small-en-v1.5`) and saved to a FAISS index, allowing for lightning-fast semantic retrieval.

---

## Technology Stack

*   **Frontend UI:** Streamlit, HTML/CSS, Plotly
*   **Backend API:** FastAPI, Uvicorn, Python `requests`, `python-multipart`
*   **Agent Orchestration:** LangGraph, LangChain
*   **Local AI Models:** Ollama (`qwen2.5:3b`, `qwen3:4b`)
*   **Computer Vision:** Ultralytics YOLOv8, PyTorch
*   **RAG (Retrieval-Augmented Gen):** FAISS, HuggingFace (`sentence-transformers`), PyMuPDF, pypdf
*   **Machine Learning:** Scikit-Learn (Gradient Boosting), Pandas, Numpy, Joblib
*   **Database:** SQLite3
*   **Security:** Bcrypt

---

## Installation & Setup

### 1. Prerequisites
Ensure you have **Python 3.9+** and [Ollama](https://ollama.com/) installed on your machine.
Pull the required local LLMs in your terminal:
```bash
ollama run qwen2.5:3b
ollama run qwen3:4b
```

### 2. Clone the Repository
Clone this repository to your local machine:
```bash
git clone https://github.com/YOUR-USERNAME/AutoMedic-AI.git
cd AutoMedic-AI
```

### 3. Install Dependencies
Install the required Python packages:
```bash
pip install -r requirements.txt
```

### 4. Verify Pre-Trained Models
This repository comes fully equipped with the necessary pre-trained AI models. You do not need to train them yourself:
*   **YOLOv8 Weights:** Located in `damage_detector/weights/best.pt`.
*   **ML Cost Estimator:** Located in `files/cost_model/cost_model/model/repair_cost_model.joblib`. *(To re-train: run `python files/cost_model/cost_model/src/train_model.py`)*.

### 5. Initialize the RAG Vector Store
Ensure the factory manual (`Suzuki-Swift-2000-2010-workshop-manual.pdf`) is in the root directory. On the very first run, the backend will parse the PDF and build the FAISS vector database.

### 6. Run the Application
The application uses a decoupled architecture. You must run the backend API server and the frontend UI in separate terminal windows.

**Terminal 1 (Backend API Server):**
Start the FastAPI server. It will run on `http://localhost:8000`.
```bash
uvicorn api:app --reload
```

**Terminal 2 (Frontend UI):**
Start the Streamlit dashboard in a new terminal window:
```bash
streamlit run app.py
```

---

## Repository Structure

```text
├── api.py                             # FastAPI backend handling LangGraph & RAG inference
├── app.py                             # Streamlit UI frontend dashboard
├── login.py                           # Secure authentication and SQLite session cache
├── langgraph_vehicle_repair_full.py   # Core 7-agent pipeline logic
├── rag_pipeline.py                    # FAISS vector store and document embedding logic
├── vision.py                          # YOLOv8 image processing and label normalization
├── requirements.txt                   # Python dependencies (Streamlit, FastAPI, etc.)
├── vehicle_repair_system.db           # Auto-generated SQLite database
├── files/                             
│   └── cost_model/                    # Contains the trained ML Cost Estimation models & dataset
├── damage_detector/                   
│   └── weights/                       # YOLOv8 weights (best.pt) and model evaluation files
├── swift_manual_faiss_index/          # Local FAISS vector database directory
└── README.md                          # Project documentation
```

---


