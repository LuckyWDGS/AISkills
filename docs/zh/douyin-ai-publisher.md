# douyin-ai-publisher

准备和发布抖音 AI 视频、图文及口播内容，围绕真实素材处理标题、正文、封面、相关话题、AI 声明和发布后复盘。

先查看[完整安装与使用说明](../../skills/short-video/douyin-ai-publisher/README.md)和[技能入口](../../skills/short-video/douyin-ai-publisher/SKILL.md)；整条短视频链路见[短视频技能总览](short-video-overview.md)。

- 默认填好发布页后停下，由用户审核并手动发布；用户对某条作品明确授权时，执行者才提交一次。
- 发布前用 `inspect_media.py` 做成片检查（画幅、分辨率、开头黑场、响度、手机推荐流预览、封面候选）。
- 技能不生成视频；图文生图使用当前可用的图片技能/工具。
- 本地脚本维护运营档案、发布包草稿和发布账本，不是独立的自动发帖服务。
- 复盘只回填已发作品的数据和实验表；号是不是被限流、方向要不要换，交 `douyin-ai-creator-lab`。
- 真实账号记录和账本按账号集中存放在 `~/.douyin-publisher/<账号ID>/`；仓库仅包含源码与空模板。

开始示例：

```text
$douyin-ai-publisher 分析我提供的视频，准备标题、封面、正文和相关话题，暂不发布。
```
