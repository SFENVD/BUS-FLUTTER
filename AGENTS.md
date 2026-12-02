# 仓库工作约定

## 应用和数据

- 一个 Flutter 包包含乘客、司机、后台三种入口。`APP_MODE` 只选择初始入口。`appRouterProvider` 保持 GoRouter 实例稳定，仅响应入口或身份变化。使用 Riverpod 3 和 GoRouter 17。
- `lib/core/api/` 负责 HTTP 与登录后的 5 秒刷新。Web 使用同源 `/api/`。Android 从登录页读取服务器地址，`--dart-define=API_BASE_URL=https://bus.example.com` 可预填。
- `server/app.py` 暴露 API，`server/schema.sql` 定义 PostgreSQL 表，`server/db.py` 在首次启动时初始化演示账号和车次。预约、派车和司机任务引用同一条 `trips` 记录，`server/views.py` 输出 Dart Provider 使用的字段。
- 批次调度由服务端调用 DeepSeek。模型选车和司机，服务端校验容量、绑定、重复和在途占用，保存为待确认方案。确认时重新校验，司机完成任务时同步完结预约并释放车辆。
- 支付和定位是演示操作，结果写入 PostgreSQL。支付成功仍是待发车预约，余座由有效预约座位计算，取消扣分由服务端计算。

## 构建与部署

- Dart 约束 `^3.11.5`，锁文件使用 `https://pub.flutter-io.cn`。Web 使用 `flutter build web --release --base-href / --dart-define=APP_MODE=admin`，Android 使用 `flutter build apk --release`，演示 APK 使用 Gradle 的 debug 签名。
- 从仓库根目录构建唯一的应用镜像，内含 FastAPI 和已编译的 Flutter Web。应用与 PostgreSQL 属于同一个 `bus-flutter.pod`；宿主机回环端口 18080 映射到应用的 8000。打包入口为 `sh tools/package_deploy.sh`，服务器安装与升级入口为 `sh deploy/install.sh`。数据库使用原命名卷 `bus-flutter-postgres`。详见[部署说明](docs/deploy.md)。

## Overleaf 交付

- `docs/main.tex` 保存课程原型基线，当前运行与部署说明见 `docs/deploy.md`。改动正文、`docs/.latexmkrc` 或 `docs/report-assets/` 后，从根目录运行 `python3 tools/build_overleaf.py` 和 `python3 tools/build_overleaf.py --check`。
- Overleaf 上传 `docs/overleaf.zip`，选择主文件 `main.tex` 和 XeLaTeX。`docs/reference/` 与部署文档独立于报告归档。
