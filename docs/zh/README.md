# Skills 中文说明与快速选择

这里是仓库内 16 个 Skill 包的用户入口。每个 Skill 都说明三件事：它解决
什么问题、什么时候值得用、以及可以直接复制的开始方式。文档只做解释，
真正的触发规则和安全边界仍以对应 `skills/<name>/SKILL.md` 为准。

UE 开发的五个技能另有 [统一总览与安装说明](ue-skills-overview.md)，包含
蓝图、PCG、材质、Niagara、Sequencer 和 Flipbook 的分工、依赖与共享规则。
抖音、B站、YouTube、TikTok 相关的七个短视频技能已于 2026-12-08 迁到 ClaudeMovie 项目的
`.claude/skills/`，和视频剪辑放在一起维护，这里不再收录。

## 怎么让 Codex 使用 Skill

通常直接用自然语言描述目标即可，Codex 会按任务选择技能。需要明确指定
时，在提示词中写 `$<skill-name>`，例如：

```text
$unreal-engine-mcp 检查当前打开的 UE5.8 编辑器，列出可用 MCP 工具并确认 PIE 状态。
```

一次任务可以组合多个技能，但建议先指定一个主技能，再说明辅助目标。例如：

```text
$feature-experience 规划一个带加载、空态和错误态的搜索功能；如果需要落地界面，
再用 $ui-from-design 对照这张设计图实现。
```

## 快速判断

- 有明确设计图，要按图实现界面：`ui-from-design`。
- 只有功能想法，还没有完整流程：`feature-experience`。
- 普通生图、改图、UI mockup：`cm-imagegen`；要修 prompt、定风格、做图文/封面选题或九宫格轮播：
  `image-generation-director`。
- UE 编辑器、关卡、蓝图、资产自动化：`unreal-engine-mcp`；材质/Shader：
  `unreal-material-artist`；Niagara：`niagara-vfx-artist`；关卡序列、镜头与过场：
  `unreal-sequencer`。
- 短视频（抖音/B站/YouTube/TikTok）的研究、分镜、视频提示词和发布：在 ClaudeMovie 项目里，按技能名调用
  （`douyin-ai-creator-lab`、`short-video-storyboard`、`ai-video-prompt-director` 和四个平台的发布技能）。
- 人像服装配方库需点名 `portrait-recipe-studio`。
- 公众号故事图文、标题钩子、连贯配图与草稿验证：`wechat-story-publisher`。
- 小红书图文/视频笔记发布与只读复盘：`xiaohongshu-content-publisher`；今日头条图文文章（正文插图、三图封面）发布与只读复盘：`toutiao-content-publisher`。两者各自查重与授权，不互借原创、封面或活动规则。
- 自有 VPS 代理节点、订阅与分流排障：`vps-proxy-deploy`。

## 技能总览

### 产品、工程与应用

| Skill | 它是干什么的 | 什么时候用 | 开始示例 |
|---|---|---|---|
| [feature-experience](./feature-experience.md) | 把功能点整理成完整模块、流程、状态、数据和验证方案 | 有功能想法，但入口、空态、错误态或真实数据关系还不清楚 | `$feature-experience 设计一个带缓存、重试和空态的收藏功能` |
| [chatgpt-apps](./chatgpt-apps.md) | 搭建和排查 ChatGPT Apps SDK、MCP server、Widget、工具注册和 CSP | 要做 ChatGPT App，或把现有 MCP/网页能力接进 ChatGPT | `$chatgpt-apps 搭一个带 Widget 的 MCP App，先查最新官方文档` |
| [vps-proxy-deploy](./vps-proxy-deploy.md) | 部署、维护自有 VPS 代理节点及 Clash/Mihomo 订阅 | 自用节点、HTTPS 订阅、DNS、分流或性能需要排查 | `$vps-proxy-deploy 只读检查我现有节点和订阅，定位连接失败原因` |

### 图片与角色

| Skill | 它是干什么的 | 什么时候用 | 开始示例 |
|---|---|---|---|
| [cm-imagegen](./cm-imagegen.md) | 2.6 Sunburst 文生图、图生图、批量素材，以及上游支持时的原生 GIF/SVG；含 Astra/max 控制器配置说明 | 生成或编辑图片、检查输出格式和尺寸 | `$cm-imagegen 生成一张细节丰富的科幻竞技场地图，横版 2560×1440，检查实际尺寸` |
| [image-generation-director](./image-generation-director.md) | 做创意方向、Prompt 修复、风格锁定、图文/封面选题、九宫格与静态故事版 | 画面方向不稳定，或要做图文轮播、封面和首帧静图 | `$image-generation-director 保留这张图的服装和构图，重写成可用 prompt` |
| [portrait-recipe-studio](./portrait-recipe-studio.md) | 人像与服装配方、参考审查和面容设计 | 明确需要使用这套提示词库；仅点名调用 | `$portrait-recipe-studio 根据参考选择合适的人像服装配方，先整理提示词` |
| [fantasy-character-design](./fantasy-character-design.md) | 生成角色设定板、三视图、服装/法器细节和参考权重包 | 需要先锁定玄幻、仙侠、神女、女帝或其他主角形象 | `$fantasy-character-design 做一张仙侠女帝角色设定板和三视图` |

### 图文平台发布

| Skill | 它是干什么的 | 什么时候用 | 开始示例 |
|---|---|---|---|
| [xiaohongshu-content-publisher](./xiaohongshu-content-publisher.md) | 小红书图文/视频包装、上传、授权发布、历史归档与只读效果复盘 | 需要准备一条笔记、整理已有发布记录或看之前笔记的数据 | `$xiaohongshu-content-publisher 整理这条笔记的素材和文案，先保存草稿` |
| [toutiao-content-publisher](./toutiao-content-publisher.md) | 头条号图文文章的正文插图、独立三图封面、广告收益/AI/首发设置、授权发布、归档与只读复盘 | 要发一篇头条图文、整理头条发布记录或看文章数据 | `$toutiao-content-publisher 把这组六图整理成头条文章并保存草稿，暂不发布` |
| [wechat-story-publisher](./wechat-story-publisher.md) | 近期调研、完整故事、标题钩子、连续配图与公众号草稿回读验证 | 制作或继续公众号故事图片消息，或改善故事标题与可读性 | `$wechat-story-publisher 写一篇公众号故事图文，标题用真实冲突吸引人，制作配图并保存验证草稿，由我发布` |

### Unreal Engine 与实时内容

| Skill | 它是干什么的 | 什么时候用 | 开始示例 |
|---|---|---|---|
| [unreal-engine-mcp](./unreal-engine-mcp.md) | 通过 UE5.8 官方 MCP 操作编辑器、资产、关卡、蓝图、PIE 和日志 | 需要 Codex 直接检查或修改正在运行的 Unreal 编辑器 | `$unreal-engine-mcp 检查 UE5.8 MCP，读取当前关卡并运行 20 秒 PIE 验证` |
| [unreal-material-artist](./unreal-material-artist.md) | 设计、审查和优化 UE 材质图、Shader、贴图、HLSL、Substrate 和预算 | 火焰、能量、UI、后处理、Decal、Niagara 材质或 Shader 性能问题 | `$unreal-material-artist 审查这个 Niagara 材质的透明度、采样数和发光预算` |
| [niagara-vfx-artist](./niagara-vfx-artist.md) | 设计、实现和优化 Niagara 发射器、渲染器、材质和 VFX 层级 | 火焰、命中、护盾、爆炸、拖尾、流体或移动端 VFX | `$niagara-vfx-artist 把这个能量护盾参考拆成可实现的 Niagara 分层方案` |
| [unreal-sequencer](./unreal-sequencer.md) | 通过 UE5.8 官方 Sequencer MCP 搭建、检查、验证和渲染关卡序列：摄像机、镜头切换、推拉摇移、焦距对焦、Actor 动画、淡入淡出，以及游戏内播放（播放器蓝图、时钟、结束状态） | 过场动画、开场镜头、镜头巡游、游戏内演出，或审查修复已有序列 | `$unreal-sequencer 做一段 8 秒开场：广角建立镜头推到主角特写，开头 0.5 秒淡入` |
| [vfx-flipbook-generator](./vfx-flipbook-generator.md) | 生成、补帧、修复和打包烟尘、火焰、爆炸等 Flipbook/SubUV Atlas | 需要 Sprite Sheet、序列图、Power-of-two 图集或 Niagara SubUV 资源 | `$vfx-flipbook-generator 把 12 张火焰参考帧扩展成 64 格透明图集` |

### 界面实现

| Skill | 它是干什么的 | 什么时候用 | 开始示例 |
|---|---|---|---|
| [ui-from-design](./ui-from-design.md) | 把设计图、截图、Mockup 或原型转换成可实现界面 | 用户明确说“按这张图实现/匹配这个 UI” | `$ui-from-design 按这张设计图实现响应式设置页，并补齐空态和错误态` |

## 深入说明

- 上表中的链接对应各 Skill 的中文说明或技能入口，适合先看用途和边界。
- 真正执行时优先阅读 `skills/<skill-name>/SKILL.md`（分组内为
  `skills/ue5.8/<skill-name>/` 等）；它包含工具、验证、
  安全和回退规则。
- 如果一个请求跨多个领域，先选主技能，再用一句话说明辅助目标，不要同时
  强行调用所有技能。
