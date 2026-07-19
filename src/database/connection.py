"""MongoDB connection management."""
import os
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.database import Database
import yaml

# Load environment variables
load_dotenv()


def get_database(config_path: str = "config/scraper_config.yaml") -> Database:
    """Get MongoDB database connection.
    
    Prioritizes environment variables (MONGO_HOST, MONGO_PORT, etc.)
    over configuration file values.
    """
    
    with open(config_path, 'r') as f:
        config = yaml.safe_load(f)
    
    mongo_config = config['mongodb']
    
    # Get connection details with env var fallback
    host = os.getenv("MONGO_HOST", mongo_config.get('host', 'localhost'))
    port = int(os.getenv("MONGO_PORT", mongo_config.get('port', 27017)))
    username = os.getenv("MONGO_USER")
    password = os.getenv("MONGO_PASSWORD")
    db_name = os.getenv("MONGO_DB_NAME", mongo_config.get('database', 'ctf_writeups'))
    
    # Build client args
    client_args = {
        "host": host,
        "port": port
    }
    
    if username and password:
        client_args["username"] = username
        client_args["password"] = password
    
    client = MongoClient(**client_args)
    
    db = client[db_name]
    
    return db


def get_collection(db: Database, collection_name: str = None):
    """Get specific collection."""
    
    if collection_name is None:
        with open("config/scraper_config.yaml", 'r') as f:
            config = yaml.safe_load(f)
        collection_name = config['mongodb']['collection']
    
    return db[collection_name]
