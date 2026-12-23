# Dify 1.21.0 插件启动与恢复实验

仅限本地 Linux amd64，使用 Docker Compose v2.39.4、Go 1.24、Python 3 和 requests。使用独立 Docker daemon，固定项目名 probe。只开放 127.0.0.1:18761，未部署 Web，调试请求通过控制台 API 发起。模拟 OpenAI 接口不连接线上网关，输入只有测试字符串。

## 复现步骤

在全新的 Dify 1.21.0 源码目录下使用 docker 子目录。脚本会在该目录创建测试密钥、会话和带密码的 Compose 配置，请勿放入 Git。不要使用已有服务的目录或数据库。

```bash
# 在 fc/local 下开始
lab=$PWD
go test gate.go gate_test.go
work=$(mktemp -d)
curl -fsSL https://codeload.github.com/langgenius/dify/tar.gz/refs/tags/1.21.0 |
  tar xz -C "$work" --wildcards '*/docker/*' '*/api/services/app_generate_service.py'
cd "$work/dify-1.21.0/docker"
bash "$lab/bootstrap.sh"
python3 "$lab/race.py" 5
bash "$lab/restore.sh"
```

bootstrap 在第一次安装插件时使用官方进程，迁移数据库并初始化空工作区，上传经 SHA-256 核对的插件，绑定假模型，发布 Start → LLM → End。随后生成带启动检查的配置。race 每次删除重建插件容器并立即提交并行请求，校验业务状态、输出、独立运行 ID 和模拟模型调用总数。restore 停止实验服务，复制停机时的插件目录到新卷，切换空 Redis，禁用 pip、uv 在线安装，保留 PostgreSQL、API 私钥及应用密钥，重新验证原 API Key 和草稿执行。实验结束后用 docker compose -p probe -f restored.json down 停止实例，保留卷。未执行恢复时使用 probe.json。

## 设计边界

- gate.go 由镜像自带的 tini -g 托管。启动时只运行 /app/main，数据库迁移由初始化阶段执行。原始守护进程监听 5004，对外只应路由到 5002。
- 直接请求当前工作区的 OpenAI Compatible 模型结构接口，避免 API 层 Redis 缓存。只有成功解析目标 schema 后才放行。/readyz 就绪前返回 503。每个进程共享一个启动检查，业务请求最多等 30 秒，超时返回 503，不重放生成请求。60 秒仍无法就绪时退出。仅处理启动期，不检测运行中单个插件进程退出。
- 仅支持一个已安装 langgenius/openai_api_compatible 0.0.92 的工作区。首次安装和升级要在维护模式完成。daemon 0.6.17-local 的 /app/storage 必须整体保存，包含 cwd、plugin、plugin_packages 和 assets，保留权限和路径。不要跨 CPU 架构或 Python 版本复用虚拟环境。
- PostgreSQL 的 dify 和 dify_plugin、API 的 /app/api/storage/privkeys 及 .env 中密钥均需保留。空 Redis 只验证无在途任务的恢复，不代表生产可以清空 Redis。
- debug-inline.patch 仅适用于 1.21.0 工作流调试路径。未验证云上镜像拉取、NAS 多实例写入、FC 冻结与恢复、真实模型、Web 浏览器和全量后台功能。实例冷启动完成前的网络拒绝需由平台就绪探针处理。

## 本地结果（2026-12-23，北京时间）

原版强制重建守护进程后立即请求曾返回 400，另一次实验出现 HTTP 200 但工作流状态 failed，调用方需要检查 data.status。增加启动检查后，6 轮各 5 个请求共 30 次成功，每轮模拟模型恰好收到 5 次调用。容器启动命令返回后至每轮最后一个请求结束耗时 1.78～3.26 秒，未包含容器重建、API 冷启动或真实模型推理时间。一次插件目录拷贝中，cwd 约 96 MiB，plugin 和 plugin_packages 各约 568 KiB。

线上优先验证独立测试实例的冷启动、权限和持久卷延迟。启动期间守护进程可能在探测日志中写入 no available node，不能把探测错误计入真实批改失败率。单实例实验不覆盖多实例共享 cwd 的并发写入。
