# 用户偏好变更记录

SKILL.md 只写当前生效的规则；这里保留偏好来源与时间，便于追溯。新偏好先更新 SKILL.md 的对应规则，再在此追加一行，不在正文堆叠日期段落。

| 日期 | 偏好 | 现行位置 |
| --- | --- | --- |
| 2026-06-04 | 剧本、动态壁纸、图生视频、分镜类请求默认交付 AI 生成的视觉导演板；本地/PIL 表格只作规划或兜底 | 2026-12-08 起由 `short-video-storyboard`「AI 导演分镜板与短视频首帧」执行 |
| 2026-06-05 | 交付图片、分镜、参考图和 Seedance 包时，图片内联预览 + 绝对路径，提示词放可一键复制的 `text` 代码块，写清上传图编号 | SKILL.md「Delivery」 |
| 2026-10-28 | 生图默认先用 `cm-imagegen`；确认的非安全技术故障后再试系统 `imagegen`（取代此前的系统优先） | SKILL.md「Generation Route」 |
| 2026-11-07 | cm 默认使用最高画质与最高规划复杂度；具体模型和参数以 `cm-imagegen` 为准，本技能不复制 | SKILL.md「Generation Route」→ cm-imagegen |
| 2026-11-08 | 多页故事/批量交付改为联系表 + 路径清单，不逐张内联；公众号故事由 `wechat-story-publisher` 主导 | SKILL.md「Delivery」「Sequential Pages」 |
| 2026-12-08 | 按短视频链路分工：视频分镜板与首帧交 `short-video-storyboard`，图生视频/动态壁纸/Live Photo 提示词交 `ai-video-prompt-director`，抖音账号低流量诊断与 AI 视频方向交 `douyin-ai-creator-lab`（不再建议试投 DOU+）；本技能保留静图、静态故事版与图文轮播 | SKILL.md「Skill boundaries」「Video Handoff」 |
