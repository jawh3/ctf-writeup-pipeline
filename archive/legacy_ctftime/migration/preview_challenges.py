import sys
import os
import re
from collections import defaultdict

# Add project root to path
sys.path.append(os.getcwd())

from src.database.connection import get_database, get_collection

def slugify(text):
    """Simple slugify for fingerprinting."""
    if not text: return "unknown"
    text = text.lower().strip()
    text = re.sub(r'[^a-z0-9]+', '-', text)
    return text.strip('-')

def main():
    db = get_database()
    col = get_collection(db) # raw_writeups
    
    print("--- Challenges Migration Preview ---")
    print("Scanning writeups to identify unique challenges...")
    
    # 1. Group by Fingerprint
    challenges = defaultdict(list)
    
    cursor = col.find({}, {"event_name": 1, "task_name": 1, "challenge_name": 1, "source_url": 1})
    
    for doc in cursor:
        event = doc.get("event_name", "Unknown Event")
        # Handle schema drift: task_name vs challenge_name
        task = doc.get("task_name") or doc.get("challenge_name") or "Unknown Task"
        
        # Create a fingerprint: event-slug/task-slug
        fingerprint = f"{slugify(event)}/{slugify(task)}"
        
        challenges[fingerprint].append({
            "_id": doc["_id"],
            "event": event,
            "task": task,
            "url": doc.get("source_url")
        })
        
    print(f"\nFound {len(challenges)} unique challenges from {col.count_documents({})} writeups.\n")
    
    # 2. Preview Grouping
    # Show cases where multiple writeups map to one challenge (Merges)
    merged_count = 0
    print("--- Sample Merges (Multiple Writeups -> One Challenge) ---")
    for fp, writeups in challenges.items():
        if len(writeups) > 1:
            merged_count += 1
            if merged_count <= 5: # Only show first 5
                print(f"\nChallenge: {fp}")
                for w in writeups:
                    print(f"  - [{w['_id']}] {w['task']} (Source: {w['url'] or 'N/A'})")
                    
    print(f"\nTotal Merged Challenges: {merged_count}")
    print(f"Total Unique Challenges to be Created: {len(challenges)}")

if __name__ == "__main__":
    main()
