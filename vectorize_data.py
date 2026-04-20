import hashlib
import json
import os
from pathlib import Path
from pymongo import MongoClient
from dotenv import load_dotenv
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_pinecone import PineconeVectorStore
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_core.documents import Document

# Load environment variables
load_dotenv()

# MongoDB connection
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
client = MongoClient(MONGO_URI)
db = client["jngec_knowledge_agent"]

# Pinecone configuration
PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")
PINECONE_INDEX = os.getenv("PINECONE_INDEX", "jngec-knowledge-agent")

# Local SentenceTransformer model for embeddings
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
RAW_DATA_DIR = Path("data/raw")

def normalize_pdf_links(pdf_links):
    """Convert mixed PDF link metadata to a predictable list of dicts."""
    normalized = []
    for item in pdf_links or []:
        if isinstance(item, dict):
            normalized.append({
                "url": item.get("url", ""),
                "text": item.get("text", ""),
            })
        elif isinstance(item, str):
            normalized.append({
                "url": item,
                "text": "",
            })
    return normalized


def build_pdf_lookup(pdf_links):
    """Map PDF URL to its human-readable link text."""
    return {
        item["url"]: item.get("text", "")
        for item in normalize_pdf_links(pdf_links)
        if item.get("url")
    }


def extract_items_from_record(doc):
    """Convert a scraped record into page and PDF search items."""
    data = []
    common_metadata = {
        "source_url": doc.get("source_url", ""),
        "label": doc.get("label", ""),
        "scraped_at": doc.get("scraped_at", ""),
        "pdf_links": normalize_pdf_links(doc.get("pdf_links", [])),
    }
    pdf_lookup = build_pdf_lookup(common_metadata["pdf_links"])

    page_text = doc.get("text", "")
    if page_text:
        data.append({
            "text": page_text,
            "metadata": {
                **common_metadata,
                "content_type": "page",
            },
        })

    for pdf in doc.get("pdf_texts", []) or []:
        pdf_text = pdf.get("text", "")
        pdf_url = pdf.get("url", "")
        if not pdf_text:
            continue

        data.append({
            "text": pdf_text,
            "metadata": {
                **common_metadata,
                "content_type": "pdf",
                "source_url": pdf_url or common_metadata["source_url"],
                "parent_source_url": common_metadata["source_url"],
                "filename": pdf.get("filename", ""),
                "link_text": pdf.get("link_text") or pdf_lookup.get(pdf_url, ""),
            },
        })
    return data


def load_data_from_mongo():
    """Load page and PDF documents from MongoDB collections."""
    data = []
    for collection_name in db.list_collection_names():
        collection = db[collection_name]
        for doc in collection.find():
            data.extend(extract_items_from_record(doc))
    return data


def load_data_from_raw_files(raw_dir=RAW_DATA_DIR):
    """Load page and PDF documents directly from scraped JSON files."""
    data = []
    for path in sorted(Path(raw_dir).glob("*.json")):
        with open(path, "r", encoding="utf-8") as handle:
            data.extend(extract_items_from_record(json.load(handle)))
    return data


def load_data():
    """Load records from Mongo when available, otherwise fall back to raw JSON files."""
    try:
        data = load_data_from_mongo()
        print("Loaded source records from MongoDB.")
        return data
    except Exception as exc:
        print(f"MongoDB unavailable ({exc}). Falling back to local raw JSON files.")
        return load_data_from_raw_files()


def chunk_text_with_metadata(data):
    """Chunk text using RecursiveCharacterTextSplitter and prepend metadata headers."""
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1200,
        chunk_overlap=250,
        separators=["\n\n", "\n", " ", ""]
    )

    chunks = []
    for item in data:
        text = item["text"]
        metadata = item["metadata"]

        content_type = metadata.get("content_type", "page").upper()
        link_text = metadata.get("link_text", "")
        filename = metadata.get("filename", "")

        header_parts = [
            f"Type: {content_type}",
            f"Label: {metadata['label']}",
            f"Source: {metadata['source_url']}",
        ]
        if metadata.get("parent_source_url"):
            header_parts.append(f"Parent Page: {metadata['parent_source_url']}")
        if link_text:
            header_parts.append(f"Link Text: {link_text}")
        if filename:
            header_parts.append(f"Filename: {filename}")

        header = " | ".join(header_parts)
        full_text = f"{header}\n\n{text}"

        doc_chunks = text_splitter.split_text(full_text)

        for chunk in doc_chunks:
            chunks.append({
                "chunk": chunk,
                "metadata": metadata
            })

    return chunks


def build_documents(chunks):
    """Create LangChain documents and stable ids for Pinecone upserts."""
    docs = []
    ids = []
    for chunk_index, chunk in enumerate(chunks):
        metadata = chunk["metadata"].copy()
        pdf_links = metadata.get("pdf_links", [])
        metadata["pdf_links"] = [link.get("url", "") for link in normalize_pdf_links(pdf_links)]
        metadata["chunk_index"] = chunk_index

        doc = Document(page_content=chunk["chunk"], metadata=metadata)
        doc_id_seed = "|".join([
            metadata.get("label", ""),
            metadata.get("content_type", ""),
            metadata.get("source_url", ""),
            metadata.get("filename", ""),
            str(chunk_index),
        ])
        doc_id = hashlib.sha256(doc_id_seed.encode("utf-8")).hexdigest()[:32]
        docs.append(doc)
        ids.append(doc_id)
    return docs, ids

if __name__ == "__main__":
    data = load_data()
    print(f"Loaded {len(data)} source documents.")
    
    # Chunk the data
    chunks = chunk_text_with_metadata(data)
    print(f"Created {len(chunks)} chunks.")
    
    docs, doc_ids = build_documents(chunks)
    print(f"Created {len(docs)} documents.")
    
    # Set up embeddings and vector store
    embeddings = HuggingFaceEmbeddings(model=MODEL_NAME)
    
    # Set environment variables for Pinecone
    os.environ["PINECONE_API_KEY"] = PINECONE_API_KEY
    pinecone_env = os.getenv("PINECONE_ENV")
    if pinecone_env:
        os.environ["PINECONE_ENV"] = pinecone_env
    
    # Upsert into the existing index using stable ids so refreshes replace old chunks.
    vectorstore = PineconeVectorStore.from_existing_index(
        index_name=PINECONE_INDEX,
        embedding=embeddings,
    )
    vectorstore.add_documents(documents=docs, ids=doc_ids)
    
    print(f"Successfully added {len(docs)} documents to Pinecone index '{PINECONE_INDEX}'.")
