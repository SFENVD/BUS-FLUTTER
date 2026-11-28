# 部署参考

`bus-flutter-pod.service` 管理单个 API 容器。Pod 将 API 的 `8000/tcp` 映射到宿主机 `127.0.0.1:18080`。[Pod Quadlet](../deploy/quadlet/bus-flutter.pod)

## API

从仓库根目录构建镜像。

```sh
podman build -f deploy/Containerfile -t localhost/bus-flutter-api:latest server/
```

部署用的 `api.env` 放在 `bus-api.container` 同目录，包含 DeepSeek Key、模型 `deepseek-flash` 和演示密码 `123456`。这个文件随本地部署配置拷贝，并由 Git 忽略。[API Quadlet](../deploy/quadlet/bus-api.container)

API 从容器内的 `/tmp/bus-flutter.json` 读取演示状态，文件首次生成时包含账号、车辆和车次。`GET /api/health` 会检查该文件能否读取。按 Quadlet 重建容器会得到一套新样例，原来的预约和调度记录随旧容器一并清空。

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

乘客预约后，管理员生成并确认调度。对应司机可以开始任务、上报模拟位置并结束任务。工作台约每 5 秒同步。车次过期后，重建 API 容器可以开始一轮新的演示。
