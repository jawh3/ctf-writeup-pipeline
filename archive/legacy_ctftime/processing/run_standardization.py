#!/usr/bin/env python3
"""Run LLM-based standardization pipeline on writeups."""
import sys
import os
sys.path.append(os.getcwd())

import time
from src.database.connection import get_database, get_collection
from src.processing.standardizer import standardize_writeup

def run_pipeline():
    # 1. Connect to DB
    db = get_database()
    col = get_collection(db)  # Uses config default: raw_writeups
    
    print("--- Starting Continuous Standardization Pipeline ---")
    print("Press Ctrl+C to stop the worker.")
    print("\nMake sure the LLM server is running: ./llm.sh")

    while True:
        # 2. Find unprocessed documents (Batch size = 5)
        # Exclude ALL finished or skipped states
        cursor = col.find(
            {"processed_status": {"$nin": [
                "standardized", 
                "failed", 
                "failed_no_content", 
                "failed_llm", 
                "skipped_too_short", 
                "skipped_link_only", 
                "skipped_multi"
            ]}}
        ).limit(5)
        
        documents = list(cursor)
        
        if not documents:
            print("No unprocessed documents found. Sleeping for 10 seconds...")
            time.sleep(10)
            continue

        print(f"\nProcessing batch of {len(documents)} documents...")

        # 3. Process the batch
        for doc in documents:
            challenge_name = doc.get("challenge_name", "Unknown")
            print(f" -> Standardizing: {challenge_name}")
            
            try:
                # Look for the correct content keys
                content = doc.get("markdown_content") or doc.get("raw_content") or doc.get("content")
                
                if not content:
                    print(f"    [SKIP] No content found for {challenge_name}")
                    # Mark as failed so we don't retry endlessly
                    col.update_one({"_id": doc["_id"]}, {"$set": {"processed_status": "failed_no_content"}})
                    continue

                standardized_data = standardize_writeup(content)

                if standardized_data:
                    # Check the LLM's status decision
                    status = standardized_data.get("status", "success")
                    
                    if status == "success":
                        db_status = "standardized"
                        print("    [SUCCESS] Standardized and Saved.")
                    elif status == "skipped_multi":
                        db_status = "skipped_multi"
                        print("    [SKIP] Multiple writeups detected.")
                    elif status == "skipped_link_only":
                        db_status = "skipped_link_only"
                        print("    [SKIP] Link-only/Broken content detected.")
                    else:
                        db_status = "standardized" # Default fallback
                        print(f"    [SUCCESS] Saved with status: {status}")

                    # Update the document
                    col.update_one(
                        {"_id": doc["_id"]},
                        {
                            "$set": {
                                "standardized_data": standardized_data,
                                "processed_status": db_status,
                                "last_processed": time.time()
                            }
                        }
                    )
                else:
                    # LLM Failure (JSON error, etc)
                    print("    [FAIL] LLM could not extract valid JSON.")
                    col.update_one({"_id": doc["_id"]}, {"$set": {"processed_status": "failed_llm"}})

            except Exception as e:
                print(f"    [ERROR] System error: {e}")

        # Small breather between batches
        time.sleep(1)

if __name__ == "__main__":
    run_pipeline()
