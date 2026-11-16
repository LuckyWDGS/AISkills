# UE 5.9：游戏系统制作与验收

用于自动化测试、GAS、数据、网格碰撞，以及存档/设置/本地化任务。先读
[版本审计](ue-5.9-preview-audit.md)；完整玩法串联见 [game-production](game-production.md)。
本页依据 2026-11-15 目标编辑器暴露的 full schema，不是与 5.8 的新增 API 差分。
本轮仅有 schema 与只读状态检查；下面的新制作链尚未完成写入、编译或 runtime 验收。
每次执行仍须 fresh identity、目标绝对工程路径与当前 schema；机器证据放 ignored session。

## Automation：选择自己的测试并取得完整结果

Owner 为 `AutomationTestToolset.AutomationTestToolset`，共 7 工具。它管理与 Session
Frontend 相同的 automation controller/worker；发现和运行都可能异步，须等真正完成。

1. 先确认运行归属；`DiscoverTests()` 初始化 worker 和测试列表，完成后才可调用其余工具。
   它标为 write，不能包装成无状态读取；重载 Python 测试后才按需
   `DiscoverTests(bForceRediscover=true)` 绕过缓存，不为轮询反复重发现。
2. `GetTestStatus()` 查 `Ready/Running/Disabled`。已有非本任务的运行时，不启动或取消测试。
3. `ListTests(nameFilter, tagFilter, limit)` 两个 filter 都是子串；对比 `total/returned`，
   默认 limit=200 可能截断。缩小范围，或在确有需要时 limit=0，再审阅目标案例的源码与副作用。
4. 精确运行优先 `RunTests(testNames=[完整路径])`，完整路径来自 ListTests。
   `RunTestsByFilter(filterExpression)` 适合已核对范围的批量：`StartsWith:System.Engine`、
   `^Foo`、`Bar$`、裸子串或 `Group:Smoke`，多个表达式用 `+` 连接；Group 来自 ini 配置。
   不把裸子串当精确名称，不直接发起未经范围审查的全套测试。
5. 有界等待异步结果，结合 `GetTestStatus()` 与 `GetTestResults()`。结果是当前或最近一次
   运行，不能仅凭旧 passed 数宣称本次通过；记录本次选择、每项 name/state、耗时、errors/warnings
   与 passed/failed/skipped/total。`NotRun/InProcess/Skipped` 不算通过，Success 仍可能有警告。
6. 仅在需要取消自己发起的运行时 `StopTests()`；它停止所有当前测试，没有每次运行的隔离 ID。
   true 只表示停止请求已发出；待定 RunTests 会以错误完成，还需查状态、结果和 fixture 清理。

验收遵循 [Automation.Scope](runtime-acceptance.md)：比较测试前后的 Actor、PIE、选择、页签和
dirty；不靠 Save All 或清 dirty 隐藏副作用。工具单测、资产编译、玩法 runtime 分别计数。

## GAS：能力作者、属性发现与真实 ASC 观测分开

`GASToolsets.GameplayAbilityToolset` 的专用作者只有 `CreateGameplayAbility`：
在明确制作任务授权下，传 `folderPath/assetName/parentClass` 创建候选 Ability Blueprint。
它通过专用 factory 创建 `Gameplay Ability Graph`，不能把普通 GameplayAbility 子类蓝图
的默认 EventGraph 等同于该合同；后续图逻辑仍走当前 Blueprint 作者工具并单独编译。

`GASToolsets.AttributeSetToolset` 提供 `FindAttributeSetClasses()`、
`ListAttributes(className)`，发现原生/蓝图 AttributeSet 和属性；这两项不创建或修改类。
`GASToolsets.AbilitySystemInspectorToolset` 则对实际持有 ASC 的 Actor 引用提供 4 项读取：

| 观测 | 用途与边界 |
|---|---|
| `GetGrantedAbilities(actor)` | 能力名、level、bIsActive；不代替实际输入激活或授予能力 |
| `GetAttributeValues(actor)` | fullName/setClassName、baseValue/currentValue；同名属性按完整名区分 |
| `GetActiveTags(actor)` | 当前拥有的标签，包含 loose 与 effect-granted；不单凭名称推断来源或计数 |
| `GetActiveEffects(actor)` | effectName、stackCount、总/剩余时长、grantedTags；-1 时长代表无限 |

先定位自己 PIE 的真正 ASC/Owner/Avatar 与 AttributeSet，再对激活、费用/冷却、效果叠层、
取消/重激活和结束清理采样；不要查询编辑器模板来证明角色运行正常。上述读取不提供能力授予、
GameplayEffect 作者或激活 API；需要时发现正式 Blueprint/C++ 路线。按
[GAS.ASC.Lifecycle](runtime-acceptance.md) 做运行验收，服务器权威/客户端复制另测。

### Cue 与 Gameplay Tags

`GASToolsets.GameplayCueToolset` 先用 ListCues/GetCueInfo/FindCueTagsWithoutNotifies
检查映射；GetCueInfo 只认项目 cue notify paths 内、恰好属于该 tag 的 notify。
缺少自己的 notify 不直接证明整个效果无法触发。创建时先确保 `GameplayCue.*` tag 存在，
再 `CreateCueNotifyAsset`；packagePath 必须属于项目 notify paths，bIsActor 决定 Actor/Static。

`ExecuteCueOnSelectedActor(cueTag, normalizedMagnitude, location, normal)` 依赖当前编辑器选择；
先记录选择并核实目标，结束恢复。可见结果需要 PIE 或已配置的 GameplayCueManager。
该调用明确 non-replicated；返回 true 只证明 dispatch，需实际观察效果/结束清理，不能证明联网复制。

`GameplayTagsToolset.GameplayTagsToolset` 可管理 11 项标签/来源能力。修改前用 GetTagInfo、
ListTagSources/ListTagSourceRoots、FindReferencersByTag 查来源、允许目录与影响资产。
AddTag 的 `tagSource` 是来源名，不是目录；优先显式指定可写 INI source。
空值受项目 EmptySourcePolicy 控制，可能回退默认来源或拒绝；Native/DataTable 来源不能当
普通 INI 写入。Rename/Remove/Move 后检查引用、配置 diff 与实际 runtime tag，不能只看列表更新。

## 数据：作者与 Registry 缓存查询分工

`EditorToolset.DataTableToolset`：SearchRowStructs → Create/ImportFile → GetSchema →
AddRows/SetRows → GetRows/ListRows；调用前核对各方法的当前 schema，别把示意链当统一参数接口。
SetRows 的 `values` 是 JSON 字符串，按 row/property 局部更新；GetSchema/GetRows 也返回 JSON 字符串。
导入列名必须匹配 struct；替换现有表要求同一 schema，默认 bReplaceExisting/bSave 都为 false。
行名改动需单独检查使用方；创建、读回、scoped save/reload 与玩法实际取值分层验收。
`EditorToolset.DataAssetToolset` 只有 Create/Diff；Create 要真实 `assetType` class 引用，
字段编辑需另发现对象属性合同，不能由 Create 推断任意数据对象已配置完成。

`DataRegistryToolset.DataRegistryTools` 的 7 项均为查询：ListRegistries → GetRegistryInfo/
GetSchema → ListDataSources/ListRuntimeSources → ListItems/GetItems。
ListDataSources 是编辑器定义来源；ListRuntimeSources 包含元来源展开的 transient 子来源，
比较其 availability、bIsInitialized、bIsTransient 与父来源。GetRegistryInfo 的 availability
是所有来源的最低可用性，DoesNotExist 也可能表示未初始化，不要直接判定资产丢失。
`GetItems(registryName, itemNames)` 仅返回已缓存数据；未缓存名字被省略，不自动 acquire/load，
ListItems 有名字不证明 GetItems 已可读。需要加载或持久化时另走正式 runtime/数据作者路线。

## 骨骼网格与 PhysicsAsset：从附件到受控模拟

`EditorToolset.SkeletalMeshToolset` 先读 Skeleton、BoneNames/Parent、Sockets、PhysicsAsset
和材质 slots；确认骨架兼容与共享引用后才修改候选。附件用
`AddSocket(mesh, socketName, boneName)`，随后 GetSocketBone/GetSocketTransform 读回。
`SetSocketTransform(mesh, socketName, translation, rotation, scale)` 可修改局部变换；
只传本次要改的分量，未提供的分量保持当前值。RenameSocket/RemoveSocket 前检查挂接使用方。
socket transform 是骨骼局部空间；GetBounds 是 reference pose，不包含动画变形。
验收至少覆盖 socket 名/父骨/局部变换、save/reload，以及实际动画中附件的世界姿态和缩放。

`PhysicsToolsets.PhysicsAssetToolset` 先 GetBodyNames/GetBodyShapes/GetConstraints，读回 physics
mode 与 mass scale。CreateFromMesh 会在网格同目录生成 `_PhysicsAsset`，bAssignToMesh 可改变
网格引用；先规划候选路径/碰名，不因自动生成成功就认定可用。兼容后用网格的 AssignPhysicsAsset。
缺 body 先 AddBody，再 SetSphere/SetCapsule/SetBox；同名 shape 会被替换，不会追加独立副本。
形状中心在骨骼局部空间；SetBox 的 extentX/Y/Z 是完整尺寸厘米，不能按半尺寸直接套用。
约束两端 body 必须存在；Bone1 是子、Bone2 是父，SetConstraintLimits 针对已存在约束，
显式核对 Free/Limited/Locked 与角度，不用默认值覆盖未计划的轴。
读回形状、mode、mass 和约束后保存重载，再测布娃娃/命中、稳定性、穿透、恢复与销毁清理；
结构读回不等于模拟通过，动画驱动、碰撞 profile 和 PhysicsAsset 也不能互相代验。

## StaticMesh：碰撞与 LOD 的不同验收

`EditorToolset.StaticMeshToolset` 先记录 LOD 数、三角形/顶点、thresholds、quality MinLOD、
collision complexity、Nanite 和材质。GenerateConvexCollisions 会替换已有 collision，
先在候选网格上执行并检查几何；collision complexity 回读不能证明 hull 形状正确。
静态查询、移动/阻挡、overlap 与需要的物理模拟分别测，别用复杂碰撞查询替代动态模拟验收。
`GenerateLods(trianglePercents)` 每项生成一个额外 LOD，比例相对 LOD0 且须大于 0、不超过 1。
`SetLodThresholds` 数量必须恰好等于 LOD 数，严格降序；screen-size 大于 1 也是合法值。
quality MinLOD setter 仅合并已列出的覆盖，保留未列出的质量档；-1 清除对应覆盖，fallback default 单独设置。
切换 Nanite 触发重建；IsNaniteMesh 可能短暂滞后，等完成再读，不把设置位当目标平台收益。
保存重载后测实际距离/质量档切换、轮廓与材质，再做目标平台 cook/runtime 和成本采样。

## 存档、用户设置、重映射与本地化

SaveGame 的版本迁移、槽位、缺失/损坏默认值及异步回调放在普通 Blueprint/C++ 运行模块；
写完需真实 save → load，并跨进程重启核验。用户设置用实际 GameUserSettings/项目设置对象，
核对 apply/revert、重启持久化和目标设备；本轮未发现可替代这些业务模块的专用 MCP owner。
ConfigSettingsToolset 作者项目/编辑器配置并可能保存 Default*.ini/.uproject，不等同玩家设置存档。
输入重映射接入正式 Enhanced Input 用户设置链：冲突/取消/恢复默认值、保存与下次启动都测。
MCP action 注入绕过 IMC，不证明映射；另用真实 key 输入和实际 UI 路由验收，见 game-production。

本地化已有原生 `EditorToolset.StringTableToolset`，不能记为完全无工具：Create/SetEntry 或
ImportFile 作者源文本，ListKeys/GetEntry 回读，GetTableId/GetNamespace 核对标识，Diff 比较候选。
导入表头至少含 `Key/SourceString`；namespace 来自资产路径，不从导入列继承。
替换导入默认关闭，bSave 默认 false；表 ID 依赖包路径，移动/重命名前检查 FText 引用。
这 9 工具处理源 StringTable，完整翻译仍需 gather → 翻译 → compile → cook，并在目标文化
启动检查实际 FText、格式参数、字体与回退；源码字符串读回不等于翻译或打包语言通过。
