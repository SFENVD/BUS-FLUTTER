# 校车管理系统

同一个 Flutter 应用提供乘客、司机和管理端。Caddy 托管 Web，并将同源 `/api/` 请求转发至业务 API。Android 在登录页填同一站点地址。预约、支付状态、派车、司机任务和信用分保存在同一套 PostgreSQL 表中。

## 用 rootless Podman 部署数据库和 API

在服务器上的部署账号内，进入包含 `server/` 和 `deploy/` 的目录，执行首次安装命令。

```sh
podman build -f deploy/Containerfile -t localhost/school-bus-api:latest server

quadlet_dir="${XDG_CONFIG_HOME:-$HOME/.config}/containers/systemd"
install -d "$quadlet_dir"
install -d -m 700 "$HOME/.config/school-bus"
install -m 644 deploy/quadlet/* "$quadlet_dir/"
install -m 600 deploy/db.env.example "$HOME/.config/school-bus/db.env"
install -m 600 deploy/api.env.example "$HOME/.config/school-bus/api.env"
```

在 `db.env` 里填写 `POSTGRES_PASSWORD`。在 `api.env` 里填 `DEEPSEEK_API_KEY`，可按需设置 `DEMO_PASSWORD` 和 `DEEPSEEK_MODEL`。保留这两个文件供后续更新使用。

```sh
systemctl --user daemon-reload
systemctl --user start bus-api.service
systemctl --user status bus-db.service bus-api.service
journalctl --user -u bus-api.service -n 50
```

API 单元会带起 PostgreSQL 17，首次启动时建表并导入演示账号、车辆和车次。数据库卷名为 `school-bus-postgres`。API 监听宿主机 `127.0.0.1:18080`。更新 API 时重新构建同一标签，然后执行 `systemctl --user restart bus-api.service`。

## 接入已有 Caddy

部署包带有 `build/web/`，可直接复制到 Caddy 的静态目录。也可在装有 Flutter 3.41.7 或兼容 SDK 的开发机重新构建。

```sh
PUB_HOSTED_URL=https://pub.flutter-io.cn flutter pub get
flutter build web --release --base-href / --dart-define=APP_MODE=admin
```

将 `build/web/` 的内容复制到现有 Caddy 可读的目录。把 [站点示例](deploy/Caddyfile) 加入现有配置，将 `bus.example.com` 和 `/srv/school-bus/web` 换成你的站点域名和静态目录，再按现有方式重载 Caddy。浏览器打开 `https://你的域名/` 进入管理端，`https://你的域名/api/health` 显示 API 和数据库连接状态。

如果 Caddy 在同一账号的 Podman 容器中，给现有 Caddy Quadlet 增加 `Network=bus.network`，保留其原有网络，反代地址使用 `bus-api:8000`。将 Web 目录挂载到 Caddy 容器的 `/srv/school-bus/web`，然后重载 Quadlet 并重启该 Caddy 服务。Caddy 采用宿主机网络时可直接使用示例中的 `127.0.0.1:18080`。

## 安装 Android 演示包

在装有 Flutter 和 Android SDK 的开发机上构建。

```sh
flutter build apk --release
adb install -r build/app/outputs/flutter-apk/app-release.apk
```

也可以把 `app-release.apk` 发到手机上打开安装。应用登录页填写 `https://你的域名`，然后选角色。构建时加 `--dart-define=API_BASE_URL=https://你的域名` 可以预填地址。发布变体使用项目现有的演示签名。

## 真机与 Web 联动演示

| 角色 | 姓名 | 默认手机号 |
| --- | --- | --- |
| 乘客 | 张同学 | `13800000001` |
| 司机 | 王师傅 | `13800000002` |
| 管理员 | 李管理员 | `13800000003` |
| 司机 | 赵师傅 | `13800000004` |

演示账号共用服务端的 `DEMO_PASSWORD`，默认 `123456`。

1. Android 切到乘客入口，选一个车次预约座位，可演示模拟支付。
2. Web 登录管理端，找到该车次的预约需求，点击 **AI 生成方案**。API 将车次 ID、发车时间、预约人数、所需座位数以及空闲车辆和司机 ID 发给 DeepSeek，默认使用 `deepseek-flash`。查看并确认待确认方案。[DeepSeek 接口文档](https://api-docs.deepseek.com/api/create-chat-completion)
3. 在 Android 切换到方案中的司机账号。任务会显示该车次和乘客名单。开始任务后可以点 **立即上报位置** 生成模拟坐标，管理端读取同一条记录。
4. 司机点 **到站完成**。管理端释放车辆，乘客重新进入后可看到预约已完成。已打开的工作台约每 5 秒刷新。

演示车次过期后，可以增加一批相对当前时间的新车次。旧的 PostgreSQL 记录会保留。

```sh
podman exec bus-api python db.py
```

## 课程报告

课程报告及历史材料见 [main.tex](main.tex)、[overleaf.zip](overleaf.zip) 和 [docs/](docs/)。以本页和 `server/` 为当前部署参考。
