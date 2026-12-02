#!/bin/sh
set -eu
cd "$(dirname "$0")/.."

config_dir="$HOME/.config/bus-flutter"
units_dir="${XDG_CONFIG_HOME:-$HOME/.config}/containers/systemd"
install -d -m 700 "$config_dir"
install -d "$units_dir"
if [ ! -e "$config_dir/db.env" ]; then
    if podman volume exists bus-flutter-postgres || podman container exists bus-db; then
        echo "检测到旧数据库。请先将其原有连接配置恢复到 $config_dir/db.env，再运行安装。" >&2
        exit 1
    fi
    (
        umask 077
        db_password=$(od -An -N32 -tx1 /dev/urandom | tr -d ' \n')
        sed "s/replace-with-db-password/$db_password/" deploy/db.env.example > "$config_dir/db.env"
    )
fi
if [ ! -e "$config_dir/api.env" ]; then
    install -m 600 deploy/api.env.example "$config_dir/api.env"
fi

# 自定义挂载的旧库须沿用原数据路径；其余单元配置照常更新。
old_db_unit="$units_dir/bus-db.container"
tmp_unit=$(mktemp "$units_dir/.bus-db.XXXXXX")
trap 'rm -f "$tmp_unit"' EXIT
if [ -f "$old_db_unit" ]; then
    awk 'FNR==NR { if ($0 ~ /^Volume=.*:\/var\/lib\/postgresql\/data(:|$)/) volume=$0; next }
        /^Volume=.*:\/var\/lib\/postgresql\/data(:|$)/ && volume { print volume; next }
        { print }' "$old_db_unit" deploy/quadlet/bus-db.container > "$tmp_unit"
else
    cp deploy/quadlet/bus-db.container "$tmp_unit"
fi

loginctl enable-linger "$(id -un)"
podman build --ignorefile deploy/containerignore -f deploy/Containerfile -t localhost/bus-flutter-api:latest .
# 启动前准备好镜像，以免当前服务停在拉取阶段。
if ! podman image exists docker.io/library/postgres:17-alpine; then
    podman pull docker.io/library/postgres:17-alpine
fi
install -m 644 deploy/quadlet/bus-api.container deploy/quadlet/bus-flutter.pod "$units_dir/"
install -m 644 "$tmp_unit" "$old_db_unit"
systemctl --user daemon-reload
systemctl --user restart bus-flutter-pod.service
curl --fail --silent --show-error --retry 30 --retry-all-errors --retry-delay 1 --max-time 5 --retry-max-time 90 http://127.0.0.1:18080/api/health
echo
curl --fail --silent --show-error --output /dev/null http://127.0.0.1:18080/
systemctl --user is-active bus-flutter-pod.service bus-api.service bus-db.service
