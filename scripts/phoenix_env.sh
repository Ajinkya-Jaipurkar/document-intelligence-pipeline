#!/bin/sh
# Create .env.phoenix with random local keys, so the API may send traces to Phoenix.
# Git ignores the file. Run once: sh scripts/phoenix_env.sh
set -eu
cd "$(dirname "$0")/.."
[ -e .env.phoenix ] && { echo ".env.phoenix already exists"; exit 0; }
random() { python3 -c "import secrets; print('a1' + secrets.token_hex(32))"; }
key=$(random)
umask 077
cat > .env.phoenix <<EOF
PHOENIX_SECRET=$(random)
PHOENIX_ADMIN_SECRET=$key
PHOENIX_API_KEY=$key
EOF
echo "Created .env.phoenix"
