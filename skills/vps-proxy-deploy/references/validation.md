# 路径验证、客户端验收与检测解释

新部署先完成服务端、最终订阅与隔离核心验收，再进入[本机只读检查](local-review-and-approval.md)。下文“真实 Clash Verge 验证”中的刷新、选择、写入等须有本机对应操作授权；未获准时明确列为待实施，不阻塞已有服务器成果交付。

## 先隔离验证环境

1. 发现用户当前核心、系统代理、TUN、物理网卡/地址和路由。只读查看相关配置，不广泛输出其他订阅。
2. 从最终 HTTPS URL 下载私有 YAML 到受限工作目录，核实证书、HTTP 状态和订阅字段。下载本身也要区分经过旧代理或物理直连。
3. 创建独立测试配置和独立工作目录：空闲 loopback 代理/控制端口、随机控制器 secret、`allow-lan: false`、TUN 关闭、不设置系统代理。不要覆盖客户端正在使用的配置。
4. 直连验收时，对临时核心设置当前机器实际的 `interface-name`，检查每个目标节点的同名覆盖、`dialer-proxy` 和继承配置。测试只选该节点，禁止旧节点接力或 DIRECT 回退。为隔离故障而做的中转对照要单列路径与结果，不能作为直连验收。
5. 清除测试请求对代理环境变量的依赖，显式使用测试核心 HTTP 端口。SSH/订阅直连需要时使用操作系统支持的接口绑定；仅绑定源 IP 不一定足以排除 TUN。不要硬编码历史网卡名或索引。
6. 记录配置路径/哈希、核心 PID/版本、网卡、目标 server/port、代理组选择和到 VPS 的实际连接/路由证据。必要时用范围受限的抓包核对源接口；直连验收的出站流量不得经用户原有代理，中转对照单列实际路径。

`interface-name` 的含义见 [Mihomo 全局配置](https://wiki.metacubex.one/config/general/)；节点级字段和 `dialer-proxy` 见 [出站通用字段](https://wiki.metacubex.one/config/proxies/)。

物理接口绑定不绕过路由器。若路由器另有代理、多 WAN 或负载分配，记录为未控制的路径变量；成功连接出现多个公网源地址只是路径线索，不能单凭它认定多线路导致失败。用户只要求修节点时，不擅自登录或改路由器配置。

需要排除“旧 TUN 经同一 VPS 绕行”时，出口相同不足以区分路径。可关联测试核心 PID、本地 socket 源端口和 VPS 短时包头样本；只采所需地址/端口/时间/计数，不收业务载荷。保持测试连接直到两端采样完成；连接结束后查不到 socket 属于采样缺证，不能判为路径已证实或节点不可用。

## 按层验收

| 层级 | 有效证据 | 不能代替的证据 |
| --- | --- | --- |
| 订阅 | 可信 TLS、合法最终 YAML、预期字段 | 浏览器打开一个订阅卡片 |
| 传输与 REALITY | 已核实物理路径的真实代理请求 | 端口 TCP connect 成功 |
| 延迟与稳定性 | 实际客户端测速 URL 成功、连续小请求结果 | 一次成功或 ICMP ping |
| 出口 | 受控目标的出口 IP 与预期一致 | 地区标签或代理组名字 |
| DNS | 查询结果及预期解析链路证据 | 只看到 fake IP 或装了 DNS 服务 |
| 客户端 | 原客户端刷新/选择后的核心状态和请求结果 | 另开的测试核心成功 |
| TUN | 无显式 HTTP 代理的请求及路由/出口证据 | 经客户端 HTTP 端口请求成功 |

## IP、DNS 与 WebRTC 必须分层验收

新 VPS 或线路变更涉及国外服务时，至少保存三层结果和测试时间：

- **出口 IP。** 使用显式代理请求和实际客户端请求分别查询国内、国外受控目标，记录代理组、节点、源接口和返回地址。网页显示海外 IP 只能证明该网页请求的路径。
- **DNS。** 对 Claude 主机和普通国外主机分别记录 A/AAAA 结果、实际 resolver、DoH/DoT URL、bootstrap/节点解析链和 `nameserver-policy` 命中。查询得到 fake IP、安装了 DNS 服务或看到一个上游地址都不能代替真实链路证据。
- **WebRTC。** 在实际使用的 Chrome/Edge 或移动浏览器中分别使用 STUN 域名和数字 IP，记录 ICE 收集状态、候选类型、相关地址和实际出口。变更浏览器策略或 UDP 规则后，用网页语音或视频会议完成一次有界回归，记录可用性变化。

混合分流保留明确授权的国内 DIRECT，并对名单外普通 HTTPS、Claude 域名、DNS 和 WebRTC 分开验证。WebRTC 通过不代表关闭 VPN/TUN 后仍有保护，代理出口通过也不代表 DNS 或 UDP 没有旁路。需要严格 Claude 保护时，按[流量防泄漏](traffic-privacy.md)检查固定线路、域名覆盖、故障拒绝和手动关闭 VPN/TUN 后的独立防护。

默认用 10 次小请求查间歇失败，报告成功次数/总次数和响应码。测试 URL 使用当时可用的 generate_204 类地址；核实当前客户端真正使用的测速 URL，HTTP 与 HTTPS 都可能不同。10/10 是一次有限样本，不是长期稳定性保证。

多协议按[逐条与组合矩阵](multi-protocol.md)验证，不能只测当前主用。DNS/UDP、带宽、长连接、实际应用和主机 fail-closed 各自有验收范围。最终订阅又有变更时，解析后深比较节点、组、DNS、rules、TUN 等字段，重测受影响层；不把手工候选成功作为未核验发布文件的替代。

脚本 [probe_proxy.py](../scripts/probe_proxy.py) 仅完成 HTTP 代理小请求和出口检查。它有意将 `physical_path_verified`、`dns_path_verified`、`client_tun_verified` 写为 false，避免报告被误当作完整验收；将额外证据单独写入总报告，不伪造脚本验证能力。

DNS 需要检查真实使用的 resolver；若应经 VPS 私有 DNS，可短时启用该服务查询日志，发出唯一的测试名称，检查对应条目和上游。随机名称可能合法返回 NXDOMAIN，它可以证明请求到达，但另需已知域名的有效解析结果。恢复原有日志配置，不长期保留用户浏览历史。

出现有时间/域名关联的上游故障时，读取 [DNS 故障与局部修复](dns-repair.md)。固定目的 IP 测试须保留正确 SNI，并核对[域名嗅探和目标覆写](https://wiki.metacubex.one/config/sniff/)，否则不能将结果描述为已完全绕过 DNS。

## 超时阶段与维护连接

大陆与境外结果不同、多个 TCP 端口受阻或怀疑 IP 封锁时，使用[网络过滤与传输选型](filtering-and-transports.md)的跨运营商对照，不从 ICMP、订阅卡片或单个超时直接归因。

- `CONNECT 200` 可能只是本地代理接受了 CONNECT 请求，不证明远端 TCP/REALITY 已完成。某些核心版本的 `connect error: context deadline exceeded` 包含拨号与协议握手，按实际版本源码确定边界；不能由错误文字直接断定 TCP 不通或 Reality 被阻断。
- 以请求开始、失败时间和核心/服务器日志定位。需要抓包时，仅采集授权目标、测试窗口和必要头部，优先关联测试端口；只有成功连接的抓包不能解释未捕获的失败。
- SSH banner/连接中断不是 DNS 故障的替代证据。维护连接保留主机密钥验证，可用有界 keepalive；连接断开后写入是否执行未知时，重连只读检查受限结果文件与实际状态，再重试或回滚。不要原样回显带认证参数的异常。
- 报告实际观察窗口；系统默认、已有连接、网站成功率、原始 TCP 吞吐分别记录，不拼成“网络完全正常”的结论。

## 真实 Clash Verge 验证

- 先确认本机具体操作已获准，再保存原订阅标识、当前代理选择、相关覆写开关和必要备份。相同已批准项目直接继续，最新“先检查后决定”限制优先于旧的泛化部署授权。
- 用可用的应用 API/CLI 或 Windows `computer-use` 技能进行操作。读取该技能再自动化 UI，每次操作后刷新状态；别复用陈旧元素编号、窗口句柄和截图坐标。
- 只刷新本任务订阅，检查稳定节点名和 server/port/SNI。必要时编辑本地订阅标题，不刷新或修改其他订阅。
- 选择目标订阅和目标节点，测速后从实际核心 HTTP 端口验证网页及预期出口；用户使用 TUN 时另外验证无显式代理的流量。确认 DOM/UI 选中状态和核心加载状态一致。
- 对比源订阅、基础配置、全局/订阅覆写、合并文件和运行时。Clash Verge 全局/订阅 DNS 覆写可能覆盖源 DNS；本案例 GUI 基础 `config.yaml` 也覆盖了订阅及 `Script.js` 中的 TUN。按现场合并优先级找到字段所有者，获准后维护持久来源，再从核心 API 确认；不要只改生成 YAML 或假定脚本总是最后生效。
- HTTP 控制端口未监听不等于核心没运行。Windows 可能使用命名管道；从当前配置和实际可用管道发现，别盲猜 9090/9097 或机械替换历史 pipe 名。只输出所需非秘密字段。
- 窗口黑屏、激活失败且桌面锁定时，暂停 UI 操作并请求用户解锁；可以继续独立服务端检查，不能宣称客户端已验收。
- 黑色截图本身不能证明桌面锁定或应用不可读；有可用无障碍树时按 Computer Use 指引检查。激活/输入失败后依该技能做一次窗口重新发现与恢复，仍失败就报告原始错误并请求用户完成具体按钮操作，不用其他注入方法绕过。可继续独立网络/API 检查，分别报告已加载状态和未完成的 UI 动作。
- 新订阅导致断网时，及时恢复记录的原订阅/节点，继续在隔离核心中分析；别通过停止原核心“修好”测试。

## 常见现象的判断

| 现象 | 下一步 |
| --- | --- |
| 可以导入、节点名异常 | 查订阅生成模板、编码和本地标题；别把动态流量拼进节点名 |
| TCP 通，但测速失败 | 查核心兼容性、UUID/flow/SNI/密钥/short ID、系统时钟和握手日志 |
| 独立核心通，实际客户端不通 | 先排除旧 TUN 接力，再查实际加载配置、DNS 覆写、模式与组选择 |
| 偶发超时 | 固定其余变量，比较端口/目标/网络的重复结果；不要用一次成功盖过丢失样本 |
| 测速失败但网页正常 | 核对测速 URL、超时阈值及该网站可达性，不直接重装服务 |
| DNS 黑洞、resolver_count=0 | 解释为测试未观察到解析器；检查测试自身成功率，再决定是否需要网络诊断 |

`fake-ip` 是 Mihomo 的正常 DNS 模式：给应用虚拟地址，再由代理处理连接。`resolver_count=0` 既不能单独证明 fake-ip，也不能证明全部 DNS 未出网、DNS 泄漏、节点损坏或平台必然识别。网页正常时先保持配置；真正要检查 DNS，按上面的链路验证执行。[Mihomo DNS](https://wiki.metacubex.one/config/dns/)

用户要求 IP/AI 服务可用性检查时，再做范围对应的测试。第三方分数、机房分类、首页 HTTP 200、未登录 API 401、Cloudflare challenge，分别代表不同事实；不能据此承诺账号可用、不会风控、住宅 IP 或“绝对纯净”。混合旧 TUN 与显式 HTTP 代理时出现不同 WebRTC IP，应先确定路径，不能直接认定新 VPS 泄漏。不要为了消除检测指纹去改造风控规避方案。

检查混合国内直连与国外代理时，使用[流量防泄漏](traffic-privacy.md)区分网页来源、进程、DNS 和 UDP；需要断网或故障注入时使用[故障测试](failure-testing.md)。WebRTC 候选为空不证明 API 被禁用或永久无泄漏，已有报告的“全 UDP 阻断”也不能代替用户后来启用 WebRTC 后的最终配置验证。本机连接失败另读[回环排障](loopback.md)，不因系统代理存在就归因于它。

## 代理来源审计

部署和线路更新前后，检查系统代理、环境变量、启动文件、包管理器、Git、Claude settings 和应用专用变量。输出结果前隐藏 API Key、订阅 URL、密码、token、Cookie 和精确私有地址。Linux/macOS 可按现场使用：

发现旧代理值后先判断配置来源、当前进程是否仍在使用、是否属于过期代理或仍需保留的入口，再逐项记录和处理；不要依据一条命令的输出批量删除所有代理配置。

```bash
# 系统代理
scutil --proxy 2>/dev/null | grep -E "HTTPEnable|HTTPSEnable|SOCKSEnable" || true

# 当前 shell 与启动文件
env | grep -iE 'proxy|anthropic|claude' || true
grep -iE 'proxy|anthropic|claude' ~/.zshrc ~/.bashrc ~/.profile ~/.zshenv 2>/dev/null || true

# npm / yarn / pnpm 与 Git
npm config get proxy
npm config get https-proxy
grep -iE 'proxy' ~/.npmrc 2>/dev/null || true
git config --global --get http.proxy
git config --global --get https.proxy

# Claude Code 设置和 Homebrew
grep -iE 'proxy|base_url|anthropic_' ~/.claude/settings.json 2>/dev/null || true
env | grep -iE 'anthropic|claude' || true
brew config 2>/dev/null | grep -i proxy || true
```

Windows 的对应只读检查使用 `Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'`、`Get-ChildItem Env:`、用户/系统 `Path` 中的启动脚本、`npm config get proxy`、`npm config get https-proxy`、`git config --global --get http.proxy`、`git config --global --get https.proxy`、`$env:USERPROFILE\.claude\settings.json` 和 `Get-ChildItem Env: | Where-Object Name -match '^(ANTHROPIC|CLAUDE|.*PROXY)'`。实际应用可能使用独立的配置目录，按进程和版本继续盘点。

账号主页/评论的 IP 属地不是实时出口检测。先明确是当前电脑浏览器还是另一设备 App，核实对应请求在实际核心中的路径和受控出口；有延迟、历史记录或平台分类的可能时标为待证实，不把其中一个解释当成已查明原因。

## 请求方法与 TLS 客户端差异

检测站的实际 API、地址粒度和评分版本还应按[检测站与评分边界](detection-sites.md)核对；该参考附有保留通过、失败与未验证项目的历史案例。

HEAD 返回 405/501 或与浏览器行为不一致时，可做一次有时限、限制读取量的 GET。Windows curl/Schannel 报 TLS 错误不自动证明节点整体断网：固定 URL、代理、解析结果及其他变量，使用另一合法 TLS 实现顺序比较；需要时复用同一 SSLContext 降低测试设置差异。保留证书验证和失败样本，后续成功不能反推先前失败原因。不同 DNS 得到不同 CDN IP 也不是故障归因；还需各 IP 的同条件 TLS/请求证据。

## 回收与结果记录

只终止本任务创建且命令路径核实的临时进程，验证测试端口释放；只删除本任务临时转发规则。保留最终私有配置、最小脱敏结果与回滚路径。记录四种状态：自动实测通过、用户确认、未验证、失败，不能混写。
