#!/usr/bin/env python3
"""Quality assurance check for standardized data."""
import sys
import os
sys.path.append(os.getcwd())

import json
from src.database.connection import get_database, get_collection

def inspect_data():
    db = get_database()
    col = get_collection(db)  # Uses config default: raw_writeups
    
    # Fetch last 5 standardized docs
    cursor = col.find({"processed_status": "standardized"}).sort("last_processed", -1).limit(5)
    
    print("\n=== QUALITY ASSURANCE CHECK (Last 5 Docs) ===\n")
    
    found = False
    for doc in cursor:
        found = True
        data = doc.get('standardized_data', {})
        raw_len = len(doc.get('markdown_content') or doc.get('raw_content') or "")
        
        print(f"Challenge: {doc.get('challenge_name', 'Unknown')}")
        print(f"  - Input Length: {raw_len} chars (Approx {raw_len/4:.0f} tokens)")
        
        # Check Code Extraction
        code_blocks = data.get('extracted_code', [])
        if code_blocks:
            print(f"  - \033[92m[PASS] Found {len(code_blocks)} code snippets.\033[0m")
            print(f"    Sample: {code_blocks[0].get('description', 'N/A')} ({code_blocks[0].get('language', 'N/A')})")
        else:
            print(f"  - \033[93m[WARN] No code extracted.\033[0m")
            
        # Check Complexity Field
        print(f"  - Complexity: {data.get('complexity', 'N/A')}")
        print("-" * 40)
    
    if not found:
        print("No standardized documents found yet.")
        print("Run the standardization pipeline first:")
        print("  1. ./llm.sh  (start LLM server)")
        print("  2. ./standardize.sh  (run standardization)")

if __name__ == "__main__":
    inspect_data()
