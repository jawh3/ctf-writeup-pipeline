#!/bin/bash
# Docker & Docker Compose Installation Script
# This script installs the latest OFFICIAL Docker Engine and Docker Compose (plugin) from Docker Inc.

set -e

echo "Starting Docker installation..."

# 1. Remove old or conflicting Docker installations
echo "Removing conflicting packages..."
for pkg in docker.io docker-doc docker-compose docker-compose-v2 podman-docker containerd runc; do sudo apt-get remove -y $pkg; done || true

# 2. Update system packages
echo "Updating system packages..."
sudo apt-get update
sudo apt-get upgrade -y

# 3. Install required system dependencies
echo "Installing prerequisites..."
sudo apt-get install -y ca-certificates curl gnupg lsb-release

# 4. Add Docker’s official GPG signing key
echo "Adding Docker's GPG key..."
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg

# 5. Add Docker’s official APT repository
echo "Adding Docker repository..."
echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

# 6. Install Docker Engine and Docker plugins
echo "Installing Docker Engine and Docker Compose..."
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

# 7. Enable and start Docker service
echo "Enabling Docker service..."
sudo systemctl enable docker
sudo systemctl start docker

# 8. (Optional) Run Docker without sudo
echo "Configuring Docker to run without sudo..."
if ! getent group docker > /dev/null 2>&1;
then
    sudo groupadd docker
fi
sudo usermod -aG docker $USER

echo "------------------------------------------------------------------"
echo "Docker installation complete!"
echo "Please LOG OUT and LOG BACK IN for the group changes to take effect."
echo "You can verify installation with:"
echo "  docker --version"
echo "  docker compose version"
echo "------------------------------------------------------------------"
