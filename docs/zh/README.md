# Skills 中文说明与快速选择

这里是仓库内 23 个 Skill 包的用户入口。每个 Skill 都说明三件事：它解决
什么问题、什么时候值得用、以及可以直接复制的开始方式。文档只做解释，
真正的触发规则和安全边界仍以对应 `skills/<name>/SKILL.md` 为准。

UE 开发的五个技能另有 [统一总览与安装说明](ue-skills-overview.md)，包含
蓝图、PCG、材质、Niagara、Sequencer 和 Flipbook 的分工、依赖与共享规则。
抖音、B站、YouTube、TikTok 相关的七个技能放在 `skills/short-video/`，另有
[短视频技能总览](short-video-overview.md)，说明从研究、分镜、提示词到发布的链路。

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
- 短视频（抖音/B站/YouTube/TikTok）：研究方向、低播放与限流排查、Muse 制作和竖改横用
  `douyin-ai-creator-lab`；分镜板与首尾帧用 `short-video-storyboard`；可复制视频提示词、静图转动态用
  `ai-video-prompt-director`；成片发布用 `douyin-ai-publisher`、`bilibili-video-publisher`、
  `youtube-video-publisher` 或 `tiktok-video-publisher`。分工见[短视频技能总览](short-video-overview.md)。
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

### 短视频（`skills/short-video/`）

按链路排列：研究 → 分镜 → 提示词 → 发布。分工与共用规则见[短视频技能总览](short-video-overview.md)。

| Skill | 它是干什么的 | 什么时候用 | 开始示例 |
|---|---|---|---|
| [douyin-ai-creator-lab](./douyin-ai-creator-lab.md) | 深挖作者系列、案例与标签，区分广告和实看证据，形成原创方向与 pilot_brief，负责 Muse 制作、配音返修和实片验收 | 喜欢一组 AI 视频，想扩作者其他作品、检索案例并准备自己的方向 | `$douyin-ai-creator-lab 深挖这些作者其他系列与普通作品，补充案例库和实际标签，给我原创试验建议` |
| [short-video-storyboard](./short-video-storyboard.md) | 把剧本拆成人审分镜板、图文镜头卡、100 秒分层故事版和干净首尾帧，导出交接文件 | 需要 9 格/25 格分镜、首帧图或国内模型安全版导出包 | `$short-video-storyboard 把这段文案拆成 10 个连续镜头，生成分镜板和首尾帧` |
| [ai-video-prompt-director](./ai-video-prompt-director.md) | 唯一的视频提示词编译：导演包、pilot_brief、分镜节拍或静图转成可复制提示词，按需适配 H3/Seedance，附 lint 检查 | 要可复制的视频提示词、静图转动态/动态壁纸/Live Photo，或按实片偏差修提示词 | `$ai-video-prompt-director 按已确定的导演包整理 Seedance 提示词` |
| [douyin-ai-publisher](./douyin-ai-publisher.md) | 分析素材、准备文案/封面/话题、执行授权发布并复盘 | 要发布或准备抖音 AI 视频、图文和口播内容 | `$douyin-ai-publisher 分析这个视频并准备标题、封面和相关话题，暂不发布` |
| [bilibili-video-publisher](./bilibili-video-publisher.md) | 核账号与查重、上传、填写标题简介分区标签、检查 4:3/16:9 双比例封面和 AI 声明，核验 BV 号 | 已有确定成片要投稿到B站；竖片需先用 creator-lab 改横版 | `$bilibili-video-publisher 把这条横版成片准备为B站投稿，填好后停下由我发布` |
| [youtube-video-publisher](./youtube-video-publisher.md) | 在 YouTube Studio 上传成片，判断 Shorts/长视频，填写标题说明标签、受众与合成内容声明，完成检查与可见性 | 已有确定成片要发 YouTube，最后一步由自己确认 | `$youtube-video-publisher 把这条成片上传到 YouTube，填好后停在发布前由我处理` |
| [tiktok-video-publisher](./tiktok-video-publisher.md) | 检查无水印成片，准备说明文字、封面、观看权限、商业披露与 AI 生成内容的发布包和 Studio 填写清单；因条款限制自动化，默认由你上传 | 已有确定成片要发 TikTok（需无抖音水印的母版） | `$tiktok-video-publisher 准备这条成片的 TikTok 发布包和填写清单，我自己上传` |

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
  `skills/short-video/<skill-name>/`、`skills/ue5.8/<skill-name>/` 等）；它包含工具、验证、
  安全和回退规则。
- 如果一个请求跨多个领域，先选主技能，再用一句话说明辅助目标，不要同时
  强行调用所有技能。
