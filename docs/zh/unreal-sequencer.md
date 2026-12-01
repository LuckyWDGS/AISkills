# unreal-sequencer

`unreal-sequencer` 负责 UE 关卡序列（Level Sequence）：摄像机、镜头切换、演出动画，以及游戏里由谁、
在什么时候、以什么设置播放它，播完后关卡恢复成什么样。它依赖同级的 `unreal-engine-mcp` 共享客户端，
通过 Epic 内置 MCP 的 Sequencer 工具集在后台操作编辑器。

整理日期：2026-12-01。文中的工具行为、数字和缺口都在 UE 5.8.4（CL 58902052）的一次性测试工程里实测过；
工具清单和参数以目标编辑器实时发现的 schema 为准。本文只做汇总说明，执行规则和安全边界以
[SKILL.md](../../skills/ue5.8/unreal-sequencer/SKILL.md) 及其参考文档为准。`skills/ue5.9/` 下的同名技能
另有 5.9 审计；本文“游戏里怎么播放”一节（播放器、时钟、结束状态、镜头偏移）目前只在 5.8 版实现。

## 什么时候用

- 过场动画、开场/结尾镜头、镜头巡游、游戏内演出
- 摄像机推拉摇移、镜头切换、焦距/对焦/光圈、淡入淡出、音效
- 给角色和道具打位移关键帧、挂骨骼动画
- 决定游戏里怎么播：谁来播、什么时候开始、能否随游戏暂停、锁不锁输入和 HUD、结束后恢复什么
- 审查或修复已有序列：镜头空档/重叠、没绑摄像机、空轨道、关键帧超范围、结束状态残留

## 能力一览

| 层 | 做什么 | 路线 | 状态 |
|---|---|---|---|
| 序列结构 | 母序列 + 每镜一个序列，帧率、播放范围 | `sequence_plan_apply.py` 后台构建 | 实测 |
| 摄像机 | 生成式电影摄像机、位移关键帧、固定镜头参数、镜头切换 | 后台；焦距/对焦动画只能走界面流程 | 实测 |
| 角色与道具 | 只存在于序列里的骨骼/静态网格体、位移关键帧、一段动画 | 后台 `spawnables[]` | 实测 |
| 关卡 Actor | 驱动关卡里已有的门、升降台、角色 | 只能走界面流程 `actors[]` | 实测（用户要求界面流程时） |
| 淡入淡出、音频、标记 | 淡入淡出轨、音频段、标记帧 | 后台 | 实测 |
| 播放器 | 播哪条序列、自动播放、循环、速率、输入/HUD 锁定、结束覆盖 | 计划 `player{}` → `LevelSequenceActor` 蓝图子类 | 实测 |
| 触发 | 什么时候开始，停止和播完后做什么 | 在播放器蓝图里用 `blueprint_build.py` 连图 | 实测（含 PIE 运行） |
| 序列设置 | 求值方式、时钟源 | 计划 `playback{}`，经包装函数写入并回读 | 实测；Epic 原生 setter 有错 |
| 片段结束状态 | When Finished：保持 / 恢复 | `playback.completion` | 实测 |
| 母序列里的镜头 | 起始偏移、循环 | `subsequences[].offset` / `loop` | 实测；时间缩放不可写 |
| 条件 | 轨道/片段在运行时是否求值（如只在某平台） | `SequencerConditionTools` + ObjectTools | 实测 |
| 事件轨 | 在某一帧调用游戏逻辑 | 只能建轨道和空段 | **缺口**：关键帧和目标函数写不进去 |
| Control Rig、FBX 导入导出 | 绑定动画、导入导出 | 直接调用对应 MCP 工具 | 未实测 |
| 编辑器时间轴播放 | Sequencer 里播放、暂停、拖动、锁定视角 | `SequencerTools` 播放类工具 | 只用于界面流程，不代表游戏内表现 |

## 两种构建方式

默认在后台构建：不打开、不聚焦、不求值任何时间轴。需要打开时间轴的部分（关卡 Actor 绑定、镜头参数动画、
求值采样、旧版渲染）由辅助脚本默认拒绝；只有用户明确要求 Sequencer 界面流程时才加 `--allow-editor-ui`，
不能为了绕过失败自行添加。

| | 后台（默认） | `--allow-editor-ui` |
|---|---|---|
| 打开 Sequencer | 从不 | 打开，结束后恢复原来的空闲时间轴、帧、速度和循环模式 |
| 摄像机 | `add_spawnable_from_instance`，改名、打标签、放进 `Cameras` 文件夹 | `create_camera` |
| 摄像机关键帧 | 批量写入，每个 ProgrammaticToolset 脚本最多 300 个键 | 每个键一次调用 |
| 镜头参数 | 固定值：首键的焦距/对焦/光圈写在生成模板上并回读 | 在组件属性轨上打关键帧 |
| `spawnables[]` 角色与道具 | 支持 | 写入前拒绝 |
| `actors[]` 关卡 Actor | 写入前拒绝（`background_unsupported`） | 绑定并打关键帧 |
| 镜头切换、淡入淡出、音频、子序列 | 支持 | 支持 |
| `playback`、`player` | 所有轨道建好之后写入 | 时间轴关闭之后写入 |

只做离线校验（不加 `--execute`）时，后台做不了的项目会以 `background_unsupported` 警告列出，
可以在动编辑器之前改计划，或者向用户申请界面流程。

## 标准流程

1. **先写镜头简报**：目的与时长、3–6 个节拍、镜头表（镜号、机位、景别、焦距、运动、主体、起止、为什么在这里切）、
   主体是关卡 Actor 还是生成物、游戏里怎么触发和退出、用哪些帧和画面来验证。超过一个镜头先给用户看。
2. **按规范布局**：一条序列一个文件夹，每个镜头一个 Level Sequence，母序列只负责播放各镜头（见“命名与目录”）。
3. **每镜一份计划，母序列一份计划**，先离线校验：`python scripts/sequence_plan_apply.py plan.json`。
   错误全部修掉，警告逐条看。母序列计划里同时写 `playback`（时钟、求值、结束状态）和 `player`（播放器蓝图）。
4. **看编辑器节奏**：失焦且开着“后台时降低 CPU 占用”时每次调用约 0.33 秒，关掉约 0.02 秒，构建器会给出提示。
   征得用户同意后可加 `--unthrottle`（见“调用耗时”）。
5. **后台构建**，先镜头后母序列：
   `python scripts/sequence_plan_apply.py plan.json --execute --project <项目> --out <会话目录>`。
   优先写到新路径；替换已有资产必须 `--replace --backup-path /Game/.../LS_Backup --save`，先复制、保存并校验备份。
   相似镜头用 `AssetTools.duplicate` 复制再改关键帧更省。
6. **不开界面先看构图**：`sequence_preview.py` 从每个摄像机首末关键帧的位姿截关卡视口，
   回答“摄像机是否对着场景、有没有东西挡住”。它用的是视口视场角，也看不到序列里的生成物。
7. **巡检**：`sequence_inspect.py <母序列> --strict --recursive --player <播放器蓝图>`，结果必须通过，或逐条说明剩余项。
8. **求值验证**（用户要求界面流程时）：`sequence_sample.py` 按计划核对位置、俯仰/偏航/滚转、焦距、手动对焦和光圈。
   逐个镜头采样；给它母序列时它不会进入各镜头，会把镜头列在未验证项里。
9. **视觉问题用画面回答**：界面流程里最快的构图检查是把视口锁到镜头切换再截图（用每个摄像机的真实镜头，含生成物）；
   需要成片时用 `sequence_render.py`，并写明这批帧要回答什么问题。
10. **接入游戏**：在播放器蓝图上连好触发和 `OnStop`/`OnFinished` 处理，在 PIE 里运行，按运行时用例验收。
11. **交付**：序列路径、镜头表、验证数字、画面结论、播放方式、遗留问题和保存状态。用户没要求就不保存（`--save`）。

修改已有序列时直接用 MCP 工具：先巡检，只改指定的轨道和片段，再巡检一次。按标签找摄像机（`find_binding_by_tag`），
构建器会用计划里的 `id` 给每个摄像机和生成物打标签。

## 命名与目录

项目已有规范时照项目的来（先看现有过场的目录和命名）。没有时用这套布局：

```text
/Game/Cinematics/<SeqCode>_<Name>/                 例：SEQ010_Intro，一条序列一个文件夹
    LS_<SeqCode>_<Name>_Master                     只播放各镜头；淡入淡出、音频、事件放这里
    Shots/
        LS_<SeqCode>_<Name>_SH0010                 每个镜头一个 Level Sequence
        LS_<SeqCode>_<Name>_SH0020
    Blueprints/
        BP_<SeqCode>_<Name>_Player                 播放母序列的 LevelSequenceActor 蓝图
    Animations/   Audio/                           只放属于这条序列的资源
```

- **编号**：序列 `SEQ010`、`SEQ020`；镜头 `SH0010`、`SH0020`。步长 10，方便插入 `SH0015` 而不改邻居；补零，不复用退役编号。
- **前缀**：`LS_` 关卡序列、`BP_` 蓝图（播放器 `BP_<SeqCode>_<Name>_Player`，单独的触发体 `BP_<SeqCode>_<Name>_Trigger`）、
  `AS_` 动画序列、`CR_` Control Rig。资产名用 ASCII、不带空格；中文放在显示名和注释里。
- **摄像机**（绑定显示名）：`CAM_<镜号>_<字母>_<景别>`，例如 `CAM_SH0010_A_Wide`。计划里的 `id`（`A_Wide`）成为绑定标签，
  后续编辑和运行时替换都靠它。
- **序列内部**：摄像机放 `Cameras` 文件夹，角色 `Characters`，道具 `Props`，特效 `FX`。只为镜头存在的东西用生成物（Spawnable），
  必须移动真实关卡 Actor 时才用占有物（Possessable）。
- **一镜一序列**：摄像机和镜头切换都放在镜头序列里。母序列里一旦有镜头切换轨，就会抢走各镜头的视角。
- **帧率与范围**：所有镜头用母序列的显示帧率；镜头的播放范围从 0 开始、等于镜头长度，由母序列的镜头段决定放在哪里。
- **测试资产**：放在单独的临时根目录 `/Game/_Temp_<用途>/` 下并重复上述结构，没要求不保存，用完删除（先资产后文件夹），
  并与第一次写入前记下的基线（资产列表、文件夹列表、地图脏状态、打开的编辑器）比对。

## 镜头语法

- 先建立再推近：广角 18–28 mm 交代空间，中景 35–50 mm 表现动作，特写 70–135 mm 强调。长焦压缩空间，短焦夸大纵深。
- 正常镜头 2–6 秒；短于 1.5 秒只用于刻意的冲击剪辑。
- 运动要有动机，缓入缓出（cubic 关键帧），每个镜头一个主要运动；没有动机的漂移看起来像失误。
- 两个主体之间遵守 180° 轴线；在动作或视线上切。
- 主体偏离中心放在三分线上，运动方向前方留空间；整个镜头主体都在画内（首、中、末帧都要看）。
- 对焦主体；大光圈 f/1.8–2.8 只用于特写，广角用 f/4–8 保持空间清楚。
- 每个摄像机一个固定镜头是常态，也是后台构建写入的方式；变焦和移焦是刻意的运动，需要界面流程。
- 开头 0.3–0.7 秒从黑场淡入；回到游戏的序列结尾淡出。

## 计划文件要点

完整字段见 [镜头计划格式](../../skills/ue5.8/unreal-sequencer/references/shot-plan.md)。时间写秒（`time`、`start`、`end`、`seconds`）
或显示帧（`frame`、`start_frame`、`end_frame`），秒按序列帧率换算。

| 段 | 内容 |
|---|---|
| `sequence` | 路径（应以 `LS_` 开头）、`fps`、`seconds` 或 `end_frame`（终点不含） |
| `cameras[]` | 每个变成一个生成式电影摄像机：`id`（也是标签）、`label`、插值、`aim`（`bounds`/`pivot`）、镜头参数、`keys[]`（位置 + 旋转或 `look_at`） |
| `spawnables[]` | 只存在于序列里的角色和道具：`skeletal_mesh` 或 `static_mesh` 二选一、`keys[]`、骨骼角色的一段 `animation`、`aim_height` |
| `shots[]` | 本序列内的镜头切换：`camera`、`start`、`end`；重叠是错误，空档是警告（会露出游戏相机） |
| `subsequences[]` | 母序列的镜头轨：已有镜头序列、在母序列里的起止、`offset`（从镜头内部第几秒开始）、`loop` |
| `audio[]`、`fade[]` | 音频段；淡入淡出关键帧（1 = 黑，0 = 清） |
| `playback` | `evaluation`、`clock`、`completion`，全部写入并回读 |
| `player` | 播放器蓝图路径和播放设置 |
| `actors[]` | 关卡 Actor（按精确标签），只有界面构建器支持，且不能和 `spawnables` 同时用 |

母序列计划示例：

```json
{
  "sequence": {"path": "/Game/Cinematics/SEQ010_Intro/LS_SEQ010_Intro_Master", "fps": 30},
  "subsequences": [
    {"sequence": "/Game/Cinematics/SEQ010_Intro/Shots/LS_SEQ010_Intro_SH0010", "start": 0, "end": 8},
    {"sequence": "/Game/Cinematics/SEQ010_Intro/Shots/LS_SEQ010_Intro_SH0020", "start": 8, "end": 14, "offset": 0.5}
  ],
  "fade": [{"time": 0, "value": 1.0}, {"time": 0.5, "value": 0.0}],
  "playback": {"evaluation": "with_sub_frames", "clock": "tick", "completion": "restore_state"},
  "player": {"path": "/Game/Cinematics/SEQ010_Intro/Blueprints/BP_SEQ010_Intro_Player",
             "disable_movement": true, "disable_look": true, "hide_hud": true, "loop": 0,
             "finish": "restore_state"}
}
```

几条容易忽略的规则：

- `look_at` 和 `"focus": "auto"` 按构建时的包围盒或枢轴算一次，不是实时追踪。`look_at` 写生成物的 `id` 时，
  按计划里该关键帧时刻它所在的位置瞄准，所以摄像机可以跟拍移动的角色；`aim_height` 补上角色枢轴在脚底的高度差。
- 连续的偏航角会自动展开，cubic 插值不会绕远路转一圈。
- 帧率保留有理数：`"30000/1001"` 是 NTSC，`29.97` 就是 2997/100，两者不同。
- 片段终点不含，最后一个可见帧是 `end-1`；放在 `end` 的键只影响插值。
- `--out` 写出 `apply-report.json`：每个绑定的 GUID、解析后的关键帧、标签、模板、回读的镜头参数和网格体、
  镜头切换是否绑定、子序列偏移（帧和 tick）、`playback` 每项的值和实际生效的参数、播放器回读、节流状态、耗时和调用次数。
  `sequence_sample.py --apply-report` 用它来核对。

## 游戏里怎么播放

序列做出来只完成了一半：游戏还需要一个播放它的东西、一个开始的时机、播放设置，以及结束时确定的状态。
详见 [播放控制](../../skills/ue5.8/unreal-sequencer/references/playback-control.md)。

### 播放器蓝图

播放器是 `LevelSequenceActor` 的蓝图子类，播放设置作为类默认值保存，不需要改关卡。计划里的 `player{}` 依次执行
`BlueprintTools.create` → `ObjectTools.set_properties`（作用于蓝图的类默认对象）→ 编译 → 回读比对。已有的播放器不会被覆盖，
因为它可能已经放进关卡并被引用。

| 计划字段 | 引擎属性 | 含义 |
|---|---|---|
| `auto_play` | `bAutoPlay` | 开始游戏时自动播放 |
| `loop` | `loopCount.value` | 0 播一次，n 额外重复 n 次，-1 无限循环 |
| `play_rate` | `playRate` | 播放速度倍率 |
| `start_offset` | `startTime` | 从播放范围内第几秒开始 |
| `random_start` | `bRandomStartTime` | 随机起点 |
| `disable_movement` / `disable_look` | `bDisableMovementInput` / `bDisableLookAtInput` | 锁定移动/视角输入 |
| `hide_player` / `hide_hud` | `bHidePlayer` / `bHideHud` | 隐藏玩家角色/HUD |
| `disable_camera_cuts` | `bDisableCameraCuts` | 不接管视角 |
| `pause_at_end` | `bPauseAtEnd` | 播完停在最后一帧 |
| `finish` | `finishCompletionStateOverride` | `restore_state` / `keep_state` 强制作用于结束时仍在生效的片段；`none` 不干预 |
| `replicate` | `bReplicatePlayback` | 网络同步播放 |

没写的字段保持引擎默认（不自动播放、播一次、速率 1、什么都不锁）。UE 5.8 没有 `bRestoreState` 开关，
关卡复原靠各片段的 When Finished 加上 `finishCompletionStateOverride`。把播放器放进关卡会让关卡变脏，
只在用户要求时、放进用户指定的关卡。

### 从蓝图开始和结束

节点目录里有完整的播放器 API（中文编辑器显示为 `Sequencer|播放器|...`）：

- 控制：`Play`、`PlayReverse`、`PlayLooping`、`PlayTo`、`Pause`、`Stop`、`StopatCurrentTime`、`GotoEndandStop`、`Scrub`、
  `SetPlaybackPosition`、`SetPlayRate`、`SetPlayRange(Frames)`、`ChangePlaybackDirection`、`IsPlaying`、`IsPaused`、`GetCurrentTime`、`GetDuration`。
- 事件：`BindEventtoOnFinished`、`OnStop`、`OnPlay`、`OnPause`、`OnPlayReverse`、`OnCameraCut`（以及 Assign / Unbind 变体）。
  绑定节点的委托输入针脚名是 `Delegate`，不是 `Event`。
- 运行时替换绑定：`SetBindingbyTag`、`AddBindingbyTag`、`FindBindingbyTag`、`ResetBindings`。构建器给每个摄像机和生成物打了标签，
  游戏可以按标签换上自己的 Actor。
- 代码里生成播放器：`CreateLevelSequencePlayer`；Actor 自带的播放器用变量 getter `变量|回放|获取SequencePlayer`。

结束顺序（`MovieSceneSequencePlayer.cpp`，并在 PIE 中实测）：

| 情况 | 触发的事件 |
|---|---|
| 自然播完 | `OnStop`，然后 `OnFinished` |
| 开了 `pause_at_end` | `OnPause`，然后 `OnFinished` |
| 显式调用 `Stop` | 只有 `OnStop` |

每种退出都必须执行的清理放在 `OnStop`（开了 `pause_at_end` 时 `OnFinished` 里也要放，因为不会发生 Stop）；
属于“看完了过场”的逻辑放在 `OnFinished`。蓝图编译通过不代表能播，要在 PIE 里跑。

### 求值方式与时钟

Epic 的 `set_evaluation_type` 和 `set_clock_source` 在 UE 5.8.4 上设错值，而且无论结果都返回 true（工具源码里的名称映射错位）：

| 传入 | `set_evaluation_type` 实际设成 | | 传入 | `set_clock_source` 实际设成 |
|---|---|---|---|---|
| `FRAME_LOCKED` | WithSubFrames | | `TICK`、`PLATFORM`、`AUDIO` | 与名称一致 |
| `WITH_SUB_FRAMES` | FrameLocked | | `TIMECODE` | RelativeTimecode |
| 其他任意值 | FrameLocked | | `CUSTOM` | Timecode |
| | | | `RELATIVE_TIMECODE` 及其他任意值 | Tick |

PlayEveryFrame 和 Custom 时钟根本设不上。`Editor.call` 拒绝直接调用这两个 setter；`Editor.set_evaluation_type` / `set_clock_source`
先试文档里的名称（引擎修好后仍能用），回读，再试能生效的参数，都不行就恢复原值。getter 是对的；ObjectTools 读写不到这两个属性，
没有第二条路线。

- **时钟**：只有 `Tick` 跟随世界时钟，随游戏暂停、受时间膨胀影响；`Platform`、`Audio` 和时间码时钟在游戏暂停时继续走。
  只有根序列的时钟生效，镜头自己的时钟在母序列里被忽略。新建序列的默认时钟取项目设置（引擎默认 Tick），
  但测试工程里新建出来的是 Platform，所以要读，不要假设。
- **求值方式**：`WithSubFrames`（默认）在帧之间也求值；`FrameLocked` 对齐到整显示帧，对逐帧精确的效果和部分网络场景有意义。

### 结束状态（When Finished）

每个片段都有 When Finished（`evalOptions.completionMode`）：**Keep State** 保留最后一帧的状态，**Restore State** 恢复原状，
**Project Default** 用序列的 `DefaultCompletionMode`（`BaseEngine.ini` 里 Level Sequence 是 RestoreState）。
播放器的 `finishCompletionStateOverride` 只作用于**序列结束时仍在生效**的片段，提前结束的片段保持自己的设置。

Keep State 在以下情况会残留到序列结束之后：

- 淡入淡出轨：屏幕一直黑着；
- 生成轨：生成的摄像机或角色留在关卡里；
- 镜头切换轨：视角可能停在序列的摄像机上；
- 关卡 Actor（占有物）：门一直开着，角色停在序列结束的位置。

`playback.completion` 给一条序列的所有片段（包括生成片段）设同一个模式；需要不同模式的片段用 `Editor.set_completion_mode` 单独设。

### 母序列里的镜头

镜头段的 `parameters` 里有 `startFrameOffset`、`endFrameOffset`、`bCanLoop`、`firstLoopStartFrameOffset`、`timeScale`、`hierarchicalBias`。

- `startFrameOffset` 按**镜头序列的 tick 分辨率**计数，不是帧：30 fps、24000 tick 时 15 帧 = 12000。计划里的 `offset` 由
  `Editor.set_shot_offset` 换算并回读。会跳过整个镜头的偏移在写入前就被拒绝（除非 `loop` 为 true）。
- `loop` 让镜头段比镜头长时循环播放镜头序列。
- `timeScale` 是时间扭曲变体，ObjectTools 写不进去。变速镜头要在 Sequencer 里设，巡检会报出非 1.0 的缩放（`shot_time_scale`）。

### 事件轨（缺口）

能建事件轨及其触发段、重复段，也能用 ObjectTools 读写轨道设置 `eventPosition`（`AtStartOfEvaluation` / `AtEndOfEvaluation` / `AfterSpawn`）
和 `bFireEventsWhenForwards/Backwards`（跳过关键帧时是否触发）。但仅此而已：

- 触发段的关键帧存在事件通道里，ObjectTools 看不到，关键帧工具只报出一个名为 `None` 的通道，写不了触发时间。
- 事件通过 `weakEndpoint` 调用序列导演蓝图里的函数，导演蓝图在 MCP 中不可达。

所以 MCP 建出来的事件轨什么都不会触发。带关键帧的事件由用户在 Sequencer 里做，在 PIE 里验证，巡检对每条事件轨都报 `event_track`。
某个节拍必须通知游戏而又不能用界面时：让一个镜头在这个节拍结束，响应其播放器的 `OnFinished`，或者直接由播放器蓝图驱动。

### 条件

`SequencerConditionTools.set_track_condition` / `set_section_condition` / `set_track_row_condition` 接受条件类路径，例如
`/Script/MovieSceneTracks.MovieScenePlatformCondition`。条件对象出现在轨道或片段的 `conditionContainer` 里，
它自己的属性（`validPlatforms`、`bInvert`、`bEditorForceTrue`）用 ObjectTools 写。开了 `bEditorForceTrue` 时条件在编辑器里永远成立，
编辑器里的检查证明不了运行时结果，巡检会警告 `condition_forced_in_editor`。

### 编辑器时间轴控制

`play`、`pause`、`play_to`、`set_playhead_frame`、`set_playback_speed`、`set_loop_mode`、`force_evaluate`、`set_camera_lock`
控制的是编辑器里打开的 Sequencer 标签页，需要打开时间轴，只属于用户要求的界面流程。它们碰不到游戏里的播放器，
也证明不了游戏内表现。`sequence_sample.py` 用播放头采样后会恢复用户的速度和循环模式。

## 检查与验收

### 巡检规则

`sequence_inspect.py` 只读，不打开时间轴。`--recursive` 跟进镜头段，`--player` 读取播放器蓝图并一起检查。
没开 Python Remote Execution 时仍报告 MCP 能读到的结构，并说明哪些读不到（`metadata_unavailable`）。

| 规则 | 级别 | 含义 |
|---|---|---|
| `shot_without_sequence` | 错误 | 镜头段没有指定序列 |
| `cut_without_camera` | 错误 | 镜头切换没有绑定本序列里的摄像机 |
| `cut_overlap` | 错误 | 镜头切换重叠 |
| `animation_missing` | 错误 | 骨骼动画段没有动画 |
| `player_sequence_mismatch` | 错误 | 播放器播放的是另一条序列 |
| `player_unreadable` | 错误 | 播放器蓝图读不到（路径错或不是 LevelSequenceActor） |
| `shot_gap` / `shot_overlap` | 警告 | 母序列镜头之间有空档/重叠 |
| `cut_gap` | 警告 | 镜头切换之间有空档（会露出游戏相机） |
| `shot_unbounded` / `cut_unbounded` | 警告 | 镜头段/镜头切换的范围是开放的 |
| `no_camera_cuts` | 警告 | 有摄像机但没有镜头切换轨，序列永远不接管视角 |
| `unused_camera` | 警告 | 摄像机从未被切到 |
| `empty_track` / `empty_section` | 警告 | 空轨道/长度为零的片段 |
| `clock_ignores_pause` | 警告 | 根序列时钟不是 Tick，游戏暂停时继续播 |
| `keep_state` | 警告 | 淡入淡出、生成、镜头切换或关卡 Actor 片段是 Keep State，且播放器没有强制恢复 |
| `condition_forced_in_editor` | 警告 | 条件在编辑器里被强制为真 |
| `key_outside_range` | 信息 | 关键帧在片段范围之外 |
| `event_track` | 信息 | 有事件轨，内容 MCP 读不到 |
| `shot_time_scale` | 信息 | 镜头时间缩放不是 1.0 |
| `metadata_unavailable` | 信息 | 绑定类、骨骼动画资产、单侧范围没读到（需 Remote Execution） |

离线校验计划时还有：`naming`（序列名不以 `LS_` 开头）、`background_unsupported`、`mixed_master`（母序列既有镜头切换又有子序列）、
`clock_on_shot`、`player_on_shot`（时钟或播放器写在镜头计划里）、`subsequence_offset`、`player_field`、`player_path` 等。

### 证据分级

结构检查、求值采样、画面、PIE 运行和正式渲染是不同的验收，各自证明不同的事，不能互相代替：

| 证据 | 工具 | 能证明 | 不能证明 |
|---|---|---|---|
| 结构与回读 | 构建报告、`sequence_inspect.py` | 绑定、关键帧数量、镜头切换绑定、模板镜头参数、镜头段、播放设置 | 求值后的画面 |
| 后台预览 | `sequence_preview.py` | 摄像机是否对着场景、关卡是否挡住视线 | 镜头视场角、序列里的生成物 |
| 求值采样 | `sequence_sample.py`（界面） | 位置、旋转（含滚转）、焦距、手动对焦、光圈 | 游戏实际使用的相机、事件、淡入淡出 |
| 锁定镜头截图 | `set_camera_lock` + `CaptureViewport`（界面） | 真实镜头框图，含生成物，视场角与焦距一致 | 淡入淡出；编辑器图标也会入画 |
| 旧版渲染 | `sequence_render.py`（界面） | 指定帧的成像 | 不是 Movie Render Queue / Movie Render Graph 正式出片 |
| PIE 运行 | `StartPIE` + 日志 | 触发、`OnStop`/`OnFinished` 顺序、实际时长 | 需要游戏输入的路径（如跳过） |

采样没有检查项时只算“已收集”，不算通过。后台构建在采样前只有结构和回读证据，交付时要说明是哪一种。

### 运行时验收用例

见 [运行时验收](../../skills/ue5.8/unreal-sequencer/references/runtime-acceptance.md)：

- **SEQ.Gameplay.Exit**：分别测试自然播完、显式 Stop、跳过/跳到结尾、拥有者销毁和功能自身的中止路径，以及播放中再次触发；
  每种退出后检查相机、输入、移动状态，只派发一次清理，没有残留的过场角色、输入锁或重复播放器。
- **SEQ.Events.Once**：每个游戏事件有稳定的节拍 ID；正常播放、跳过、循环、倒放分别测，记录时间、接收者和次数。
  事件轨的关键帧 MCP 读不到，这个用例是事件存在且会触发的唯一证据。不要为了采样摄像机去拖动带副作用的正式序列。
- **SEQ.Bindings.Lifetime**：生成物的首个可见帧、切换边界、结束和重播；占有物的引用、变换和动画模式复原；
  骨骼动画的网格体/骨架、动画时间、根运动和回到动画蓝图。
- **SEQ.Time.Hierarchy**：根序列帧率和 tick 分辨率、每个镜头的偏移（tick）和时间缩放、根时钟；采样首帧、中间帧、末帧（`end-1`）
  和每个切换边界，检查 cubic 过冲、旋转缠绕、遮挡和主体出画。
- **SEQ.Render.Output**：旧版预览要求完成回调加上本次运行目录里解码正常、尺寸正确的 PNG；超时等于完成状态未知。
  正式出片走 MRQ/MRG，需要单独发现接口并单独验收。

## UE 5.8.4 实测的坑

- **单位**：通用 Sequencer/关键帧工具按显示帧计（`set_section_range`、`add_key_float`、`get_keys`、`set_playhead_frame`），
  与 24000 的 tick 分辨率无关；镜头段偏移按 tick；Control Rig、导入导出和渲染接口各自核对。
- **后台生成物**：没打开目标时间轴时，`add_spawnable_from_class` 返回零 GUID 和 `sequence: "None"`，什么都没写，
  之后的 setter 返回 true 也证明不了什么。`add_spawnable_from_instance(sequence, 类默认对象)` 才真正创建生成物和生成轨。
  `Editor.add_spawnable_from_class` 先试类工具、确认空代理和清单不变后再用实例工具，并回读清单；异常或超时不重试。
  这个实例接口包的是 5.5 起已弃用的序列扩展，升级引擎后要复查。
- **后台镜头参数是静态的**：摄像机模板是 `<序列>:MovieScene_0.Default__CineCameraActor_<N>`，焦距、光圈、手动对焦用 ObjectTools
  写到它的 `CameraComponent` 并回读（`Editor.set_template_lens`）。没有工具能从绑定找到模板，所以只有逐个创建摄像机的构建器能认领模板。
  镜头参数动画需要 `create_camera` 在打开的时间轴里建出的组件属性轨。
- **属性轨不能穿过对象指针**：在摄像机 Actor 绑定上建路径为 `CameraComponent.CurrentFocalLength` 的浮点轨，焦距不会变，
  关键帧值被写进 Actor 的组件指针字段，序列关闭时编辑器崩溃（`EXCEPTION_ACCESS_VIOLATION`）。属性轨要放在拥有该属性的绑定上（组件属性放组件绑定），
  点分路径只能穿过结构体属性，如 `FocusSettings.ManualFocusDistance`。`Editor.call` 拒绝所有点分路径，
  核实过的结构体路径走 `Editor.set_struct_property_path`。已含这种轨道的序列不要打开，先用 `remove_track` 删掉。
- **求值方式和时钟的 setter 设错值**：见上文表格，只用 `Editor` 包装函数。
- **镜头切换绑定**：`set_camera_cut_binding` 写入前就报错（`call() takes at most 0 arguments`）。`Editor.bind_camera_cuts` 用
  `get_binding_id` 取完整 ID，经 ObjectTools 写 `cameraBindingId` 并回读 `guid`、`sequenceId`、`resolveParentIndex` 三项；只比 GUID 不够。
- **镜头段的序列**：没有专门的 setter，`Editor.add_shot_section` 经 ObjectTools 写 `subSequence` 并回读。
- **改名后找不到**：`set_binding_name` 改过名的绑定，`find_binding_by_name` 返回零代理。用标签（`tag_binding` / `find_binding_by_tag`）。
- **通道名**：`Location.X/Y/Z`、`Rotation.X` = 滚转、`.Y` = 俯仰、`.Z` = 偏航；浮点属性段只有一个通道，名字是 `"None"`（不是 `Value`）。
- **关卡 Actor 的变换默认值**：新变换段里没打键的通道按默认值求值（旋转 0、缩放 1），Actor 会被转歪或缩放。打键前先把每个通道的默认值设为当前变换。
- **片段范围**：默认值因片段类而异，Fade 可能是无界的；需要时显式设置范围。在无界片段上 `get_section_range` 报“没有起始帧”是正常的。
- **界面工具自带的轨道**：`create_camera` 会顺带建镜头切换段、生成轨和三条属性轨（`CurrentFocalLength`、`ManualFocusDistance`、`CurrentAperture`）；
  `add_actors` 会给骨骼 Actor 建一条空动画轨。复用它们，不要重复添加（重复的属性轨被覆盖、重复的动画轨留空）。
  `Editor.animation_section` 会复用已有的动画轨和片段。
- **骨骼角色的动画模式**：界面构建或求值后，被驱动的关卡 `SkeletalMeshActor` 的 `animationMode` 停在 `AnimationCustomMode`（4 次中 4 次），
  变换会恢复但这个不会，而且关卡不一定被标脏。保存关卡前读出来，与类默认值（`AnimationBlueprint`）或事先读到的值比对并改回。
- **`create_level_sequence` 会删除同路径已有资产**：写到候选路径；替换必须先有已保存并校验的备份。
- **批量写键**：一个 ProgrammaticToolset 脚本最多 300 个键；脚本中途失败会保留已写入的部分，不要重放，先回读通道再决定。
- **旧版渲染**：默认 24 fps，需要预热帧；成功以完成回调加上新生成、能解码的 PNG 为准，超时表示状态未知。

## 调用耗时

| 场景 | 节流开（失焦降 CPU） | 节流关 |
|---|---|---|
| 单次调用 | 0.333 秒 | 0.024 秒 |
| 同一计划（两个摄像机、48 个键） | 34.9 秒 | 4.7 秒 |
| 端到端一个镜头计划 | 47.3 秒 | 7.4 秒 |
| 30 个键逐个调用 / 一个脚本 | 10.0 秒 / 8.0 秒 | 0.86 秒 / — |
| 整个摄像机（36 次调用）一个脚本 | — | 0.33 秒 |

脚本只省 HTTP 往返，不省编辑器 tick，所以节流开着时批量的收益很小。`--unthrottle` 在构建期间关掉
`bThrottleCPUWhenNotForeground`、结束后恢复并回读。这个偏好会立即写进用户全局的
`%LOCALAPPDATA%/UnrealEngine/<版本>/Saved/Config/WindowsEditor/EditorSettings.ini`，影响该引擎版本的所有项目，
所以必须征得用户同意。构建崩溃或被杀时偏好会停在关闭状态；脚本事先写了恢复标记（`throttle-restore.json`），
下一次运行会自动改回并报告 `recovered`。崩溃后仍要检查一下 ini。

## 已知缺口与替代方案

| 缺口 | 替代方案 |
|---|---|
| `add_spawnable_from_class` 需要打开的时间轴 | `add_spawnable_from_instance` + 类默认对象（`Editor.add_spawnable_from_class`） |
| 关卡 Actor 绑定没有后台路线（`add_actors` 需要时间轴） | 用户要求时走界面流程；只需在镜头里出现的角色和道具改用生成物 |
| 镜头参数动画没有后台路线 | 后台写静态镜头参数；动画走界面流程。不要用点分路径从 Actor 绑定够到组件 |
| `set_camera_cut_binding` 写入前报错，也没有读切换摄像机的 getter | ObjectTools 读写完整 `cameraBindingId`（`Editor.bind_camera_cuts`、巡检） |
| 没有设镜头段序列和起始偏移的工具 | ObjectTools 写 `subSequence` 和 `parameters.startFrameOffset`（按 tick） |
| 镜头段 `timeScale` 不可写 | 在 Sequencer 里设，巡检报告非 1.0 的值 |
| 求值方式/时钟 setter 设错值 | `Editor` 包装函数；PlayEveryFrame 和 Custom 时钟没有路线 |
| 事件轨关键帧和目标函数写不进去，导演蓝图不可达 | 用户在 Sequencer 里做，PIE 验证；或用播放器 `OnFinished` / 播放器蓝图驱动节拍 |
| 没有创建或配置游戏播放器的工具 | `LevelSequenceActor` 蓝图子类 + ObjectTools 写类默认值（`Editor.create_player`） |
| MCP 不能在 PIE 世界里调用蓝图函数 | 跳过等路径需要游戏输入或另一个 Actor 触发 |
| 绑定类、骨骼动画资产、单侧范围没有 getter | 开了 Remote Execution 时巡检用官方 Python 读；否则报 `metadata_unavailable` |
| 没有通用渲染工具 | `sequence_render.py` 用已弃用的旧版捕获，只做预览；正式出片单独走 MRQ/MRG |

## 实测记录

全部在 UE 5.8.4 的一次性测试工程里进行，没有动正式项目。

- **2026-11-25 崩溃隔离**：属性路径穿过对象指针导致 4 次崩溃，其中 3 次刻意复现；逐项排除了生成物、镜头切换、模板写入、
  动画段、音频和事件段等可疑项，定位到 `TrackInstancePropertyBindings.cpp` 的 `ResolvePropertyRecursive`。
- **2026-11-26 端到端**：两个后台镜头（各含两个摄像机、一个角色、一个道具和音频）加一个母序列（两个镜头段、淡入淡出、音频）；
  递归巡检通过，一个镜头的 11 项采样全部通过，没有崩溃。
- **2026-11-30 播放控制审计**：发现求值方式/时钟 setter 错值、镜头偏移按 tick、事件轨只能建空壳、播放器可以用蓝图子类配置。
  修复后实测：第二个镜头偏移 0.5 秒 → 15 帧 → 12000 tick 回读一致；母序列 58 次调用 18.7 秒（节流开）；播放器创建、编译、回读一致；
  巡检只在没有恢复型播放器时报 Keep State 淡入淡出。
- **2026-11-30 SEQ100 全功能演示**：58 秒、30 fps，8 个镜头 + 母序列 + 播放器蓝图，放在 `/Game/_Temp_SequenceShowcase/` 下，作为保留交付物。

| 镜头 | 母序列帧 | 演示的功能 |
|---|---|---|
| SH0010 建立 | 0–240 | 后台构建、生成摄像机、`look_at` 世界点和角色、自动对焦、音效 |
| SH0020 行走 | 240–480 | 线性插值、生成角色 + 行走动画、静态道具、同一摄像机两次切入 |
| SH0030 慢跑 | 480–660 | 半圈环绕（7 个键）、85 mm f/1.8 浅景深 |
| SH0040 会面 | 660–900 | 两个生成角色、180° 轴线、跟随移动角色的 `look_at` |
| SH0050 大门 | 900–1140 | **界面构建**：驱动关卡里的门、升降台和骨骼角色，推拉变焦 24→59 mm，焦点转移 237→470 cm |
| SH0060 对练 | 1140–1320 | 五机位 1 秒快切、constant 插值、手持抖动、4 个音效 |
| SH0070 腾跃 | 1320–1500 | 母序列偏移 1 秒（跳过开头特写）、三次插值弧线 |
| SH0080 收尾 | 1500–1740 | 母序列循环：8 秒的段播放 4 秒环绕镜头两遍 |

母序列：开头 1 秒淡入、结尾 1 秒淡出、结尾提示音，音频轨加了只在 Windows 生效的平台条件，8 个镜头起点标记；
`playback` 为 WithSubFrames、Tick 时钟、10 个片段 Restore State；播放器锁移动和视角、隐藏玩家和 HUD、结束时强制恢复；
播放器图表为 BeginPlay → 绑定 OnStop/OnFinished → Play，自定义事件 SkipCinematic → GotoEndandStop，全部用 PrintString 写日志。

验证结果：递归严格巡检 9 条序列通过；31 帧锁定镜头截图的视场角与焦距一致，据此改了三轮构图（SH0050 重新设计、
SH0040 重新走位、SH0060 过肩改 50 mm）；PIE 中先打印 BeginPlay，57.6 秒后同一帧依次触发 OnStop、OnFinished
（编辑器节流下 PIE 只有 3 fps，Tick 时钟仍按真实时间走）。未验证：SkipCinematic（MCP 无法在 PIE 中调用蓝图函数）、
淡入淡出和音频在游戏画面里的效果、平台条件在非 Windows 平台上的表现。

过程中发现并修进技能的问题：`add_actors` 自带的空动画轨导致重复轨道（新增 `Editor.animation_section`）；
界面求值后骨骼角色停在 `AnimationCustomMode`（文档要求保存前复原）；`capture_viewport` 不带位姿时被 `CaptureViewport` 拒绝
（先用 `GetCameraTransform` 读当前相机）；锁定镜头截图可以得到真实镜头框图（写入文档）。
已知局限：没有事件轨、没有慢动作（`timeScale` 不可写）、蓝图中文注释框需要 Remote Execution（该工程未开）、
每个生成角色只能有一段动画。

## 脚本与命令

在 `skills/ue5.8/unreal-sequencer/` 下运行；Pillow 相关的画面检查先 `pip install -r requirements.txt`。

| 脚本 | 用途 | 是否需要界面 |
|---|---|---|
| `sequence_plan_apply.py` | 校验计划；`--execute` 构建，含播放设置和播放器蓝图（`--unthrottle`、`--no-batch`、`--replace --backup-path --save`、`--out`） | 默认后台；`--allow-editor-ui` 走界面构建器 |
| `sequence_inspect.py` | 只读结构、播放设置报告和巡检（`--strict`、`--recursive`、`--player`） | 否 |
| `sequence_preview.py` | 从摄像机关键帧位姿截关卡视口（`--all-keys` 截全部关键帧） | 否 |
| `sequence_sample.py` | 求值指定帧，记录状态并与计划比对（`--frames`、`--apply-report`） | 是 |
| `sequence_render.py` | 为一个具体的视觉问题输出 PNG 帧（`--frames` 或 `--range`、`--question`、`--size`、`--preroll`） | 是 |
| `test_*.py` | 离线测试：`python -m unittest discover -s scripts -p "test_*.py"` | 否 |

```powershell
python scripts/sequence_plan_apply.py plan.json
python scripts/sequence_plan_apply.py plan.json --execute --project <完整项目路径> --out <会话目录>
python scripts/sequence_preview.py --apply-report <会话目录>/apply-report.json --project <完整项目路径> --out <会话目录>/preview
python scripts/sequence_inspect.py /Game/Cinematics/SEQ010_Intro/LS_SEQ010_Intro_Master --recursive --strict --player /Game/Cinematics/SEQ010_Intro/Blueprints/BP_SEQ010_Intro_Player --project <完整项目路径> --out <会话目录>/inspect
python scripts/sequence_sample.py /Game/Cinematics/SEQ010_Intro/Shots/LS_SEQ010_Intro_SH0010 --allow-editor-ui --project <完整项目路径> --apply-report <会话目录>/apply-report.json --out <会话目录>/sample
python scripts/sequence_render.py /Game/Cinematics/SEQ010_Intro/Shots/LS_SEQ010_Intro_SH0010 --allow-editor-ui --project <完整项目路径> --frames 30,100 --question "主角是否始终在画内" --out <会话目录>/render
```

带 `--allow-editor-ui` 的两条只在用户明确要求界面流程时使用。使用 `--save` 的脚本只在明确选择保存时保存；
直接编辑时记录目标包的实际保存状态。

## 调用示例

```text
$unreal-sequencer 把这段演出整理成 20 秒：花间引入、跟随行走、停步近景、越肩拉远。
后台操作，保留原序列，检查相机遮挡、步幅与位移、动作过渡和结束后的状态恢复。
```

```text
$unreal-sequencer 给 SEQ010 做播放器：进入触发区开始播，锁移动和视角、隐藏 HUD，随游戏暂停，
播完恢复关卡并打日志；在 PIE 里验证开始和结束事件。
```

## 参考文档

| 需要 | 文档 |
|---|---|
| 工作流和必须遵守的规则 | [SKILL.md](../../skills/ue5.8/unreal-sequencer/SKILL.md) |
| 工具清单、实测行为、后台与界面配方、缺口、崩溃分析 | [Sequencer MCP 工具集](../../skills/ue5.8/unreal-sequencer/references/sequencer-mcp-toolsets.md) |
| 计划 JSON 全部字段、构建模式、输出报告 | [镜头计划格式](../../skills/ue5.8/unreal-sequencer/references/shot-plan.md) |
| 简报、命名与目录、镜头语法、证据、游戏集成、交付清单 | [过场交付规范](../../skills/ue5.8/unreal-sequencer/references/cinematic-delivery-standards.md) |
| 播放器、触发、时钟、结束状态、镜头偏移、事件、条件 | [播放控制](../../skills/ue5.8/unreal-sequencer/references/playback-control.md) |
| 运行时验收用例 | [运行时验收](../../skills/ue5.8/unreal-sequencer/references/runtime-acceptance.md) |

组合与安装见 [UE 技能总览](ue-skills-overview.md)。
