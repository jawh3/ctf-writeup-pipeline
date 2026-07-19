# MongoDB Migration Guide

This guide explains how to migrate CTF writeup data from a local MongoDB installation (systemd) to the new Docker-based setup, and how to import data from other researchers.

## 1. Local Migration (Same Machine)

If you have data in a local `mongod` service on your machine and want to move it into the Docker container, use the automated script.

### Prerequisites
- Docker and Docker Compose installed (use `scripts/install_docker.sh`).
- A `.env` file with your desired `MONGO_USER` and `MONGO_PASSWORD`.

### Steps
1. Make the script executable:
   ```bash
   chmod +x scripts/maintenance/migrate_local_to_docker.sh
   ```
2. Run the migration:
   ```bash
   ./scripts/maintenance/migrate_local_to_docker.sh
   ```

### What happens:
- **Backup:** Dumps your current local database to `data/migration_backup_<timestamp>`.
- **Stop:** Stops and disables the local `mongod` service to free up port 27017.
- **Start:** Starts the Docker MongoDB service.
- **Restore:** Restores the backup into the Docker instance with the credentials in your `.env`.

---

## 2. Importing Data from a Colleague

If a colleague has data on a different machine and you want to merge it into your Docker instance:

### Colleague's Step (Export)
The colleague should run this on their machine to create a backup:
```bash
# Using local mongodump
mongodump --db ctf_writeups --out ./ctf_backup

# OR using Docker if they don't have tools installed
docker run --rm --network="host" -v "$(pwd)/ctf_backup:/backup" mongo:6.0 mongodump --host localhost --port 27017 --db ctf_writeups --out /backup
```
They should then send you the `ctf_backup` folder.

### Your Step (Import)
1. Place the `ctf_backup` folder in your project directory.
2. Run the restore using your Docker instance:
   ```bash
   # Adjust MONGO_USER and MONGO_PASSWORD as needed
   docker run --rm \
       --network="host" \
       -v "$(pwd)/ctf_backup:/backup" \
       mongo:6.0 \
       mongorestore \
           --host localhost \
           --port 27017 \
           --username root \
           --password example \
           --authenticationDatabase admin \
           --db ctf_writeups \
           /backup/ctf_writeups
   ```

## 3. Manual Backups

To manually backup your Docker database at any time:
```bash
docker exec ctf_mongodb mongodump --username root --password example --authenticationDatabase admin --db ctf_writeups --out /data/db/backups/manual_$(date +%F)
```
The backup will be available on your host at `data/mongodb_data/backups/`.

---

## 4. Accessing via LAN

To allow other researchers on the same local network to connect to your MongoDB instance:

### 1. Find your IP Address
On the host machine running Docker, run:
```bash
hostname -I
```
Take note of the first IP address (e.g., `192.168.1.50`).

### 2. Configure Firewall (If applicable)
Ensure port 27017 is open. On Ubuntu/Debian using `ufw`:
```bash
sudo ufw allow 27017/tcp
```

### 3. Connection String
Colleagues can connect using the standard MongoDB connection string format:
```
mongodb://<MONGO_USER>:<MONGO_PASSWORD>@<YOUR_IP>:27017/?authSource=admin
```

**Example:**
If your IP is `192.168.1.50`, user is `root`, and password is `example`:
`mongodb://root:example@192.168.1.50:27017/?authSource=admin`

### 4. Update Client Configuration
For the Python client in this project, they should update their `.env` file:
```bash
MONGO_HOST=192.168.1.50
MONGO_PORT=27017
MONGO_USER=root
MONGO_PASSWORD=example
```