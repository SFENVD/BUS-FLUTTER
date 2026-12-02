# 校车管理系统

Flutter 乘客、司机和管理端共用 PostgreSQL。Web 和 Android 通过业务 API 访问同一套数据。

- 一个 Pod 运行两个业务容器：Web 与 API 共用应用容器，PostgreSQL 使用持久卷。安装、整组重启和开机恢复见[部署说明](docs/deploy.md)。
- 软件工程第 19 组、数据库第 11 组的报告、答辩材料和 Overleaf 包见[课程材料目录](docs/README.md)。
