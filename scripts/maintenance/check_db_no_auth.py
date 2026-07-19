
from pymongo import MongoClient
import os

host = "localhost"
port = 27017

# Try without auth
uri = f"mongodb://{host}:{port}/"

try:
    print("Attempting connection WITHOUT auth...")
    client = MongoClient(uri, serverSelectionTimeoutMS=2000)
    print(f"Connected to: {client.server_info()['version']}")
    print("Databases:", client.list_database_names())
    
    if "ctf_writeups" in client.list_database_names():
        db = client["ctf_writeups"]
        print(f"Collections in ctf_writeups: {db.list_collection_names()}")
        for coll in db.list_collection_names():
            print(f" - {coll}: {db[coll].count_documents({})} docs")
    else:
        print("Database 'ctf_writeups' NOT FOUND in this instance.")
        
except Exception as e:
    print(f"Error: {e}")
