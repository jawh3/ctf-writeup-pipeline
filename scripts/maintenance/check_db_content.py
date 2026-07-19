
from pymongo import MongoClient
import os
from dotenv import load_dotenv

load_dotenv()

user = os.getenv("MONGO_USER", "root")
password = os.getenv("MONGO_PASSWORD", "example")
host = "localhost"
port = 27017

uri = f"mongodb://{user}:{password}@{host}:{port}/?authSource=admin"

try:
    client = MongoClient(uri, serverSelectionTimeoutMS=2000)
    print(f"Connected to: {client.server_info()['version']}")
    print("Databases:", client.list_database_names())
    
    db = client["ctf_writeups"]
    print(f"Collections in ctf_writeups: {db.list_collection_names()}")
    
    for coll in db.list_collection_names():
        print(f" - {coll}: {db[coll].count_documents({})} docs")
        
except Exception as e:
    print(f"Error: {e}")
