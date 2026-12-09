# short-video-storyboard

[执行入口](../../skills/short-video/short-video-storyboard/SKILL.md) · [短视频技能总览](short-video-overview.md) · [技能目录](README.md)

`short-video-storyboard` 把剧本、文案或画面想法拆成给人看的分镜板和给视频模型用的干净画面：AI 导演分镜板、图文镜头卡、100 秒分层故事版、首帧/尾帧和无字动作参考，并导出 `video-handoff.json`。可复制的视频提示词交 `ai-video-prompt-director` 编译。

## 什么时候用

- 你要把脚本变成分镜或图文故事板
- 你要做 9 格、25 格或更长的短视频镜头规划，或 100 秒分 10 集
- 你要为图生视频准备干净的首帧、尾帧或动作参考
- 你要导出国内视频模型的安全版提示词包，并用 `scan-domestic-safety` 扫描

## 重点

- 生图走 `cm-imagegen` 优先，确认非安全原因的技术失败后才用系统 `imagegen`（与 `image-generation-director` 一致）。
- 分镜板只给人审节奏；正式上传用干净首帧、可选尾帧和无字动作参考。
- 人物三视图交 `fantasy-character-design` 或 `image-generation-director`；本技能引用已锁定的干净全身图和面部裁图。
- 结果跳切、像幻灯片或跟着分镜板跑时，交 `ai-video-prompt-director` 单层修订；分镜侧只负责删节拍、重做更干净的首帧。
