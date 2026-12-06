#!/bin/bash
set -e
export DEBIAN_FRONTEND=noninteractive

apt-get update -y
apt-get install -y docker.io git curl wget vim htop ca-certificates gnupg lsb-release
usermod -aG docker ubuntu

# NVIDIA driver + container toolkit for T4
distribution=$(. /etc/os-release;echo $ID$VERSION_ID)
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg 2>/dev/null || true
curl -s -L https://nvidia.github.io/libnvidia-container/$distribution/libnvidia-container.list | \
  sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
  tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
apt-get update -y
apt-get install -y nvidia-container-toolkit
nvidia-ctk runtime configure --runtime=docker
systemctl restart docker

mkdir -p /home/ubuntu/workspace
chown ubuntu:ubuntu /home/ubuntu/workspace

# code-server on port 8080
docker run -d --name code-server --restart unless-stopped \
  -p 8080:8080 \
  -v "/home/ubuntu/workspace:/home/coder/project" \
  -u "$(id -u ubuntu):$(id -g ubuntu)" \
  codercom/code-server:latest --bind-addr 0.0.0.0:8080 --auth none > /tmp/code-server.log 2>&1 || true

echo "SETUP_DONE" > /tmp/setup-ready
