#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
if [ ! -s build/web/index.html ] || [ ! -s build/web/main.dart.js ]; then
    echo '请先运行 flutter build web --release --base-href / --dart-define=APP_MODE=admin' >&2
    exit 1
fi
archive=build/bus-flutter-deploy.tar.gz
tmp=$(mktemp build/bus-flutter-deploy.XXXXXX)
trap 'rm -f "$tmp"' EXIT
COPYFILE_DISABLE=1 tar -czf "$tmp" --exclude='.DS_Store' \
    build/web server/*.py server/requirements.txt server/schema.sql \
    deploy/Containerfile deploy/install.sh deploy/containerignore deploy/Caddyfile \
    deploy/quadlet/*.pod deploy/quadlet/*.container deploy/api.env.example deploy/db.env.example \
    docs/deploy.md
mv "$tmp" "$archive"
echo "$archive"
