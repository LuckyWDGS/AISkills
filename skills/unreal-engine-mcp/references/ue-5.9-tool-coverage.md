# UE 5.9 MCP：技能升级与尚缺流程

针对 5.9.0 Preview / CL 60351404；对照 5.8.4 / CL 58902052 和保留的
5.8 技能基线。实时目录为 **98 toolsets / 1,803 registered tools**。
这是注册数，包含不同 owner 对同类操作的重叠暴露，不能当作 1,803 种新增能力
或已通过测试。没有运行 UE 5.8 live 回归。

## “没有加工具调用”应该如何判断

共享 client 已经动态发现并调用工具，无须为每个工具新增 Python wrapper。
当前 live schema 可以被 `describe-toolset` / `describe-tool` 和通用 `call`
使用。即使没有在技能里逐个列出名字，也不等于不能调用。

区分以下层次：

| 层次 | 能说明什么 |
|---|---|
| live registered | 目标实例公布了 schema；不能说明前置资源/运行上下文存在 |
| 通用调用支持 | client 可以解析合同并 dispatch；不能说明某项已经执行 |
| 文档/代码名字命中 | 提供定位线索；动态组合可能没有 literal，命中也不证明工作流完整 |
| 专项工作流/helper | 已说明前置条件、依赖和验收；仍要看是否覆盖该版本 |
| 直接调用记录 | 有返回或明确错误；一次空读、symbol/schema 查询不能代表功能通过 |
| 功能验收 | 需要明确的回读/编译/编辑器求值/视觉/runtime 用例，不能混为一谈 |

例如 MetaSound 已能发现节点和引脚，但没有 build/compile/试听交付 helper；
Deformer Graph 有 62 项注册接口，但只有类型与组件源读取证据；MRQ/MRG 是
官方 Python 技能流程，不存在另一个专用 queue 工具要“注册进 client”。

## 相比 5.8 技能，已经升级的五个包

| 包 | 5.8 基线已有什么 | 5.9 分支实际改造 | 仍需按需迁移 |
|---|---|---|---|
| `unreal-engine-mcp` | 单 toolset discovery、Programmatic composition、Remote gap route；BP/ABP/PCG/UI/GAS/Dataflow 等参考与脚本 | core 入口重写；plural / 单工具 discovery、实例绝对路径保护、官方 async Python/符号发现、native batch；Blueprint 元数据/DSL、inspector/lint、离屏 capture；补完整游戏、角色/BT/动画、Input/UMG/音效/过场生命周期路线；大型 Unicode 请求改 stdin 避免 Windows argv 限制 | 旧 normalize/layout/散布等高层 helper 不能因共享 client 更新就视为全移植；ABP 状态机节点漏读仍在 |
| `unreal-material-artist` | Material/MI/Function/Layer、图构建、HLSL/性能/视觉验收流程 | 原生 owner/参数路由、statistics、diff、对象嵌套 schema；图/MI 写入编译代表路径已测 | 所有旧 recipe/build helper、Substrate/目标平台预算未逐项移植/验收 |
| `niagara-vfx-artist` | emitter/stack/renderer/user parameters、效果制作/预览流程 | 原生路由；脚本说明保存重载；补 CPU 一次 burst、ParticleColor→材质与 gameplay 激活/自动销毁验证路线 | renderer/stack 多数是延续能力；复杂 motion/事件/目标平台帧预算仍需逐例实测 |
| `unreal-sequencer` | 序列/相机/关键帧/预览 helper 和 Control Rig 参考 | 原生 MovieScene 后台资产、曲线和帧率路径；新增 create-only native camera helper、tagged possessable/Transform/Cut/Fade 与逐帧验证；补 runtime 恢复、viewport 录屏及 MRQ 地图绑定路线 | 旧 builder/render helper 及原生 Control Rig 键控未全部迁移；后台 spawnable 仍失败；MRQ 成片未验收 |
| `vfx-flipbook-generator` | 生成/补帧/打包/alpha QA、UE 导入交付流程 | UE 手递交与 sibling import/版本路由更新 | 图像生成/打包算法未重写；5.9 atlas 导入与 Niagara 实际使用尚未验收 |

这些修改只在独立 5.9 分支；没有改 5.8 源目录或全局 junction。
高层 helper 有价值时按实际任务移植，不建议增加一层只转发同名 native API 的
1,803 个 wrapper。详细实测见 [版本审计](ue-5.9-preview-audit.md)。

## 已有 MCP，但专项流程或测试仍不足

下表保留前两轮的基础目录并更新小游戏已覆盖的领域。完整游戏流程见
[Game production](game-production.md)，具体功能/依赖取舍见
[生产功能矩阵](ue-5.9-production-feature-matrix.md)。

| 领域 / 注册规模 | 已纳入什么 | 尚缺什么 |
|---|---|---|
| Blueprint：74 + native DSL 7 + Python DSL 4 / diff 3 | 原生编辑、元数据、revision DSL、检查/lint、CDO 求值；小游戏 Character/GameMode/交互/生命/状态/过场入口的正式蓝图实现 | ABP 状态机非 K2 节点覆盖、复杂网络 gameplay、旧高层脚本迁移 |
| StateTree 49 | 结构/任务/条件/评估器/实例数据、绑定补足与编译 | 生命周期、事件/transition runtime、完整 setter 安全编辑 helper |
| PCG 32 + spatial 1；native subsystem 另 42 | 图、普通 component 执行源、活动等待、精确 DataView 编辑器输出 | 子图/Loop/GPU/World Partition，native subsystem 扩展的逐项用例；两个 owner 有重叠 |
| Dataflow 47 + legacy 23 | 本轮补类型/路径/变量/属性/精确连线/中文框和保存流程 | 子图/ForEach、Cloth/Groom、求值与运行接入 |
| Deformer Graph 62 | 本轮补入口、类型/组件源和 HLSL/执行域选择边界 | 图作者、kernel、编译、角色绑定、真实变形/性能；尚无专项 helper |
| Geometry 6 | 本轮补 transient box 验证与无 world 修改的操作边界 | 更多 primitive、目标组件/变换/碰撞与持久化交付 |
| StaticMesh 22 / SkeletalMesh 22 | 已有网格基础参考；本轮扩 StaticMesh 读取边界 | LOD/Nanite/碰撞等修改后验收；SkeletalMesh 本轮未做新作者流程 |
| Texture 4 / TextureGraph 18 | 本轮补纹理读取与 76 种真实 TG 节点发现 | TG fixture、连图/编译/bake/export 和纹理像素/色彩验收 |
| CurveAtlas 13 / enum 8 / struct 14 | 本轮补安全候选作者流程、数值或元数据回读与保存 | 材质/runtime 使用、枚举引用/存档、容器与嵌套类型用例 |
| MetaSound：discovery 5 / inspection 13 / authoring 24 | 本轮补 discovery、真实引脚与官方技能选择 | builder 生命周期、图作者/compile/save、试听和性能 helper |
| SoundWave 2 / Media 4 | 音频属性、ImportFile 五种原创短音效、实际主混音录制及非零验证；Media PNG 原字节读取 | 逐事件音效试听/空间化/混音预算；视频 metadata/skim/sample、真实时间戳与抽帧报告 |
| Control Rig：延续 44 / native library 230 | 真实 rig graph/hierarchy 读；原生 Reference keys；空序列读 | native track/binding/keys/spaces/layers/bake 与场景求值；旧 72 wrappers 不能简单换名 |
| MRQ / MRG | 从 AgentSkillToolset 读到两项官方技能；Python 读取空队列和默认图拓扑 | 无需另注册 queue wrapper；缺具体 job/shot/设置、输出/完成/失败/取消与真实成片验收 |
| Sequencer native libraries / validator 2 | 后台 Fade/Transform 曲线求值；四条 validator；原生 tagged camera/Cut/Fade 作者和实际 Intro/控制恢复路线 | 事件/复杂子序列/Control Rig 与 MRQ；validator 空结果不能代替播放验收 |
| UMG / MVVM / CommonUI / Slate | widget 树/动画/静态覆盖分析；正式游戏 HUD 实例、text/progress 和状态显示 | 5.9 MVVM 作者、CommonUI 路由、可点击菜单与多 DPI；不能把 SetText 当 FieldNotify |
| BehaviorTree 25 / EQS 14 / NavMesh 21 / Input 2 | BT/BB/Task/AIController 角色作者、独立 ABP、正式巡逻/击败入口；LocalPlayer/IMC/Input 用例路线 | EQS 和真实 nav query、复杂 BT 服务/装饰器与追踪；action 与 key 映射证据须分开 |
| GAS / Tags / DataRegistry / PhysicsAsset / data tables | 5.8 技能已经写有基础能力和若干实测流程 | 5.9 合同和 runtime 的逐域迁移/回归；不能称为本次新功能或本轮通过 |
| Rewind 10 / KnowledgeBase 6 | inactive session 和空知识库入口 | 真实 recording/trace、条目检索/更新与结果验收 |
| Perf 10 / SceneCapture 14 / files 9 | 代表快照、离屏图、cursor 文件读写；另以原生 Agent 命令在独立包导出图/环境及 2 秒帧耗时分布 | CSV 数值解析有已知错误；完整 gameplay 性能、其他视图/格式仍未覆盖；Agent 截图会改变 time dilation，非只读 |
| SourceControl 38 / UndoHistory 4 / Plugins 24 | 本轮补 provider、事务详情、插件元数据代表读取 | provider 未连接；无源控写流程；不是漏注册某个工具 |
| Automation / config / logs / console / assistant / AgentSkill | 通用调用和旧参考可定位 | 本轮不做配置修改、自动测试执行或 assistant 操作；按具体任务补验收 |

这里的“尚缺”主要是**可复用流程、前置资源和验证用例**。运行上下文不足、
尚未执行、工具行为缺陷是不同状态；不应全部归为不能控制。

## 优先补哪些更有收益

1. **按真实制作任务补 helper**：MetaSound 作者与试听、TextureGraph 图与 bake、
   Deformer Graph 编译与角色绑定。已有注册接口，缺的是完整交付链。
2. **动画/渲染迁移**：原生 Control Rig 键控与验证、MRQ/MRG job/shot/设置和成片
   检查；保留活动队列，明确后台 spawnable 限制。
3. **真实 runtime**：StateTree、BT/EQS、Input、CommonUI/MVVM 的可复现用例。
   先授权具体播放/运行范围，不能把编辑器读/compile 当 runtime 成功。
4. **按目标工程移植旧 helper**：散布、材质 recipe、Niagara 预览、Sequencer
   builder 等。不要为了命中所有名字而复制 wrappers。

已知 spawnable、CSV parser、StateTree setter 和 ABP 检查盲区均保留在技能中。
它们需要精确避让或引擎修复，不能只靠补文档宣称完成。

各域具体合同与证据：

- [Blueprint / Python](ue-5.9-blueprint-python.md)
- [StateTree / PCG](ue-5.9-statetree-pcg.md)
- [Dataflow / 数据类型 / Deformer / Validator](ue-5.9-dataflow-data-tools.md)
- [Geometry / StaticMesh / TextureGraph](ue-5.9-geometry-texture-tools.md)
- [音频 / Media / MRQ / Rig](ue-5.9-audio-media-tools.md)
- [动画 / AI / Input / UI](ue-5.9-animation-ai-tools.md)
