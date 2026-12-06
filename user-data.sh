#!/bin/bash
set -e
export DEBIAN_FRONTEND=noninteractive

# Update and install essentials
apt-get update -y
apt-get install -y docker.io git curl wget vim htop ca-certificates gnupg lsb-release

# Add Ubuntu to docker group
usermod -aG docker ubuntu

# Install NVIDIA Container Toolkit
distribution=$(. /etc/os-release;echo $ID$VERSION_ID)
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg \
  2>/dev/null || true
curl -s -L https://nvidia.github.io/libnvidia-container/$distribution/libnvidia-container.list | \
  sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
  tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
apt-get update -y
apt-get install -y nvidia-container-toolkit
nvidia-ctk runtime configure --runtime=docker
systemctl restart docker

# Create workspace
mkdir -p /home/ubuntu/workspace
chown ubuntu:ubuntu /home/ubuntu/workspace

# Start code-server (port 8080)
docker run -d --name code-server --restart unless-stopped \
  -p 8080:8080 \
  -v "/home/ubuntu/workspace:/home/coder/project" \
  -u "$(id -u ubuntu):$(id -g ubuntu)" \
  codercom/code-server:latest --bind-addr 0.0.0.0:8080 --auth none > /tmp/code-server.log 2>&1 || true

# Start vLLM with Qwythos-9B (port 8000)
docker run -d --name vllm --gpus all --restart unless-stopped \
  -p 8000:8000 \
  -v ~/.cache/huggingface:/root/.cache/huggingface \
  -e HF_TOKEN="" \
  vllm/vllm-openai:latest \
  --model empero-ai/Qwythos-9B-Claude-Mythos-5-1M \
  --dtype auto --max-model-len 1010000 --gpu-memory-utilization 0.90 \
  --trust-remote-code > /tmp/vllm.log 2>&1 || true

echo "SETUP_DONE" > /tmp/setup-ready
