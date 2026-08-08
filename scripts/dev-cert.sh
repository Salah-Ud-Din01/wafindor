#!/usr/bin/env bash
# Self-signed certificate for running the full stack locally with https.
# The browser will warn once, that's expected.
set -euo pipefail

cd "$(dirname "$0")/../nginx"
mkdir -p certs
# git bash on windows would otherwise turn "/CN=..." into a file path
export MSYS_NO_PATHCONV=1

openssl req -x509 -nodes -newkey rsa:2048 -days 825 \
    -keyout certs/dev.key -out certs/dev.crt \
    -subj "/CN=localhost" \
    -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"

echo "wrote nginx/certs/dev.crt and dev.key"
