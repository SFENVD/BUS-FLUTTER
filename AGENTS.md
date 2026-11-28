# 仓库工作约定

## 应用和数据

- 一个 Flutter 包包含乘客、司机、后台三种入口。`APP_MODE` 只选择初始入口。`appRouterProvider` 保持 GoRouter 实例稳定，仅响应入口或身份变化。使用 Riverpod 3 和 GoRouter 17。
- `lib/core/api/` 负责 HTTP 与登录后的 5 秒刷新。Web 使用同源 `/api/`。Android 从登录页读取服务器地址，`--dart-define=API_BASE_URL=https://bus.example.com` 可预填。
- `server/app.py` 暴露 API，`server/schema.sql` 定义 PostgreSQL 表，`server/db.py` 在首次启动时初始化演示账号和车次。预约、派车和司机任务引用同一条 `trips` 记录，`server/views.py` 输出 Dart Provider 使用的字段。
- 批次调度由服务端调用 DeepSeek。模型选车和司机，服务端校验容量、绑定、重复和在途占用，保存为待确认方案。确认时重新校验，司机完成任务时同步完结预约并释放车辆。
- 支付和定位是演示操作，结果写入 PostgreSQL。支付成功仍是待发车预约，余座由有效预约座位计算，取消扣分由服务端计算。

## 构建与部署

- Dart 约束 `^3.11.5`，锁文件使用 `https://pub.flutter-io.cn`。Web 使用 `flutter build web --release --base-href / --dart-define=APP_MODE=admin`，Android 使用 `flutter build apk --release`，演示 APK 使用 Gradle 的 debug 签名。
- `deploy/quadlet/` 放 rootless Quadlet 单元，`deploy/Containerfile` 的构建上下文是 `server/`。Caddy 托管 `build/web`，用 `handle /api/*` 原样转发给 API。宿主 Caddy 访问 `127.0.0.1:18080`，同网络容器访问 `bus-api:8000`。
- `DEEPSEEK_API_KEY` 与数据库密码从部署账号的 `~/.config/school-bus/` 环境文件注入。启动、更新和演示步骤见 [README.md](README.md)。

## Overleaf 交付

- 课程报告正文的唯一来源是根目录 `main.tex`。`README.md` 用于开发与演示，`docs/` 原样保留历史资料，`report-assets/` 存报告图片和原始证据。描述现状时以当前源码和当次验证为准。
- 改动 `main.tex`、`.latexmkrc` 或 `report-assets/` 后运行 `python3 tools/build_overleaf.py` 同步 `overleaf.zip`。归档检查要求正文自包含且每张打包图片经 `\reportfigure` 引用。
- Overleaf 选 `main.tex` 与 XeLaTeX，使用 `ctexrep` 的 Fandol 字体。本地编译用 `latexmk -xelatex -outdir=build/report main.tex`。
