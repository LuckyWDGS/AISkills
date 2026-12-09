# Windows Claude Desktop 与 FlClash

[scripts/claude-network](../scripts/claude-network/) 中的 ClaudeNetworkGuard 让 Windows 上的 Claude Desktop（原应用图标）及其启动的工具只经 FlClash `Claude-AI` 组的选定节点出网；节点或 FlClash 失效时连接失败，不回退直连。它是本用户 Windows 机器上已部署的实现，不是通用安装器。部署、修改和故障演练都属于本机变更，按[本机检查与授权](local-review-and-approval.md)先只读盘点、报告清单，获准后再执行。

## 本机前提

脚本按以下现场写成，任一项不同时先改脚本并重新自检，不要直接运行：

- FlClash 安装在 `E:\Apps\FlClash`（`CoreRecovery.py`、`Rollback.ps1`、`Test-Outage.ps1` 写死该路径），资料目录为 `%APPDATA%\com.follow\clash`，TUN 网卡名 `FlClash`、地址 `198.18.0.1`。
- Claude 是微软商店 MSIX 包 `AnthropicPBC.Claude_fnn82j28hfe8t`。
- 用户态 Python 取自 `python-path.txt`，文件指向的程序不存在时使用 Codex 运行时自带的 Python。

已部署的副本可能比仓库新。修改或重装前先比对 `%ProgramFiles%\ClaudeNetworkGuard` 和 `%LOCALAPPDATA%\ClaudeNetworkGuard` 中的实际文件，不要用仓库版本直接覆盖。

## 组成

| 文件 | 运行身份 | 作用 |
| --- | --- | --- |
| `FlClashGuard.js` | FlClash 订阅扩展 | 新增 `Claude-AI` 手动选择组（`REJECT` 加订阅里的加密节点，不含 `DIRECT`，禁用 UDP）和 `127.0.0.1:17891` 的 HTTP 入口 `Claude-Desktop-Local`；让 45 个 AI 域名经该组走 DoH 解析，DNS 监听默认 `127.0.0.1:1053`。同名组或 17891 已被占用时报错，不改订阅。 |
| `FlClashPolicy.py bind\|remove` | 桌面用户 | 把扩展写入 FlClash 脚本库，给每份 URL/文件订阅绑定扩展和规则：AI 域名与 Claude 包内程序的 UDP 拒绝，TCP 交给 `Claude-AI`，每条另附同条件的 `REJECT` 后备规则。另在 FlClash 数据库建触发器，新导入的订阅自动绑定，`Claude-AI` 默认选 `REJECT`。 |
| `LocalController.py enable\|remove` | 桌面用户 | 开启只监听 `127.0.0.1:9090`、随机口令保护的 FlClash 管理接口，供路由采样使用。FlClash 已有控制器地址或口令时报错退出，原设置不变。 |
| `Install.ps1 -Build <目录> -UserSid <SID>` | 管理员 | 按 `manifest.json` 的 SHA-256 把构建产物复制到 `%ProgramFiles%\ClaudeNetworkGuard`；建立防火墙组 `ClaudeNetworkGuard.Host.v1`，阻止 Claude 包内程序、包身份和 `CoworkVMServiceStore` 从物理网卡以及 TUN、回环以外的源地址出站；注册 SYSTEM 任务 `ClaudeNetworkGuard-Watch` 和 `ClaudeNetworkGuard-Guest`，最后运行 `Test-Guard.ps1`。已有部署、同名任务或防火墙组时停止。仓库里没有生成 `manifest.json` 的脚本，构建目录按现场准备。 |
| `ClaudeNetWatch.csproj`、`TrafficWatch.cs` | SYSTEM 任务 | 构建 `ClaudeNetWatch.exe`：用 ETW 跟踪 Claude 进程树的进程、DNS、TCP 和 UDP，写 `Logs\status.json` 与 `traffic-*.jsonl`。 |
| `GuestInventory.ps1` | SYSTEM 任务，每分钟 | 只收集 Windows 明确归属于 Claude/Cowork 的虚拟机网络端点，写 `guest-state.json`。 |
| `Install-UserTask.ps1` | 同一桌面用户经 UAC | 写当前用户的 Claude 策略 `egressProxyUrl=http://127.0.0.1:17891`，注册登录任务 `ClaudeNetworkGuard-Routes`。用户或机器作用域已有受管代理策略时停止，留给人工核对。 |
| `UserRuntime.ps1 -Watch` → `RouteWatch.py` | 登录任务 | 常驻主循环，约每秒一轮：经管理接口采样 FlClash 连接（`CoreLog.py` 读内核事件），每分钟重跑订阅绑定、清理 7 天前的日志并启动 `History.py`，约每 15 秒生成报告（`Report.py`），同时运行 `LocalDns.py`。管理接口不可用时每 3 秒检查一次崩溃恢复（`CoreRecovery.py`）。 |
| `LocalDns.py` | 登录任务内 | 在 `127.0.0.2:53` 只回答 AI 域名的 A 查询，转发给 FlClash 的 `127.0.0.1:1053`，只放行 `198.18.0.0/15` 虚拟地址应答。 |
| `Enable-AiDns.ps1 -Domains <列表>` | 管理员 | 确认本机 DNS 就绪且 `api.anthropic.com` 返回 FlClash 虚拟地址后，添加 NRPT 规则 `ClaudeNetworkGuard DNS v1`，把列出的域名及其子域交给 `127.0.0.2`。 |
| `CoreRecovery.py` | 登录任务内 | FlClash 异常退出、系统代理仍指向 `127.0.0.1:7890` 且普通入口无人监听时，重新打开 FlClash GUI；同一次故障只尝试一次，90 秒内不重复。 |
| `History.py`、`Report.py`、`GuestNetwork.py` | 登录任务内 | 生成 `七天联网监测.md` 和 `网络监测报告.md`；读取 WSL NAT 网段供归属判断，不启动客体。 |
| `Test-Guard.ps1` | 管理员 | 合成自检：监测能记录父子进程的 TCP/UDP，同条件的防火墙规则能拒绝直连 TCP 和 UDP 443。 |
| `Test-Outage.ps1 [-WatchRecovery]` | 管理员 | 停止 FlClash 的故障演练，见下文。 |
| `Repair-Monitor.ps1`、`Reload-FlClash.ps1`、`Remove.ps1` | 管理员 | 按校验清单更新监测组件；Claude 未运行时在当前桌面会话重启 FlClash；撤除系统部分。 |
| `Rollback.cmd` → `Rollback.ps1` | 桌面用户 | 回滚入口，见下文。 |

## 部署顺序

脚本之间的依赖决定顺序：

1. 把用户态文件放到 `%LOCALAPPDATA%\ClaudeNetworkGuard`，以桌面用户运行 `FlClashPolicy.py bind` 和 `LocalController.py enable`。
2. 管理员运行 `Install.ps1`。`Install-UserTask.ps1` 要在它建好的目录里记录策略归属，所以排在其后。
3. 同一桌面用户经 UAC 运行 `Install-UserTask.ps1`，确认 `ClaudeNetworkGuard-Routes` 在运行。
4. Claude 未运行时用 `Reload-FlClash.ps1` 重启 FlClash，让扩展生效；在「代理」页给 `Claude-AI` 选具体节点。
5. `Routes` 任务报告本机 DNS 就绪后，管理员运行 `Enable-AiDns.ps1`，域名列表与 `FlClashGuard.js` 保持一致。
6. 运行 `Test-Guard.ps1`。获得对应授权后，再从原应用图标冷启动 Claude，对照报告确认连接走选定节点；故障演练另取授权。

## 换订阅与节点选择

- URL 或文件订阅导入后自动绑定，`Claude-AI` 默认选 `REJECT`。切到该订阅后，在「代理」页给 `Claude-AI` 选具体节点。FlClash 为每份订阅分别保存选择，普通代理组照常按各自选择运行。
- 触发器只绑定未使用其他扩展脚本的 URL/文件订阅，已有个人扩展脚本的订阅不会自动绑定。纯节点提供器、自定义配置和安全模式需单独核对。FlClash 运行路径或 TUN 地址变化后重新自检。
- 只想停用 AI 访问时，在 `Claude-AI` 组选 `REJECT`。

### 节点故障时保留当前订阅

活动订阅或 `Claude-AI` 的选定节点失效、改名或被移除时，保留当前订阅，不自动切换到备用订阅或另选节点。`Claude-AI` 不含 `DIRECT`，节点不可达时 Claude 连接失败；没有有效选择时为 `REJECT`，Claude 出口不回退直连。监测在组内出现 `DIRECT` 时把选择状态记为 `direct-option-present`，按配置错误处理。

排查时只检查当前活动订阅、选定节点和生效规则，报告故障后等待用户明确指定是否切换。备用订阅里的节点选择只在用户手动切换后使用，换订阅验证也要取得对应授权。

节点不可用但 FlClash 仍在运行时，普通入口 `7890` 照常监听，崩溃恢复不会触发。

## FlClash 整体退出

预期结果：`17891` 入口关闭，AI 域名的系统 DNS 查询失败，防火墙阻止 Claude 直连；国内地址的系统路由仍走物理网卡。Windows 系统代理仍指向已失效的 `7890`，依赖它的国内程序会停顿到恢复为止。`CoreRecovery.py` 只重新打开原版 FlClash，保留现有分流设置。

`Test-Outage.ps1` 只在用户授权的停核测试中运行：Claude 必须已退出，监测心跳在 40 秒内、没有被跟踪的子进程且客体状态为 `compute-service-inactive`，否则拒绝执行。`-WatchRecovery` 观察自动恢复；脚本结束时 FlClash 仍未运行会自行重新打开。结果写入 `%ProgramFiles%\ClaudeNetworkGuard` 下的 `outage-test.json` 或 `core-recovery-test.json`。恢复用时随环境变化，一次演练的秒数不作为保证。

## 域名覆盖

Claude 相关的五组域名在 FlClash 规则、DoH 策略和 Windows NRPT 中都覆盖，含根域和子域：

| 域名范围 | 已知服务示例 |
| --- | --- |
| `claude.ai` | 网页、登录、更新、`downloads.claude.ai`、`assets.claude.ai` |
| `claude.com` | `platform.claude.com`、`releases.claude.com`、`code.claude.com` |
| `anthropic.com` | `api.anthropic.com`、`mcp-proxy.anthropic.com` |
| `claudeusercontent.com` | 工件预览、`bridge.claudeusercontent.com` |
| `claudemcpcontent.com` | MCP Apps 使用的动态小部件子域名 |

两份清单范围不同，扩充时一起核对：

- `FlClashGuard.js` 的 DoH 策略有 45 个域名，另含 OpenAI/ChatGPT、Perplexity、Grok/xAI、Gemini、AI Studio、NotebookLM、Antigravity、Mistral、Meta AI 和 Copilot。
- `FlClashPolicy.py` 的分流规则只覆盖其中 15 个域名，外加 Claude 包内程序的进程路径。其余域名的连接按订阅原有规则走。
- NRPT 覆盖传给 `Enable-AiDns.ps1 -Domains` 的列表。

Claude Desktop 的固定代理也用于它发往其他目标的受支持请求。下列共享服务不在上述域名规则内，按订阅原有规则处理，需要时单独评估：

| 共享服务 | 官方文档所列用途 |
| --- | --- |
| `hcaptcha.com` 及其子域名 | 部分浏览器登录和授权 |
| `sentry.io`、Datadog 的区域上报端点 | 可选诊断和遥测 |
| `www.google.com`、`gstatic.com`、`cdnjs.cloudflare.com`、`fonts.googleapis.com`、`cdn.jsdelivr.net` | 图标、字体和工件资源 |
| `github.com`、`objects.githubusercontent.com`、`raw.githubusercontent.com`、`pypi.org`、`files.pythonhosted.org`、`registry.npmjs.org` | 按安装和扩展方式使用的代码、依赖或发布记录 |

[Claude Desktop 代理策略](https://claude.com/docs/third-party/claude-desktop/network-proxy#pin-a-proxy-from-managed-configuration) · [Claude Desktop 出站清单](https://claude.com/docs/third-party/claude-desktop/telemetry) · [Claude Code 网络配置](https://code.claude.com/docs/en/network-config)

## 监测报告

`%LOCALAPPDATA%\ClaudeNetworkGuard\网络监测报告.md` 约每 15 秒更新，`七天联网监测.md` 汇总最近七天的采集覆盖、每日路由和按进程归属。Windows 一侧记录进程启动、系统 DNS 查询和出站端点，FlClash 一侧记录匹配到的连接和出口；短于采样间隔的流量可能只有 Windows 一侧的记录。样本只存本机，滚动保留约 7 天，不采集 HTTP 正文、对话、凭据或完整命令行。

| 报告中的值 | 含义 |
| --- | --- |
| `selected-node` | 这次 FlClash 连接链包含当前选定节点 |
| `DIRECT` | 内核对这条记录选择了直连，先核对进程和归属依据 |
| `host-interface` | Windows 把该本机源地址归到普通网卡，结合目的地址和 FlClash 记录确认是否为公网直连 |
| `flclash-tun`、`loopback` | Windows 看到的本地路径，最终出口以 FlClash 连接记录为准 |
| `compute-service-inactive` 或无法归属的客体 | 缺少可验证的 Cowork 客体流量，不能据此判定它已经安全 |

## 覆盖边界

- Cowork：宿主服务有程序规则，但它不能代表虚拟机转发或 NAT 后的流量。没有真实客体出站样本时，不宣称 Cowork 达到断线防泄漏要求。
- Claude 启动的工具：按父子进程跟踪，用源地址、端口和时间关联连接。独立启动的共享服务、由其他服务代发的连接和已被 NAT 隐藏的流量可能无法归属；外部共享的 Python、Node 等程序没有全局出站封锁。
- Claude Code、WSL 和远程 SSH 按各自路径单独验证，Windows Desktop 的结论不外推。
- 实体 IPv6 公网链路、程序自带的 DoH 和浏览器 WebRTC 需单独实测。

## 回滚

以平常登录的桌面用户运行 `%LOCALAPPDATA%\ClaudeNetworkGuard\Rollback.cmd`：

1. 经 UAC 运行 `Remove.ps1`，撤除三个计划任务、防火墙组 `ClaudeNetworkGuard.Host.v1` 和 NRPT 规则 `ClaudeNetworkGuard DNS v1`。`egressProxyUrl` 仅在值仍等于安装记录时删除。
2. 依次运行 `FlClashPolicy.py remove` 和 `LocalController.py remove`，撤除订阅绑定、规则和管理接口。
3. Claude 未运行时重启 FlClash，否则在 FlClash 下次启动时生效。

日志保留供复查。手动清理前先对照当前值和日志，不删除用户原有的代理例外和策略，也不覆盖用户在故障期间做的改动。
