#!/usr/bin/env python3
"""Final data summary after cleanup."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.database.connection import get_database

db = get_database()

print("=" * 60)
print("FINAL DATA SUMMARY")
print("=" * 60)
print()

# Total writeups
total = db.pico_writeups.count_documents({})
print(f"Total writeups: {total}")

# Exclude YouTube and empty
training_ready = db.pico_writeups.count_documents({
    'exclude_from_training': {'$ne': True},
    'content_status': {'$nin': ['empty', 'short']}
})
print(f"Training-ready (good content, not YouTube): {training_ready}")

# Unique challenges covered
pipeline = [
    {'$match': {'matched_challenge_id': {'$ne': None}}},
    {'$group': {'_id': '$matched_challenge_id'}},
    {'$count': 'unique'}
]
result = list(db.pico_writeups.aggregate(pipeline))
unique = result[0]['unique'] if result else 0
print(f"Unique challenges covered: {unique} / 440 ({100*unique/440:.1f}%)")

# Unique challenges with good content
pipeline = [
    {'$match': {
        'matched_challenge_id': {'$ne': None},
        'fetched_content': {'$ne': None, '$exists': True},
        'content_status': {'$nin': ['empty', 'short']},
        'exclude_from_training': {'$ne': True}
    }},
    {'$group': {'_id': '$matched_challenge_id'}},
    {'$count': 'unique'}
]
result = list(db.pico_writeups.aggregate(pipeline))
unique_good = result[0]['unique'] if result else 0
print(f"Unique challenges with good content: {unique_good} / 440 ({100*unique_good/440:.1f}%)")

print()
print("By source:")
pipeline = [
    {'$group': {'_id': '$source', 'count': {'$sum': 1}}},
    {'$sort': {'count': -1}}
]
for doc in db.pico_writeups.aggregate(pipeline):
    source = doc['_id'] or 'discord_original'
    print(f"  {source}: {doc['count']}")

print()
print("Top 10 challenges by writeup count:")
pipeline = [
    {'$match': {'matched_challenge_name': {'$ne': None}}},
    {'$group': {'_id': '$matched_challenge_name', 'count': {'$sum': 1}}},
    {'$sort': {'count': -1}},
    {'$limit': 10}
]
for doc in db.pico_writeups.aggregate(pipeline):
    print(f"  {doc['_id']}: {doc['count']}")
