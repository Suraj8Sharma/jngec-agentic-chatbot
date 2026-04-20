"""
Store JNGEC Data in MongoDB
Loads JSON files from data/raw/ and stores them in MongoDB collections.
Author: Suraj Sharma
"""

import os
import json
from pymongo import MongoClient
from datetime import datetime

# MongoDB connection
MONGO_URI = "mongodb://localhost:27017/"  # Adjust if needed
DB_NAME = "jngec_knowledge_agent"

client = MongoClient(MONGO_URI)
db = client[DB_NAME]

def store_json_in_mongo(json_path, collection_name):
    """Load JSON and insert into MongoDB collection."""
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Add metadata
    data["stored_at"] = datetime.utcnow().isoformat()
    data["source"] = "scraped"

    # Upsert by label + source_url so refreshed scraper/PDF runs replace stale copies.
    collection = db[collection_name]
    result = collection.replace_one(
        {
            "label": data.get("label"),
            "source_url": data.get("source_url"),
        },
        data,
        upsert=True,
    )
    print(
        f"Stored {json_path} into {collection_name} "
        f"(matched={result.matched_count}, modified={result.modified_count}, upserted={result.upserted_id})"
    )

if __name__ == "__main__":
    RAW_DIR = "data/raw"

    # Process each JSON file
    for filename in os.listdir(RAW_DIR):
        if filename.endswith(".json"):
            json_path = os.path.join(RAW_DIR, filename)
            label = filename.replace(".json", "")
            collection_name = f"pages_{label}"  # e.g., pages_home
            print(f"Storing: {filename}")
            store_json_in_mongo(json_path, collection_name)

    print("Data storage in MongoDB complete!")
    print(f"Database: {DB_NAME}")
    print("Collections created:", [name for name in db.list_collection_names()])
