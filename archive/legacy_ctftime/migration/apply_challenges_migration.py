import sys
import os
import re
from collections import defaultdict
from datetime import datetime

# Add project root to path
sys.path.append(os.getcwd())

from src.database.connection import get_database, get_collection

def slugify(text):
    if not text: return "unknown"
    text = text.lower().strip()
    text = re.sub(r'[^a-z0-9]+', '-', text)
    return text.strip('-')

def main():
    db = get_database()
    col_writeups = get_collection(db) # raw_writeups
    col_challenges = db["challenges"]
    
    print("--- Starting Migration to 'challenges' Collection ---")
    
    # 1. Group Writeups
    challenges_map = defaultdict(list)
    cursor = col_writeups.find({})
    
    for doc in cursor:
        event = doc.get("event_name", "Unknown Event")
        task = doc.get("task_name") or doc.get("challenge_name") or "Unknown Task"
        fingerprint = f"{slugify(event)}/{slugify(task)}"
        
        challenges_map[fingerprint].append(doc)
        
    print(f" Identified {len(challenges_map)} unique challenges.")
    
    # 2. Create Challenges and Link Writeups
    challenges_created = 0
    writeups_updated = 0
    
    for fingerprint, writeups in challenges_map.items():
        # Use the info from the first writeup as the "Canonical" challenge info
        canonical = writeups[0]
        event = canonical.get("event_name", "Unknown Event")
        task = canonical.get("task_name") or canonical.get("challenge_name") or "Unknown Task"
        category = canonical.get("category")
        
        # Create Challenge Document
        challenge_doc = {
            "name": task,
            "event": event,
            "slug": fingerprint,
            "category": category,
            "created_at": datetime.utcnow(),
            "artifacts": [] # Empty list for future artifacts
        }
        
        # Insert Challenge
        res = col_challenges.insert_one(challenge_doc)
        challenge_id = res.inserted_id
        challenges_created += 1
        
        # Update ALL linked writeups
        for w in writeups:
            col_writeups.update_one(
                {"_id": w["_id"]},
                {"$set": {"challenge_id": challenge_id}}
            )
            writeups_updated += 1
            
    print(f"\nMigration Complete.")
    print(f" - Challenges Created: {challenges_created}")
    print(f" - Writeups Linked:  {writeups_updated}")

if __name__ == "__main__":
    main()
