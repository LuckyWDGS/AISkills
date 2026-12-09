# 短视频技能总览

整理日期：2026-12-08。抖音、B站、YouTube、TikTok 相关的 7 个技能放在 `skills/short-video/` 分组里，
名称不变，安装后仍按原名调用（`$douyin-ai-creator-lab` 等）。这里说明分工、链路和组合；
实际执行规则以各技能 `SKILL.md` 为准。

## 一条视频的链路

```text
研究与方向            分镜与关键帧              视频提示词                 制作与验片            发布
douyin-ai-creator-lab → short-video-storyboard → ai-video-prompt-director → douyin-ai-creator-lab → 各平台发布技能
(pilot_brief)          (人审分镜板、干净首尾帧)   (prompt_package)          (Muse 生成、剪辑、竖改横)  (停在最后一步交用户)
```

不是每条都要走完：只要提示词就直接用 `ai-video-prompt-director`；成片已经有了就直接用发布技能。

## 七个技能怎么分工

| 技能 | 负责 | 不负责 |
|---|---|---|
| [douyin-ai-creator-lab](douyin-ai-creator-lab.md) | 抖音/B站作品与作者研究、案例库、原创方向、`pilot_brief`、热点复核、低播放与账号限流排查、Muse 制作剪辑、竖版改横版、验片复盘 | 写复制用的视频提示词；上传发布 |
| [short-video-storyboard](short-video-storyboard.md) | 人审分镜板（AI 导演分镜板、图文镜头卡、100 秒分层故事版）、干净首帧/尾帧与无字动作参考、`video-handoff.json`、国内模型安全版导出包 | 最终视频提示词；人物三视图 |
| [ai-video-prompt-director](ai-video-prompt-director.md) | 唯一的视频提示词编译：人物戏、环境片、静图转动态、动态壁纸、Live Photo；H3/Seedance 适配；按实片偏差单层修订 | 选题研究；画分镜板；实际生成 |
| [douyin-ai-publisher](douyin-ai-publisher.md) | 抖音成片检查、标题文案话题封面、AI 声明、发布账本、单条作品数据回填 | 账号诊断和方向调整（交 creator-lab） |
| [bilibili-video-publisher](bilibili-video-publisher.md) | B站投稿：分区标签、4:3/16:9 双比例封面、AI 声明、BV 号核验 | 生成或重剪视频 |
| [youtube-video-publisher](youtube-video-publisher.md) | YouTube Studio：Shorts/长视频判断、受众、合成内容声明、检查与可见性 | 生成或重剪视频 |
| [tiktok-video-publisher](tiktok-video-publisher.md) | TikTok 发布包与 Studio 填写清单：说明文字、封面、观看权限、商业内容披露、AI 生成内容；默认由用户上传 | 生成或重剪视频（发 TikTok 要用无抖音水印的母版） |

相邻技能（不在分组里，按名称调用）：

- `image-generation-director` / `cm-imagegen`：静图、图文轮播与封面；为分镜和首帧出图。抖音账号诊断与 AI 视频方向已移到 creator-lab。
- `fantasy-character-design`：玄幻/仙侠角色设定板、三视图，供分镜锁定主角。
- `xiaohongshu-content-publisher`、`toutiao-content-publisher`、`wechat-story-publisher`：图文平台发布。

## 按任务选择

| 目标 | 用哪个 |
|---|---|
| 喜欢几条 AI 视频，想学着做自己的方向 | `douyin-ai-creator-lab` |
| 播放突然个位数、号是不是被限流、方向要不要换 | `douyin-ai-creator-lab`（热点与表现复核） |
| 剧本拆分镜、要首帧图、100 秒分 10 集 | `short-video-storyboard`，再交 `ai-video-prompt-director` |
| 已有剧情/环境节拍，要可复制的 H3 或 Seedance 提示词 | `ai-video-prompt-director` |
| 一张图想动起来、动态壁纸、Live Photo | `ai-video-prompt-director`（静图转动态） |
| 生成结果跳切、像幻灯片、跟着分镜板跑 | `ai-video-prompt-director`（单层修订） |
| 竖片改横版再发 B站/YouTube | `douyin-ai-creator-lab` 适配并验片，再交发布技能 |
| 成片发抖音 / B站 / YouTube / TikTok | 对应发布技能 |

## 共用规则

1. **发布停在最后一步**：抖音、B站、YouTube 三个发布技能默认填好页面后停下，由用户点发布；只有用户针对这一条作品明确授权，执行者才点一次。授权不延伸到下一条或其他平台。TikTok 的服务条款限制自动化脚本，所以 TikTok 默认由用户自己上传和发布，执行者准备发布包并核对截图。
2. **AI 内容如实声明**：用平台自己的 AI 生成声明或标签，`#AI` 话题和说明文字不能代替。
3. **不花钱、不代运营**：不买 DOU+ 或其他推广，不开通变现，不代发评论私信，不建定时自动发布或长期监控。
4. **证据分层**：限流、热点、推荐机制只以后台消息、当次页面和可核数据为证；经验做法标明是经验。
5. **跨组引用按名称**：分组内的技能可以用 `../<技能名>/...` 相对链接；引用分组外的技能只写名称（如 `cm-imagegen`），不写跨组相对路径，因为安装后的链接目录与仓库目录层级不同。

## 安装

`tools/install.ps1` 会把 `skills/short-video/` 里的每个技能链接到 `$HOME\.codex\skills\<技能名>`，与其他技能一起安装：

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\install.ps1
```

只装其中几个时用 `-Skills`：

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\install.ps1 -Skills douyin-ai-creator-lab,ai-video-prompt-director,douyin-ai-publisher
```

新增或改名技能后重启 Codex。
