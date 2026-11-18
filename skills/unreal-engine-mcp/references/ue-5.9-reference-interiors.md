# 按照片搭建可编辑室内关卡

适用于把建筑或室内参考图做成 UE 关卡，包含可移动的道具、可调材质和可复看的参考机位。以下 MCP 路线在 UE 5.9 Preview CL 60351404 的窗边厨房验证过。首先在目标工程的 Asset Registry 按用途、类和项目命名查找模型，核实候选的尺寸和材质槽。为缺少的部件建模，保留可复用的成品资产。

## 从照片确定空间与机位

先取一个可信的实物尺寸作比例基准，例如台面深度。照片上标出不同深度的结构交点，如远处窗框四角、中景台面转角和近处柜门底角。植物叶尖、反光和圆锅底部的轮廓适合做低权重的辅助点。记录原图尺寸与裁切，按同一画幅先摆墙、窗洞和柜体，用第一张 UE 渲染与原图并排看。单图无法唯一确定尺度，推算出的进深和画外布局按设计估值交付。

窗框和近景家具同时偏向一侧时，先核对相机位置、朝向及水平 FOV。远处窗框已对齐、只有前景不合时，再查通道宽度、物件枢轴或摆位。厨房收窄过道时平移了右侧整排柜体，保留台面深度，并将炉架、锅身、锅盖成组平移，使圆锅保持圆形。局部开孔与嵌入件共用尺寸，例如台面孔口、槽沿和盆底，窗洞、玻璃和窗框。

### 用像素误差复核相机

有世界坐标与照片对应点时，可用[离线机位拟合脚本](../scripts/fit_reference_camera.py)。输入为 UTF-8 JSON。下例是可运行的模拟数据。单位为 UE 厘米，X 向前、Y 向右、Z 向上。像素从左上像素中心 `(0,0)` 起算，`fOV` 为水平视场角（度）。初始机位须朝向标出的地标。

```json
{
  "imageSize": [800, 600],
  "camera": {"location": {"x": -10, "y": 2, "z": 105}, "rotation": {"pitch": -1, "yaw": 1, "roll": 0}, "fOV": 94},
  "points": [
    {"name": "windowTL", "ueCm": [400,-80,200], "photoPx": [319.5,199.5]},
    {"name": "windowTR", "ueCm": [400,80,200],  "photoPx": [479.5,199.5]},
    {"name": "windowBL", "ueCm": [400,-80,100], "photoPx": [319.5,299.5]},
    {"name": "worktop",  "ueCm": [200,50,70],   "photoPx": [499.5,359.5]},
    {"name": "skirting", "ueCm": [160,-40,0],   "photoPx": [299.5,549.5]},
    {"name": "handle",   "ueCm": [300,60,160],  "photoPx": [479.5,219.5], "weight": 0}
  ]
}
```

在本技能目录执行 `python scripts/fit_reference_camera.py anchors.json`。拟合需要 NumPy、SciPy 和至少四个不同、未全部共线的正权重点。只标正对相机的一面墙，前后移机位和改变焦距都能得到相同画面。补一个更近或更远、偏离画面中心的地标可提供深度约束。加 `--evaluate-only` 可仅用 NumPy 检查给定机位，权重为 0 的点只做独立检查。`offsetPx` 是预测减标注的横纵像素差。脚本固定模型尺寸和相机滚转，采用居中、方形像素的透视投影。移轴、明显镜头畸变或偏心裁切需另行校正。

将候选机位保存在关卡中。通过 `LevelToolset.AddToSceneFromClass` 放置 `/Script/Engine.CameraActor`，将输出的位置、旋转写入 actor 的世界变换。用 `ActorToolset.GetComponents` 找到 CameraComponent，按实时属性 schema 设置 `fieldOfView`、`aspectRatio=原图宽/高` 和 `bConstrainAspectRatio=true`。保存该地图，回读变换、水平 FOV 和画幅。用这个相机实渲后，再去对照原图的遮挡和轮廓。

## 分件导出与原生摆放

1. 按关卡中需要单独移动或换材质的部件确定模块，选择便于摆放的局部枢轴。导出已摆好的场景 GLB 供交付，同时导出局部原点的模块 GLB 供 UE 建资产。摆位表分别记录网格名、局部包围盒、材质槽名，以及每个实例的标识和 UE 厘米坐标下的变换。同一把椅子的多个实例可以引用同一个网格。用一个有明确朝向的部件先核实单位、轴向和枢轴。
2. 读取 `StaticMeshToolset.ImportFile` 的实时 schema。在自有候选资产目录首次导入模块版时，使用绝对 `sourceFile`、`bCombineMeshes=false`、`bReplaceExisting=false`，按需打开材质和纹理导入。按返回的 `refPath` 和 Asset Registry 中的资产类对应网格、MI、纹理。替换导入可能只返回本轮产出的资产，复用项要在原目录查回。用完整对象路径区分同名资产。
3. 对照摆位表检查网格的 `GetBounds`（局部空间）和 `GetMaterialSlots`。用 `LevelToolset.AddToSceneFromAsset` 放置模块，按摆位表施加一次世界变换。对悬挂、嵌入和台面物件设置 `bSnapToGround=false`。保存返回的 actor 路径，重跑时先在目标地图核对已存在的实例和网格引用，防止重复放置。
4. 保存指定包。在自有编辑器查清 dirty 包后，用 `LoadLevel` 的 `unsavedChangesPolicy=Fail` 切至另一张地图再载回。重新查找实例，核对文件夹、世界变换、组件的 `staticMesh` 和 `overrideMaterials`。将网格 `staticMaterials` 中的槽名与实际材质对象逐一对照预期引用，组件有意覆盖的槽按关卡设计校验。重导入后色泽变化时查[导入材质实例](../../unreal-material-artist/references/ue-5.9-material-mcp.md#reimported-gltf-material-instances)。

程序化模型保留建模源和摆位表。可复现性可在独立目录重建后对比场景 GLB、模块 GLB、贴图和清单。对确定性导出器，可直接比较文件哈希。比较导出和 UE 三角数时记录 LOD 与 Nanite 状态，区分源网格和渲染用替身。

## 检查光照、碰撞与行走

- 用窗格在地面上的投影判断**主光方向与阴影软硬**，固定曝光后再平衡窗外、室内补光和柜底灯。窗玻璃、窗框和背景分件，便于查出遮住主光的网格。主机位检查构图，近景检查金属槽沿、釉面反射和接触阴影。显式 Lit 抓图过曝或画幅异常时，从已保存的相机复拍。[固定曝光与相机画幅](ue-5.9-canvas-generation-render.md#固定曝光与相机画幅)
- 用 `LevelToolset.TraceWorld(start, end)` 检查**碰撞**。在该构建，命中返回沿线距离，未命中的解包结果为 `null`。对地板、墙和台面取预期命中的射线，沿过道取预期畅通的射线。对带孔台面，分别向下测台面与孔心，用各自的 `起点 Z − 命中距离` 得到高度。本次台面约 90 cm、盆内约 72 cm。如果孔心也落在台面高度，分别检查源模型的开孔和覆盖孔口的碰撞体。
- 需要**第一人称通行**时，在入口留出角色胶囊的空间并设置 PlayerStart。在自有测试实例启动 PIE，从游戏 world 读项目角色、控制器、位置与 `is_moving_on_ground()`。通过 `InputToolset.ApplyInput` 发送项目映射的前进键，确认移动方向、水平位移和落地状态，再结束本次 PIE。角色胶囊可以检出单条射线测不到的过道净宽或出生点问题。结果注明实际走过的路段和运行方式。
