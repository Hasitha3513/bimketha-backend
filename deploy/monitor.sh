#!/usr/bin/env bash
# Nonzero exit is the signal for an operator's monitoring service.
set -euo pipefail
cd "$(dirname "$0")/.."
home=${STAGE_HOME:-"$PWD/.staging"}
deploy/staging.sh status
openssl x509 -in "$home/cert.pem" -noout -checkend 604800
openssl x509 -in "$home/mail.pem" -noout -checkend 604800
manifest=$(find "$home/backups" -mindepth 2 -maxdepth 2 -path '*/20*T*Z-*/manifest' -mmin -1560 | sort | tail -1)
if [[ ! -f $manifest ]]; then
    echo "No backup within 26 hours" >&2
    exit 1
fi
(cd "$(dirname "$manifest")" && sha256sum --check manifest)
echo "HTTPS, certificate lifetime and backup integrity passed"
