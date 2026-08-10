#!/usr/bin/env bash
# Prepare a fresh Ubuntu 24.04 server and start Wafindor on it.
#
#   git clone https://github.com/<you>/wafindor.git && cd wafindor
#   sudo ./scripts/setup-server.sh wafindor.example.com you@example.com
#
# - installs docker + compose plugin (official apt repo)
# - firewall: only ssh, http, https
# - creates .env with random secrets (if there isn't one)
# - gets a let's encrypt certificate
# - starts everything
#
# Safe to run again.
set -euo pipefail

DOMAIN="${1:-}"
EMAIL="${2:-}"
if [[ -z "$DOMAIN" || -z "$EMAIL" ]]; then
    echo "usage: sudo $0 <domain> <email for let's encrypt>"
    exit 1
fi
if [[ $EUID -ne 0 ]]; then
    echo "run as root (sudo)"
    exit 1
fi

cd "$(dirname "$0")/.."
REPO_DIR="$(pwd)"
DEPLOY_USER="${SUDO_USER:-root}"

log() { echo -e "\n\033[1;32m==> $*\033[0m"; }

log "Updating packages"
apt-get update -y
apt-get upgrade -y
apt-get install -y ca-certificates curl gnupg ufw openssl unattended-upgrades

if ! command -v docker >/dev/null; then
    log "Installing Docker"
    install -m 0755 -d /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
    chmod a+r /etc/apt/keyrings/docker.asc
    echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
        > /etc/apt/sources.list.d/docker.list
    apt-get update -y
    apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
    systemctl enable --now docker
fi
if [[ "$DEPLOY_USER" != "root" ]]; then
    usermod -aG docker "$DEPLOY_USER"
fi

log "Firewall"
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable

log "Automatic security updates"
dpkg-reconfigure -f noninteractive unattended-upgrades

if [[ ! -f .env ]]; then
    log "Creating .env with random secrets"
    cp .env.example .env
    sed -i "s|^DOMAIN=.*|DOMAIN=$DOMAIN|" .env
    sed -i "s|^APP_ENV=.*|APP_ENV=production|" .env
    sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$(openssl rand -hex 24)|" .env
    sed -i "s|^ADMIN_API_KEY=.*|ADMIN_API_KEY=$(openssl rand -hex 32)|" .env
    sed -i "s|^GRAFANA_ADMIN_PASSWORD=.*|GRAFANA_ADMIN_PASSWORD=$(openssl rand -hex 16)|" .env
    sed -i "s|^SSL_CERT=.*|SSL_CERT=/etc/letsencrypt/live/$DOMAIN/fullchain.pem|" .env
    sed -i "s|^SSL_KEY=.*|SSL_KEY=/etc/letsencrypt/live/$DOMAIN/privkey.pem|" .env
    # the backend port stays closed to the internet
    sed -i "s|^BACKEND_BIND=.*|BACKEND_BIND=127.0.0.1:8000|" .env
    chmod 600 .env
    chown "$DEPLOY_USER" .env
fi

log "Let's Encrypt certificate for $DOMAIN"
docker compose --profile prod run --rm -p 80:80 --entrypoint certbot certbot \
    certonly --standalone --non-interactive --agree-tos --keep-until-expiring \
    -m "$EMAIL" -d "$DOMAIN"

log "Starting Wafindor"
docker compose --profile prod up -d --build
chown -R "$DEPLOY_USER" "$REPO_DIR"

log "Done"
echo "Dashboard: https://$DOMAIN"
echo "Grafana:   https://$DOMAIN/grafana/"
echo "Admin key: grep ADMIN_API_KEY $REPO_DIR/.env"
