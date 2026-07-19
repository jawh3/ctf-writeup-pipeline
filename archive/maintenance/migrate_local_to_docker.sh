#!/bin/bash
set -e

# Configuration
DB_NAME="ctf_writeups"
BACKUP_DIR="./data/migration_backup"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
FINAL_BACKUP_PATH="${BACKUP_DIR}_${TIMESTAMP}"

echo "========================================================"
echo "MongoDB Local -> Docker Migration Script"
echo "========================================================"

# 1. Check if local MongoDB is running (Process Check)
if pgrep -f "mongod" > /dev/null; then
    echo "[+] Local MongoDB process found (PID: $(pgrep -f mongod | head -n 1))."
else
    echo "[-] Local MongoDB process is NOT running."
    echo "    Please start it so we can dump the data."
    exit 1
fi

# 2. Dump data from Local MongoDB
echo "[*] Step 1: Dumping data from local MongoDB..."
mkdir -p "$FINAL_BACKUP_PATH"

# FIX: Allow the docker container (user 'mongodb') to write to this folder
chmod 777 "$FINAL_BACKUP_PATH"

# Load environment variables for credentials for BOTH dump and restore
if [ -f .env ]; then
    export $(grep -v '^#' .env | xargs)
    echo "[+] Loaded credentials from .env file."
else
    echo "[-] .env file not found. Using default credentials for dump."
    MONGO_USER="root"
    MONGO_PASSWORD="example"
fi

# Run mongodump inside docker, connecting to host
docker run --rm \
    --network="host" \
    -v "$(pwd)/$FINAL_BACKUP_PATH:/backup" \
    mongo:6.0 \
    mongodump \
        --host localhost \
        --port 27017 \
        --username "$MONGO_USER" \
        --password "$MONGO_PASSWORD" \
        --authenticationDatabase admin \
        --db "$DB_NAME" \
        --out /backup

echo "[+] Data dumped successfully to $FINAL_BACKUP_PATH"

# 3. Stop Local MongoDB
echo "[*] Step 2: Stopping local MongoDB service..."

if systemctl is-active --quiet mongodb; then
    # Ubuntu standard
    sudo systemctl stop mongodb
    sudo systemctl disable mongodb
    echo "[+] Stopped 'mongodb' service."
elif systemctl is-active --quiet mongod; then
    # RedHat/Other standard
    sudo systemctl stop mongod
    sudo systemctl disable mongod
    echo "[+] Stopped 'mongod' service."
else
    # Fallback for manual starts
    echo "    Service not found. Killing process manually..."
    sudo pkill -f mongod
    echo "[+] Killed mongod process."
fi

# 4. Start Docker MongoDB
echo "[*] Step 3: Starting Docker MongoDB..."
docker compose up -d
echo "[*] Waiting 10 seconds for database to initialize..."
sleep 10

# 5. Restore data to Docker MongoDB
echo "[*] Step 4: Restoring data to Docker MongoDB..."

docker run --rm \
    --network="host" \
    -v "$(pwd)/$FINAL_BACKUP_PATH:/backup" \
    mongo:6.0 \
    mongorestore \
        --host localhost \
        --port 27017 \
        --username "$MONGO_USER" \
        --password "$MONGO_PASSWORD" \
        --authenticationDatabase admin \
        --db "$DB_NAME" \
        "/backup/$DB_NAME"

echo "========================================================"
echo "Migration Complete!"
echo "Data has been moved from local process to Docker container."
echo "Backup location: $FINAL_BACKUP_PATH"
echo "========================================================"
