#!/usr/bin/env bash
# Build only. This script never starts a service or publishes an image.
set -euo pipefail
cd "$(dirname "$0")/.."
frontend=${FRONTEND_DIR:-../BIMKETHA-FRONTEND}
backend_sha=$(git rev-parse HEAD)
frontend_sha=$(git -C "$frontend" rev-parse HEAD)
if [[ -n $(git status --porcelain --untracked-files=normal) || -n $(git -C "$frontend" status --porcelain --untracked-files=normal) ]]; then
    echo "Build release pairs from clean checkouts" >&2
    exit 1
fi
tag="${backend_sha:0:16}-${frontend_sha:0:16}"
for service in api web; do
    if docker image inspect "bimketha-staging-$service:$tag" >/dev/null 2>&1; then
        echo "A local image already uses $tag. Preserve it for rollback." >&2
        exit 1
    fi
done
# Archive committed inputs so ignored local files and secrets never enter the build.
git archive HEAD | docker build --label "org.opencontainers.image.revision=$backend_sha" -t "bimketha-staging-api:$tag" -
git -C "$frontend" archive HEAD | docker build --label "org.opencontainers.image.revision=$frontend_sha" -t "bimketha-staging-web:$tag" -
echo "$tag"
