# TikTok Studio 上传核验

整理日期：2026-12-08。依据下列 TikTok 官方页面（括号内为页面更新日期或估算日期），**尚未在用户账号上实测**。按钮文字、字段位置、上限和资格每次以当次界面为准；界面与本文不一致时按界面执行，并把差异连同日期写回本文。标“未核实”的条目没有找到官方说明。

## 条款与执行方式

- 服务条款（美国/欧洲/英国/瑞士/印度以外地区，2025-12-01）：禁止用自动化脚本与服务交互。社区准则「诚信与真实性」（2026-08-25 发布，2026-09-24 生效）：严禁用自动化工具、脚本或其他手段绕过平台系统。
- 因此默认由用户自己上传和点击；执行者准备发布包、填写清单和只读核验。用户当次明确选择代填并知悉风险时，才用浏览器填写，仍不点击发布。
- 官方替代是 Content Posting API 的“上传到收件箱/草稿”流程，用户在 App 中完成发布；需要开发者应用，本 Skill 不实现。
- 年龄：服务条款要求 13 岁以上（部分地区更高）；未成年账号的作品可能被锁定为仅自己可见。

## 成片要求

- 网页上传（Creator Academy，2026-08-18）：最长 60 分钟，最大 30 GB，支持 1080p/2K/4K，横竖版均可。
- 横版要导出真正的 16:9（如 1920×1080），不要把横版画面加黑边塞进 9:16 画布（Creator Academy，2026-12-08）。
- 格式：官方只在 API 文档列出 MP4/WebM/MOV、H.264/H.265/VP8/VP9；网页上传是否完全相同未核实，优先用 H.264 MP4。
- 网页端整段上传，裁剪需要在 App 里做；需要剪辑或改画幅时交 douyin-ai-creator-lab，不在发布环节改片。
- 画面里有其他平台的水印或 logo 属于“重复或非原创内容”，不能进入推荐（社区准则）。抖音导出的带水印文件不能发，向用户要母版。

## 账号与查重

- Studio 桌面入口：`https://www.tiktok.com/tiktokstudio`（Newsroom，2024-05-24）。上传入口在页面顶部的 Upload；具体上传页地址未核实。
- 出现登录页时请用户在同一浏览器里登录，说明是哪个浏览器；等待期间做本地准备，不循环刷新。
- 核当前账号用户名与用户预期一致；不一致就停下问，不自行切换账号。
- 在 Studio 的 Manage → Posts 和草稿里按说明文字、时长、日期查同一成片；发现疑似同片先问用户。

## 详细信息

| 字段 | 要点 |
| --- | --- |
| 说明文字 Description | 可写话题 `#` 与 @ 提及。官方只公布了 API 的上限 2,200 个 UTF-16 字符；网页上限未核实，以页面计数为准。只写片中兑现的内容，话题只放与画面真实相关的词 |
| 封面 Cover | 可从视频中选帧，也可上传自定义封面（Creator Academy）。优先用本片干净帧或已验本地图，不叠他平台标识 |
| 位置 Location | 仅用户指定时添加，不编造 |
| 观看权限 | 公开账号：所有人 Everyone / 好友 Friends（互相关注）/ 仅自己 Only you；私密账号：关注者 Followers / 好友 / 仅自己。**新作品沿用上一条的设置**，可能默认成仅自己可见，每条都要核。页面上的具体文字未核实 |
| 评论 / 合拍 Duet / 拼接 Stitch | 逐条作品的开关；合拍和拼接需要公开账号。按用户偏好设置，未表态时保持默认并在交接时说明 |
| 定时 Schedule | Creator Academy（2026）写可提前最多 30 天；2022 年的帮助页写 15 分钟到 10 天，且限企业号或万粉以上，可能已过时。以页面为准；定时作品可能只能删除不能修改 |
| 草稿 | 网页 Studio 支持保存和管理草稿（Creator Academy，2026） |
| 批量上传 | 千粉以上可一次最多 30 条；本 Skill 不用 |

## 披露与AI标签

- **商业内容披露**（Ads Help，2026-01）：网页上传时在 **Show more** 里打开 **Disclose commercial content**，再选 **Your brand**（自己的品牌）或 **Branded content**（第三方合作）。作品会显示“Commercial content”或“Paid partnership”标签。只有真实存在推广或合作时才打开；该披露的商业内容不披露，可能被删除或不进推荐。
- **AI 生成内容**（帮助中心，约 2026-05）：设置名为 **AI-generated content**；App 里在 **More options** 下，网页位置未核实。观众会看到“Creator labeled as AI-generated”。逼真的 AI 图像、音频或视频**必须**标注，官方说明打标不影响分发。动漫等明显的艺术风格不要求标注（社区准则），拿不准就打开并告诉用户。
- 上传文件带 C2PA 内容凭证时，TikTok 可能自动加“AI-generated”标签，创作者**不能移除**（帮助中心；Newsroom 2025-11-24 另说明会加不可见水印）。交接时提醒用户这一点。

## 发布前检查

- 音乐版权检查：音乐侵权时视频会被静音（Creator Academy，2026）。
- Content Check Lite：检查作品是否可能进入推荐，不是版权检查；网页 Studio 专有，2025-07-30 起逐步开放，是否已全面上线未核实。
- 有检查结果就如实记录；有提示时停下告诉用户，不自行申诉、静音或剪辑。

## 交接与结果

- 发布按钮为 **Post**，定时为 **Schedule**。执行者不点击；交接时说明账号、说明文字、观看权限、互动设置、商业披露与 AI 标签所选项、检查结果，以及还差点击哪个按钮。
- 用户发布后，在 Studio 的 Manage → Posts 只读核对可见性与数据，或打开作品链接确认可播放。链接格式为 `https://www.tiktok.com/@<用户名>/video/<数字ID>`。
- 审核通常一分钟内完成，有时需要数小时（API 文档）；网页列表里“审核中”“处理中”的具体标签未核实。未见链接就记“提交结果待核”，不推测。
- 用户自己点击发布的记为 user-reported，除非实际回读到状态。不建定时监控，不回复评论，不改变现金化设置。

## 来源

- 发布作品：https://www.tiktok.com/support/faq_detail?id=7581826684085606968&lang=en
- TikTok Studio 网页创作：https://www.tiktok.com/creator-academy/en/article/tool-web-creation-intro
- 横版全屏：https://www.tiktok.com/creator-academy/en/article/tool-full-screen-intro
- 作品隐私设置：https://www.tiktok.com/support/faq_detail?id=7611812700171262475&lang=en
- 拼接：https://www.tiktok.com/support/faq_detail?id=7612493022214822420&lang=en
- 商业内容披露：https://ads.tiktok.com/help/article/how-to-turn-on-the-commercial-content-disclosure-setting-in-tiktok?lang=en
- AI 生成内容：https://www.tiktok.com/support/faq_detail?id=7636670084747893268&lang=en
- 社区准则（诚信与真实性）：https://www.tiktok.com/community-guidelines/en/integrity-authenticity
- 服务条款（其他地区）：https://www.tiktok.com/legal/page/row/terms-of-service/en
- Content Posting API：https://developers.tiktok.com/doc/content-posting-api-reference-direct-post
