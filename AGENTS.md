# 仓库工作约定

## 应用和数据

- 一个 Flutter 包包含乘客、司机、后台三种入口。`APP_MODE` 只选择初始入口。`appRouterProvider` 保持 GoRouter 实例稳定，仅响应入口或身份变化。使用 Riverpod 3 和 GoRouter 17。
- `lib/core/api/` 负责 HTTP 与登录后的 5 秒刷新。Web 使用同源 `/api/`。Android 从登录页读取服务器地址，`--dart-define=API_BASE_URL=https://bus.example.com` 可预填。
- `server/app.py` 暴露 API，`server/store.py` 在容器内的 `/tmp/bus-flutter.json` 初始化并保存演示状态。单个 Uvicorn worker 通过进程内锁串行读写。`server/views.py` 输出 Dart Provider 使用的字段。
- 批次调度由服务端调用 DeepSeek。模型选车和司机，服务端校验容量、绑定、重复和在途占用，保存为待确认方案。确认时重新校验，司机完成任务时同步完结预约并释放车辆。
- 支付和定位是演示操作。支付成功仍是待发车预约，余座由有效预约座位计算，取消扣分由服务端计算。

## 构建与部署

- Dart 约束 `^3.11.5`，锁文件使用 `https://pub.flutter-io.cn`。Web 构建参数为 `--release --base-href / --no-web-resources-cdn --dart-define=APP_MODE=admin`。Android 使用 `flutter build apk --release`，演示 APK 使用 Gradle 的 debug 签名。
- `deploy/Containerfile` 的主构建上下文是 `server/`，附加 `--build-context flutter_web=./build/web` 将前端打进镜像。FastAPI 在 API 路由后挂载 Web，Caddy 将整个站点反代到同一个端口。`api.env` 和 `bus-api.container` 同目录，重建容器会重置 JSON 演示状态。[组件配置](docs/deploy.md)

## Overleaf 交付

- `docs/main.tex` 保存课程原型基线，当前运行与部署说明见 `docs/deploy.md`。改动正文、`docs/.latexmkrc` 或 `docs/report-assets/` 后，从根目录运行 `python3 tools/build_overleaf.py` 和 `python3 tools/build_overleaf.py --check`。
- Overleaf 上传 `docs/overleaf.zip`，选择主文件 `main.tex` 和 XeLaTeX。`docs/reference/` 与部署文档独立于报告归档。
