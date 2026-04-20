# JNGEC Autonomous Knowledge Agent — Updated Project Spec
**Lead Developer:** Suraj Sharma  
**Last Updated:** April 2026

---

## Architecture: Agentic Corrective RAG (CRAG) Pipeline

---

## Updated Core Stack

| Component        | Technology                          |
|------------------|-------------------------------------|
| Scraping         | BeautifulSoup / Playwright / PyMuPDF |
| Staging DB       | MongoDB                             |
| Embeddings       | Hugging Face API ✅ (updated)        |
| Vector Store     | Pinecone ✅ (updated)                |
| Orchestration    | LangChain 0.3 + LangGraph           |
| LLM              | Gemini API                          |
| Backend          | FastAPI                             |
| Frontend         | Streamlit                           |
| Hosting          | College Server Room ✅ (updated)     |
| Deployment       | Embedded on JNGEC website via iframe |

---

## Changes from Original Spec

1. **Embeddings:** Google Embedding Models → **Hugging Face API**
2. **Vector Store:** ChromaDB → **Pinecone**
3. **Hosting:** AWS EC2 → **College Server Room (on-premise)**
4. **Deployment:** No cloud; app hosted locally, embedded on college website via iframe/script

---

## Pipeline Flow

```
JNGEC Website / PDFs
        ↓
[Scraper: BeautifulSoup / Playwright / PyMuPDF]
        ↓
[MongoDB — Raw staging with timestamps & source URLs]
        ↓
[Chunking: RecursiveCharacterTextSplitter + metadata headers]
        ↓
[Embeddings: Hugging Face API]
        ↓
[Pinecone — Vector Index]
        ↓
[LangGraph State Machine]
   ├── Query Router
   │     ├── Vector Search path
   │     └── General conversation path
   ├── Retriever Node (top-K from Pinecone)
   ├── Document Grader
   │     ├── Relevant → Generator Node
   │     └── Not Relevant → Query Rewriter → Retriever (retry)
   └── Generator Node (Gemini API — answers with source URL citation)
        ↓
[FastAPI Backend]
        ↓
[Streamlit Frontend]
        ↓
[Hosted on College Server Room]
        ↓
[Embedded on JNGEC Website via iframe]
```

---

## Phase Summary

### Phase 1 — Data Acquisition & ETL
- Scrape JNGEC website (HTML + PDFs)
- Tools: BeautifulSoup, Playwright, PyMuPDF
- Store in MongoDB with timestamps + source URLs

### Phase 2 — Semantic Chunking & Vectorization
- Chunk with RecursiveCharacterTextSplitter
- Retain metadata headers (e.g., "Department: CSE", "Type: Exam Schedule")
- Embed using Hugging Face API
- Index in Pinecone

### Phase 3 — LangGraph Orchestration
- Query Router → Retriever → Document Grader → Generator / Query Rewriter loop

### Phase 4 — Deployment
- FastAPI + Streamlit hosted on college server
- Embedded on JNGEC website via iframe
- Daily cron job: re-scrape → update MongoDB → upsert Pinecone vectors

---

## Definition of Done
- [ ] Answers JNGEC-specific queries without hallucination
- [ ] Every response includes a clickable source link
- [ ] Scraping pipeline runs autonomously every 24 hours
- [ ] Accessible via JNGEC website embed
