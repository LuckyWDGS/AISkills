# B站投稿助手

[执行入口](../../skills/short-video/bilibili-video-publisher/SKILL.md) · [短视频技能总览](short-video-overview.md) · [技能目录](README.md)

`bilibili-video-publisher` 把已确定的成片整理成可核验的 B站稿件：账号与查重、真实上传完成、标题简介分区标签、4:3 与 16:9 双比例封面、AI 生成内容声明，以及 BV 号和状态核验。

## 什么时候用

- 你有一条确定的成片要投稿到 B站
- 你要检查封面在两种比例下的裁切，或核对投稿是否成功

## 重点

- 默认停在已填好的投稿页，由你点“立即投稿”；只有你针对这一条明确授权，执行者才提交一次。
- 竖片需要横版时，先用 `douyin-ai-creator-lab` 适配并验片。
- 不点系统的 AI 生成封面，不投流，不代发评论私信；登录和验证由你完成。

开始示例：

```text
$bilibili-video-publisher 把这条横版成片准备为B站投稿，填好后停下由我发布。
```
