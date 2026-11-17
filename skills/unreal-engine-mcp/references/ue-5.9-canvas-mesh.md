# UE 5.9 Canvas：本地 Mesh 生成与导入

2026-11-16，5.9.0 Preview / CL 60351404、Canvas v0.21.0 实测。
先读 [Canvas 连接与生成边界](ue-5.9-canvas-generation-render.md)。本页验证的是
GeometryScript 程序化建模，不是图片/文字推理生成 3D；本次
`list_models({"category":"mesh-generator"})` 为空，未调用外部 Mesh 模型或 Claude。

## 选择有实际执行能力的路线

- **AI Mesh Generator** 依赖可执行的 provider/model binding。以实时 `list_models`
  为准；按钮、注册表中的模型名、已配置的普通生图 API 都不证明能生成 Mesh。
- **Mesh Op** 是本地 GeometryScript：图元、多边形挤出、布尔、法线、UV、减面等。
  `createsGeometry=true` 的操作可以从空网格开始；其他操作按目录要求提供输入。
  它不需要云模型，但需要正确连接 UE Bridge。本次未下载可选组件或模型权重。
- 当前流程不匹配库模板时，在新的 Graph card 内编图。顶层 Canvas 节点没有可连接
  pins；不要覆盖用户已有渲染模板。`canvasOutput` 的入边决定输出名称与类型。

## Mesh Op 的动态参数

先核对 UE 的完整身份和绝对项目，再读取该实例的 `ListMeshOps`、`RunMeshOps`
schema；按 library 限定目录。只读目录不代表所有操作已测试。

v0.21.0 的 `find_node_kinds` / 新节点只给出 `meshOp` 基础字段。仅写 operation ID
不足以让未初始化目录的前端获得操作的参数/输入描述。本次对照该版本前端适配器，
用原生 `write_graph` 写入以下字段后成功执行：

```python
op = next(x for x in live_ops["ops"]
          if x["id"] == "Primitives.AppendSimpleExtrudePolygon")
params = {
    "meshOp": op["id"],
    "meshOpSchema": op,  # 原样使用目标 UE 的目录项，不虚构能力
    "listItems": {"PolygonVertices": ccw_points},
    "Height": 16,
    "HeightSteps": 0,
    "bCapped": True,
    "Origin": "Center",
    "Transform.Rotation": [0, 0, -90],
    "mcpUrl": verified_editor_url,
}
```

`ccw_points` 是不重复端点的逆时针 `[[x,y], ...]`；列表参数放在
`listItems.<输入名>`。标量/向量参数直接使用目录中的 dotted name，不嵌套成
`args`。`meshOpSchema` 是操作描述，`RunMeshOps` 执行时仍在 UE 校验真实操作。
本次通用参数检查器曾对这些动态字段产生 unknown-param warning；已通过适配器
源码、节点参数读回、实际 GLB 及 UE 资产验证它们被消费。这不是忽略其他 warning
或跨版本沿用内部字段的通行证。未取得一致合同则保留图，不盲目执行。

## 已完成结果必须创建修订

原生图执行产生结果后，其内容会锁定；`write_graph` 会明确拒绝修改。该锁与
分享过程的临时锁不是同一机制，不绕过或直接改存储。调用
`prepare_graph_version`，用返回的 `canvasId` 编辑、`nodeId` 执行，保留源结果。
复制图的内部节点 ID 可能相同，后续读/写/验收必须携带准确的 canvasId。
本次在检查首版星尖朝下后，按此路线修正旋转，并保留初版。

`run_node` 仅提交一次。异步返回后按同一个节点核对实际结果；不要因工具提示
“started”就宣称已完成，也不要重新 run 代替状态查询。

## 导入与验收

本次原生图：`meshOp → canvasOutput.Mesh`，并将 mesh 接到
`createStaticMeshAsset → canvasOutput.UE Asset Path`。
导入使用独立测试目标、`skipDialog=true`、`allowOverwrite=false`、`meshType=Static`。
该节点会导入并保存资产，不能当成纯预览；不得连入自动反复执行的生产图而不评估
它的写入行为。

导入返回路径会包括额外的资产名目录、`StaticMeshes/`，材质在 `Materials/`。
使用实际返回路径，不从 Destination Path 和 Asset Name 拼接最终文件。需要
UObject 引用的 `StaticMeshToolset` 用 `/Package/Asset.Asset` 完整对象路径；
`CaptureAssetImage` 的 assetPath 则接受 package path。

本次验收：

- 原生 Graph 生成 GLB，UE generator/version 可读；36 triangles、42 导出 vertices，
  按坐标合并为 20 vertices/54 edges，每边连接两面、Euler=2、无零面积三角形、
  正体积，包含 normals 和 UV0。不能把属性缝拆分的顶点误判成网格破洞。
- UE StaticMesh 读回 36 triangles、42 vertices、LOD=1，尺寸约
  95.11×16×90.45 cm，导入一个白色 unlit 材质；256×256 原生资产缩略图实看通过。
  这是几何 fixture，没有证明 PBR 美术、碰撞、LOD/Nanite 或游戏 runtime。
- 原地图、编辑相机、actor/selection、dirty packages 和已打开资产列表前后一致；
  新 Mesh/MI 保存在专属目录，未放进用户关卡。
- Canvas 输出检查曾只返回 GLB，即使节点已有 `screenshotByVersion`。使用准确
  version 对应的截图文件检查，不把 GLB 路径当成图像。交互 viewer 的 mesh control
  曾报告 `ready=false/camera=null`，因此未宣称交互旋转或正背侧视图验收通过。

原始调用、失败首版、修订 ID、文件哈希及机器路径保存在忽略的 session；交付 GLB、
原生缩略图和报告单独归档。AI Mesh 生成与 UE 5.8 live 回归仍未覆盖。
