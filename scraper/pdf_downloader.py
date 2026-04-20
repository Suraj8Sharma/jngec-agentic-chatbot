"""
PDF Downloader for JNGEC Agent
Downloads PDFs from the scraped JSON files and extracts text using PyMuPDF.
Saves PDFs to data/pdfs/ and updates JSON with extracted text.
Author: Suraj Sharma
"""

import os
import json
import requests
from datetime import datetime
import fitz  # PyMuPDF

# Directories
RAW_DIR = "data/raw"
PDF_DIR = "data/pdfs"

# Ensure directories exist
os.makedirs(PDF_DIR, exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; JNGECBot/1.0)"
}

def download_pdf(url, filename):
    """Download a PDF from URL to filename."""
    try:
        response = requests.get(url, headers=HEADERS, timeout=15, verify=False)
        if response.status_code == 200:
            with open(filename, "wb") as f:
                f.write(response.content)
            return True
    except Exception as e:
        print(f"Error downloading {url}: {e}")
    return False

def extract_text_from_pdf(filepath):
    """Extract text from PDF using PyMuPDF."""
    try:
        doc = fitz.open(filepath)
        text = ""
        for page in doc:
            text += page.get_text()
        doc.close()
        return text.strip()
    except Exception as e:
        print(f"Error extracting text from {filepath}: {e}")
        return ""

def process_json_file(json_path):
    """Process a single JSON file: download PDFs and extract text."""
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    pdf_texts = []
    for link in data.get("pdf_links", []):
        url = link["url"]
        link_text = link.get("text", "")
        # Create a safe filename
        filename = os.path.basename(url).replace("/", "_").replace("\\", "_")
        filepath = os.path.join(PDF_DIR, filename)

        if download_pdf(url, filepath):
            print(f"Downloaded: {filename}")
            pdf_text = extract_text_from_pdf(filepath)
            if pdf_text:
                pdf_texts.append({
                    "url": url,
                    "link_text": link_text,
                    "filename": filename,
                    "text": pdf_text,
                })
        else:
            print(f"Failed to download: {url}")

    # Update JSON with PDF texts
    data["pdf_texts"] = pdf_texts
    data["processed_at"] = datetime.utcnow().isoformat()

    # Save updated JSON
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4, ensure_ascii=False)

    print(f"Updated: {json_path}")

if __name__ == "__main__":
    # Process all JSON files in data/raw/
    for filename in os.listdir(RAW_DIR):
        if filename.endswith(".json"):
            json_path = os.path.join(RAW_DIR, filename)
            print(f"Processing: {filename}")
            process_json_file(json_path)

    print("PDF download and extraction complete!")
