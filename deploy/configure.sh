#!/usr/bin/env bash
# Generate local test material once. Refuse to overwrite any existing state.
set -euo pipefail
umask 077
home=${1:?Pass a new, private state directory}
mkdir -m 700 "$home"
mkdir "$home/backups"
for name in owner runtime; do openssl rand -hex 32 > "$home/$name"; done
generate_pair() {
    openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj "/CN=$1" \
        -addext "subjectAltName=$2" -keyout "$home/$3" -out "$home/$4" 2>/dev/null
}
generate_pair localhost DNS:localhost,IP:127.0.0.1 key.pem cert.pem
generate_pair mail DNS:mail mail.key mail.pem
# Compose bind mounts individual secret files into different non-root containers.
# Only the owner can traverse the containing directory on the host.
chmod 444 "$home"/{owner,runtime,key.pem,cert.pem,mail.key,mail.pem}
