# 校车系统部署

**一个 Pod、两个业务容器、三个 systemd 用户服务**。FastAPI 同时提供编译好的 Flutter 网页和 `/api/` 接口，PostgreSQL 17 保管业务数据。日常整组重启只需一条命令。

```sh
systemctl --user restart bus-flutter-pod.service
```

| 服务 | Podman 对象 | 职责 |
| --- | --- | --- |
| `bus-flutter-pod.service` | `bus-flutter` Pod | 统一启停应用与数据库，发布宿主机回环端口 18080 |
| `bus-api.service` | `bus-api` 容器 | 同一应用镜像提供网页、静态资源和 API，监听 Pod 内的 8000 |
| `bus-db.service` | `bus-db` 容器 | PostgreSQL 在 Pod 内监听 5432，业务数据写入持久卷 |

Podman 列表里还可能显示一个 infra 容器，它负责共享命名空间。项目已有的域名入口可继续提供 HTTPS。

## 开发机打包

在仓库根目录构建一次。生成的 `build/bus-flutter-deploy.tar.gz` 包含编译好的 Web、服务端、建表 SQL、Quadlet、安装脚本和本文。服务器直接使用包内的 Web 产物。

```sh
PUB_HOSTED_URL=https://pub.flutter-io.cn flutter pub get
flutter build web --release --base-href / --dart-define=APP_MODE=admin
sh tools/package_deploy.sh
```

## 服务器首次安装和后续更新

在有 systemd 用户服务、cgroup v2、Podman 5.4+ 和 curl 的 Linux 服务器上，以**同一个普通部署账号**执行。在 Debian 精简系统上应安装 Podman 的推荐依赖（含 catatonit），并确保系统启动时能到达 network-online.target。构建需要访问镜像仓库和 Python 包源。升级同样是上传新包、解压、运行安装脚本。

```sh
mkdir -p ~/bus-flutter-release
tar -xzf bus-flutter-deploy.tar.gz -C ~/bus-flutter-release
sh ~/bus-flutter-release/deploy/install.sh
```

安装脚本在服务器上构建应用镜像，安装三个 Quadlet 单元，开启该用户的 linger，重启 Pod，检查网页和数据库健康接口。首次安装会为新库生成随机密码。再次执行时，沿用已有环境文件、数据库卷以及已安装数据库单元中的自定义数据挂载。如果管理员限制了 linger，请管理员执行一次 `sudo loginctl enable-linger 部署用户名`，再运行安装。[安装脚本](../deploy/install.sh) · [Pod 定义](../deploy/quadlet/bus-flutter.pod)

## 首次接入或从原部署升级

- **数据库和凭据**。默认卷名为 `bus-flutter-postgres`，挂载到 `/var/lib/postgresql/data`。升级前可以用 `podman inspect bus-db --format '{{json .Mounts}}'` 核对原库的挂载。已有单独管理的外部卷或绑定目录，可先将解压包中 `deploy/quadlet/bus-db.container` 的 `Volume=` 设为原挂载。安装时沿用原部署用户和原数据库凭据。
- **配置位置**。`~/.config/bus-flutter/db.env` 保存数据库名、用户名和密码，两容器读取同一份。已有 `api.env` 中的 `DATABASE_URL` 继续优先生效，单 Pod 部署应指向 `127.0.0.1:5432`。`DEMO_PASSWORD`、`DEEPSEEK_API_KEY` 和 `DEEPSEEK_MODEL` 放在 `api.env`。修改后重启 Pod 即可。已有数据库的密码须与库中角色密码一致。
- **网页入口**。本机打开 `http://127.0.0.1:18080/`，同地址的 `/api/health` 应返回 `{"status":"ok"}`。若已有宿主机 Caddy，将旧的静态目录和 API 分流替换为整站反代到 `127.0.0.1:18080`，保留原域名和证书配置并重载 Caddy。之后发布网页只需更新应用镜像。外层代理在其他机器或容器内时，需使用其可达的地址与相应端口映射。[域名入口示例](../deploy/Caddyfile)

## 开机恢复与数据核对

`loginctl show-user "$(id -un)" -p Linger` 应显示 `Linger=yes`。服务器启动后，用户管理器会通过 `default.target` 拉起 Pod 及两个容器。网页随本地镜像恢复，原 PostgreSQL 卷保留预约、方案和轨迹。可先创建一条预约并记录编号，整组重启或服务器正常重启后，再用同一账号核对该预约。日常更新保留命名卷。[Quadlet 启动规则](https://docs.podman.io/en/latest/markdown/podman-systemd.unit.5.html)

```sh
systemctl --user is-active bus-flutter-pod.service bus-api.service bus-db.service
curl -fsS http://127.0.0.1:18080/api/health
journalctl --user -u bus-db -u bus-api -b --no-pager -n 80
```

需要在磁盘损坏后恢复时，另存一份库外备份。以下命令生成可交给 `pg_restore` 的逻辑备份，将文件复制到其他磁盘或主机即可留存。

```sh
podman exec bus-db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "schoolbus-$(date +%F-%H%M%S).dump"
```

## Android 和演示账号

`flutter build apk --release` 生成演示 APK，使用项目的 debug 签名。登录页填写可访问的站点地址，或用 `--dart-define=API_BASE_URL=https://bus.example.com` 预填地址。

| 角色 | 姓名 | 手机号 |
| --- | --- | --- |
| 乘客 | 张同学 | `13800000001` |
| 司机 | 王师傅 | `13800000002` |
| 管理员 | 李管理员 | `13800000003` |
| 司机 | 赵师傅 | `13800000004` |

默认演示密码为 `123456`。车次过期后，可运行 `podman exec bus-api python db.py` 追加一批新车次。
