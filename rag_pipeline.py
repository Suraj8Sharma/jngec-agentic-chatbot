from __future__ import annotations

import os
import re
import sys
from functools import lru_cache
from typing import TypedDict

from dotenv import load_dotenv
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_pinecone import PineconeVectorStore
from langgraph.graph import END, START, StateGraph

try:
    from langchain_google_genai import ChatGoogleGenerativeAI
except ImportError:
    ChatGoogleGenerativeAI = None


load_dotenv(dotenv_path=".env")

EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
PINECONE_INDEX = os.getenv("PINECONE_INDEX", "jngec-knowledge-agent")
RETRIEVER_K = int(os.getenv("RETRIEVER_K", "4"))
RETRIEVER_FETCH_K = int(os.getenv("RETRIEVER_FETCH_K", "12"))


class RAGState(TypedDict, total=False):
    query: str
    documents: list[Document]
    answer: str
    sources: list[str]


def _require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


@lru_cache(maxsize=1)
def get_embeddings() -> HuggingFaceEmbeddings:
    return HuggingFaceEmbeddings(model=EMBEDDING_MODEL)


@lru_cache(maxsize=1)
def get_vector_store() -> PineconeVectorStore:
    return PineconeVectorStore.from_existing_index(
        index_name=_require_env("PINECONE_INDEX") or PINECONE_INDEX,
        embedding=get_embeddings(),
    )


def get_retriever(k: int = RETRIEVER_K):
    return get_vector_store().as_retriever(search_kwargs={"k": k})


def _query_tokens(text: str) -> list[str]:
    return [token for token in re.findall(r"[a-z0-9]+", text.lower()) if len(token) > 1]


def _score_document(query: str, doc: Document) -> tuple[int, int]:
    query_lower = query.lower()
    query_tokens = set(_query_tokens(query))
    metadata_text = " ".join([
        str(doc.metadata.get("label", "")),
        str(doc.metadata.get("content_type", "")),
        str(doc.metadata.get("filename", "")),
        str(doc.metadata.get("link_text", "")),
        str(doc.metadata.get("source_url", "")),
    ]).lower()
    content = doc.page_content.lower()
    combined = f"{metadata_text}\n{content}"

    score = 0
    score += sum(1 for token in query_tokens if token in combined)

    fee_query = any(term in query_lower for term in ["fee", "amount", "how much", "boys", "girls", "semester"])
    if fee_query:
        if doc.metadata.get("content_type") == "pdf":
            score += 8
        if any(term in combined for term in ["fee notice", "fee structure", "amount", "for boys", "for girls"]):
            score += 10
        if any(term in metadata_text for term in ["fee", "semester"]):
            score += 8
        if re.search(r"\b\d{1,2},\d{3}\b", doc.page_content):
            score += 10
        if doc.metadata.get("label") == "nirf":
            score -= 20
        if "reimbursement" in combined:
            score -= 8

    return score, len(doc.page_content)


def _rerank_documents(query: str, documents: list[Document], keep: int = RETRIEVER_K) -> list[Document]:
    ranked = sorted(
        documents,
        key=lambda doc: _score_document(query, doc),
        reverse=True,
    )
    return ranked[:keep]


def retriever_node(state: RAGState) -> RAGState:
    query = state.get("query", "").strip()
    if not query:
        raise ValueError("Retriever node expected a non-empty 'query' in state.")

    candidates = get_retriever(k=RETRIEVER_FETCH_K).invoke(query)
    documents = _rerank_documents(query, candidates, keep=RETRIEVER_K)
    return {"documents": documents}


def get_gemini_model(model_name: str | None = None):
    _require_env("GEMINI_API_KEY")
    if ChatGoogleGenerativeAI is None:
        raise RuntimeError(
            "langchain_google_genai is not installed. Install it before adding a Gemini generator node."
        )

    return ChatGoogleGenerativeAI(
        model=model_name or os.getenv("GEMINI_MODEL", "models/gemini-2.5-flash"),
        google_api_key=os.getenv("GEMINI_API_KEY"),
    )


def _format_documents_for_prompt(documents: list[Document]) -> str:
    sections = []
    for index, doc in enumerate(documents, start=1):
        source_url = doc.metadata.get("source_url", "unknown")
        label = doc.metadata.get("label", "unknown")
        content = doc.page_content.strip()
        sections.append(
            f"[Document {index}]\n"
            f"Label: {label}\n"
            f"Source: {source_url}\n"
            f"Content:\n{content}"
        )
    return "\n\n".join(sections)


def _collect_sources(documents: list[Document], query: str = "", limit: int = 3) -> list[str]:
    seen = set()
    sources = []
    fee_query = any(term in query.lower() for term in ["fee", "amount", "how much", "boys", "girls", "semester"])
    for doc in documents:
        if fee_query and doc.metadata.get("label") == "nirf":
            continue
        source_url = doc.metadata.get("source_url")
        if source_url and source_url not in seen:
            seen.add(source_url)
            sources.append(source_url)
        if len(sources) >= limit:
            break
    return sources


def generator_node(state: RAGState) -> RAGState:
    query = state.get("query", "").strip()
    documents = state.get("documents", [])
    if not query:
        raise ValueError("Generator node expected a non-empty 'query' in state.")
    if not documents:
        return {
            "answer": "I could not find relevant JNGEC documents for that question.",
            "sources": [],
        }

    prompt = (
        "You are a helpful JNGEC college assistant.\n"
        "Answer the user's question using only the retrieved context.\n"
        "If the answer is not fully supported by the context, say what is missing.\n"
        "Keep the answer concise and factual.\n"
        "The context may include OCR-extracted PDF tables, so read rows, columns, and nearby numbers carefully.\n"
        "If the user asks for a fee amount, prioritize fee notices and PDF table entries over generic overview pages.\n"
        "If an exact amount appears in the context, state it explicitly.\n"
        "Do not add a separate sources section in the answer.\n\n"
        f"User question:\n{query}\n\n"
        f"Retrieved context:\n{_format_documents_for_prompt(documents)}"
    )
    response = get_gemini_model().invoke(prompt)
    sources = _collect_sources(documents, query=query)
    return {
        "answer": response.content if isinstance(response.content, str) else str(response.content),
        "sources": sources,
    }


def build_retrieval_graph():
    graph = StateGraph(RAGState)
    graph.add_node("retrieve", retriever_node)
    graph.add_edge(START, "retrieve")
    graph.add_edge("retrieve", END)
    return graph.compile()


def build_rag_graph():
    graph = StateGraph(RAGState)
    graph.add_node("retrieve", retriever_node)
    graph.add_node("generate", generator_node)
    graph.add_edge(START, "retrieve")
    graph.add_edge("retrieve", "generate")
    graph.add_edge("generate", END)
    return graph.compile()


def run_sample_query(query: str) -> RAGState:
    return build_retrieval_graph().invoke({"query": query})


def run_rag_query(query: str) -> RAGState:
    return build_rag_graph().invoke({"query": query})


def _print_result(result: RAGState) -> None:
    documents = result.get("documents", [])
    print(f"Retrieved {len(documents)} document(s).")
    for index, doc in enumerate(documents, start=1):
        source_url = doc.metadata.get("source_url", "unknown")
        label = doc.metadata.get("label", "unknown")
        preview = doc.page_content[:220].replace("\n", " ")
        print(f"\n[{index}] label={label}")
        print(f"source={source_url}")
        print(f"preview={preview}")


def _print_answer(result: RAGState) -> None:
    print("Answer:")
    print(result.get("answer", "No answer generated."))

    sources = result.get("sources", [])
    if sources:
        print("\nSources:")
        for source in sources:
            print(source)


if __name__ == "__main__":
    sample_query = " ".join(sys.argv[1:]).strip() or "Who is the  director of JNGEC abd what is its NIRF ranking?"
    response = run_rag_query(sample_query)
    print(f"Query: {sample_query}\n")
    _print_answer(response)
