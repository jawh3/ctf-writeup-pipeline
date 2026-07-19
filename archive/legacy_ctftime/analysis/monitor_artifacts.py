import sys
import os
import subprocess
sys.path.append(os.getcwd())
from src.database.connection import get_database, get_collection

def get_disk_usage(path):
    """Get size of directory in human readable format."""
    try:
        output = subprocess.check_output(['du', '-sh', path]).split()[0].decode('utf-8')
        return output
    except:
        return "0B"

def main():
    db = get_database()
    col_challenges = db["challenges"]
    
    print("=== Artifact Scan Monitor ===\n")
    
    # 1. DB Stats
    total_challenges = col_challenges.count_documents({})
    scanned = col_challenges.count_documents({"scan_status": "scanned"})
    with_artifacts = col_challenges.count_documents({"artifacts": {"$not": {"$size": 0}}})
    
    print(f"[Status]")
    print(f"Challenges: {total_challenges}")
    print(f"Scanned:    {scanned} ({(scanned/max(1,total_challenges))*100:.1f}%)")
    print(f"With Files: {with_artifacts} (Hit Rate: {(with_artifacts/max(1,scanned))*100:.1f}%)")
    
    # 2. File Stats
    artifact_root = "data/artifacts"
    if os.path.exists(artifact_root):
        size = get_disk_usage(artifact_root)
        file_count = sum([len(files) for r, d, files in os.walk(artifact_root)])
        print(f"\n[Storage]")
        print(f"Total Size:  {size}")
        print(f"Total Files: {file_count}")
    else:
        print("\n[Storage] No artifacts directory found yet.")

    # 3. Top Events
    print(f"\n[Top Events by Artifacts Found]")
    pipeline = [
        {"$match": {"artifacts": {"$not": {"$size": 0}}}},
        {"$group": {"_id": "$event", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": 5}
    ]
    results = list(col_challenges.aggregate(pipeline))
    if results:
        for res in results:
            print(f" - {res['_id']}: {res['count']} challenges with files")
    else:
        print(" - None yet.")

if __name__ == "__main__":
    main()