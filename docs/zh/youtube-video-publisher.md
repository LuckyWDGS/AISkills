# YouTube 投稿助手

[执行入口](../../skills/short-video/youtube-video-publisher/SKILL.md) · [短视频技能总览](short-video-overview.md) · [技能目录](README.md)

`youtube-video-publisher` 在 YouTube Studio 里上传已确定的成片：核频道与查重、按真实比例和时长判断 Shorts 或长视频、填写标题说明标签和缩略图、受众（是否为儿童打造）与合成内容声明、等待检查完成并选择可见性。

## 什么时候用

- 你有一条确定的成片要发 YouTube 或 YouTube Shorts
- 你要核对已上传视频的状态、可见性或视频 ID

## 重点

- 默认停在可见性步骤、不点“发布/保存”；上传文件本身会生成一条私享草稿，这不等于发布。
- “是否为儿童打造”是法律声明，按内容如实选择并告诉你；AI 使用情况按页面类别逐条对照。
- 横版需求先用 `douyin-ai-creator-lab` 适配；不开通变现、不投广告。

开始示例：

```text
$youtube-video-publisher 把这条成片上传到 YouTube，填好后停在发布前由我处理。
```
