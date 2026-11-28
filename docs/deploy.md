# 部署参考

API 和 PostgreSQL 作为两个容器运行在同一个 `bus-flutter` Pod，由 `bus-flutter-pod.service` 管理。Pod 将 API 的 `8000/tcp` 映射到宿主机 `127.0.0.1:18080`。两个容器的环境文件位于 `~/.config/bus-flutter/`。[Pod Quadlet](../deploy/quadlet/bus-flutter.pod)

## PostgreSQL

| 项目 | 配置 |
| --- | --- |
| 镜像示例 | `docker.io/library/postgres:17-alpine` |
| 容器内端口 | `5432/tcp` |
| 数据目录 | `/var/lib/postgresql/data` |
| 容器初始化变量 | `POSTGRES_DB`、`POSTGRES_USER`、`POSTGRES_PASSWORD` |

数据默认保存在 `bus-flutter-postgres` 卷。已有数据库卷可通过 `bus-db.container` 的 `Volume=` 接入。API 启动时执行建表语句并初始化演示数据，连接角色需要在目标 schema 创建表和读写数据的权限。[建表 SQL](../server/schema.sql) · [数据库 Quadlet](../deploy/quadlet/bus-db.container) · [数据库环境示例](../deploy/db.env.example)

## API

从仓库根目录构建镜像。

```sh
podman build -f deploy/Containerfile -t localhost/bus-flutter-api:latest server/
```

| 环境变量 | 值 |
| --- | --- |
| `DATABASE_URL` | Pod 内的 PostgreSQL 连接串。用 `db.env` 中的数据库名、用户名和密码填写 `postgresql://schoolbus:PASSWORD@127.0.0.1:5432/schoolbus` |
| `DEMO_PASSWORD` | 演示账号共用密码，默认 `123456` |
| `DEEPSEEK_API_KEY` | 点击 AI 生成方案时使用 |
| `DEEPSEEK_MODEL` | 默认 `deepseek-flash` |

`GET /api/health` 会检查数据库连接。[API Quadlet](../deploy/quadlet/bus-api.container) · [API 环境示例](../deploy/api.env.example)

## Web 和 Caddy

构建产物为 `build/web/`。

```sh
PUB_HOSTED_URL=https://pub.flutter-io.cn flutter pub get
flutter build web --release --base-href / --dart-define=APP_MODE=admin
```

在现有 Caddy 站点中将静态根目录指向 Web 产物，并将 `/api/*` 原样反代给 API。宿主机 Caddy 可使用 `127.0.0.1:18080`。[Caddy 站点示例](../deploy/Caddyfile)

容器化 Caddy 可与后端共用启用了 DNS 的 Podman 网络。在 `bus-flutter.pod` 的 `[Pod]` 段设置 `Network=`，Caddy 指向 `bus-flutter:8000`。

## Android

```sh
flutter build apk --release
```

演示 APK 位于 `build/app/outputs/flutter-apk/app-release.apk`，使用项目的 debug 签名。登录页填写 Caddy 站点地址。构建选项 `--dart-define=API_BASE_URL=https://bus.example.com` 可预填地址。

## 演示账号

| 角色 | 姓名 | 手机号 |
| --- | --- | --- |
| 乘客 | 张同学 | `13800000001` |
| 司机 | 王师傅 | `13800000002` |
| 管理员 | 李管理员 | `13800000003` |
| 司机 | 赵师傅 | `13800000004` |

乘客预约后，管理员生成并确认调度。对应司机可以开始任务、上报模拟位置并结束任务。工作台约每 5 秒同步。车次过期后，可在 API 容器内运行 `python db.py`，为现有数据库追加一批新车次。
