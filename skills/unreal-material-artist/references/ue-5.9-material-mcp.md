# UE 5.9 native material control

Verified on UE 5.9.0 Preview, CL 60351404, on 2026-11-11. These are live MCP
results from isolated candidate assets. They do not establish UE 5.8 runtime
compatibility, target-platform costs or visual approval.

For the second-pass StaticMesh quality/collision getters, Texture pixel
read/export, transient Geometry and untested TextureGraph authoring surface,
read the shared [geometry / texture reference](../../unreal-engine-mcp/references/ue-5.9-geometry-texture-tools.md).

## Discovery and routing

Read the core [5.9 audit](../../unreal-engine-mcp/references/ue-5.9-preview-audit.md)
first. Discover `EditorToolset.MaterialToolset`, `MaterialInstanceToolset`,
`ObjectToolset` and `AssetToolset`. The suffixes are unique in the inspected
inventory. Native methods and arguments use PascalCase and camelCase,
respectively; old Python names such as `MaterialTools.create_material` are a
different contract.

Use native MCP for each covered operation. For dependent batches, read
`PythonScriptingTools.read_me`, look up the exact tool signatures with
`get_symbol`, and use `await call_tool(full_name, **arguments)`. Public Python
APIs in `execute_python` fill an identified native-tool gap. The existing
5.8 recipe/audit executors require separate validation before use on 5.9;
renaming only their toolset cannot translate their arguments or return values.

## Author and verify

The tested route is:

1. `CreateMaterial(folderPath, assetName)` returns a UObject `refPath`.
2. `ListExpressionClasses(materialOrFunction, search)` returns the real class
   references. Pass one to `AddExpression(materialOrFunction, expressionClass, x, y)`.
3. Find editable fields with `ObjectToolset.ListProperties`; use
   `GetPropertySchema` when types, enum values or bounds matter. Set fields
   with `SetProperties(instance, values)`, where `values` is a JSON **string**.
4. Wire `ConnectToOutput(expression, outputName, materialProperty)` or
   `ConnectExpressions`; discover input names with `GetExpressionInputNames`.
   An unnamed function-output input was returned as `"None"` in this build.
5. Read `GetPropertyInput` / `GetExpressionInputs` and the changed values back,
   then `Recompile`. Save the intended asset with `AssetToolset.SaveAsset` and
   check `IsDirty` separately.

An authored scalar parameter used `parameterName`, `defaultValue`, `group` and
`desc`. Chinese group/description text and a `MaterialExpressionComment.text`
round-tripped correctly. Preserve production parameter identifiers when adding
Chinese descriptions and stable module IDs.

`GetPropertySchema(instance, root, maxDepth)` describes types rather than a
specific array element. For example `root="scalarParameterValues"` on a material
instance exposed the element's `parameterInfo` and `parameterValue`, including
the nested association enum. Root cannot contain an array subscript. Discover
property names first: material graph inputs such as roughness are read through
the material tools and are not necessarily reflected properties on `Material`.

Property writes enforce edit conditions and representable types. A scalar
parameter's `enumerationIndex` write was refused while its control type was
Numeric. After selecting EnumerationIndex in an earlier call, a negative value
was refused as outside uint8's range. Both refusals left the original value
unchanged. Read back after any failure; this observation does not make arbitrary
multi-property writes atomic.

## Statistics and diffs are native

`GetStatistics(material)` accepts a Material or MaterialInstance and reports
the current shader platform's compiled statistics:

| Returned field | Use |
|---|---|
| `num_pixel_shader_instructions`, `num_vertex_shader_instructions` | Compiled instruction counts |
| `num_samplers` | Sampler usage |
| `num_pixel_texture_samples`, `num_vertex_texture_samples` | Texture sample counts |
| `num_virtual_texture_samples` | Virtual-texture samples |
| `num_uv_scalars`, `num_interpolator_scalars` | Varying usage |

The test material returned 187 pixel instructions, 147 vertex instructions and
one sampler. These values are evidence that the native route works, not a
budget or GPU timing estimate. Recompile and record the actual platform and
material settings for a production comparison. A completed `Recompile` call,
statistics and a visual/runtime acceptance result are separate evidence.

`DiffMaterial(oldAssetPath, newAssetPath)` and
`DiffFunction(oldAssetPath, newAssetPath)` returned empty strings for identical
duplicates. Changing a scalar default produced a text diff identifying
`defaultValue`, including float precision. Diffs can inspect the loaded asset
state; do not infer that a nonempty diff was saved.

## Live coverage and limits

| Area | Verified evidence |
|---|---|
| Material graph | Create, scalar parameter, Chinese descriptions/comment, output connection readback, recompile and scoped save |
| Material function | Create output/value nodes, connect using discovered input name, recompile, identical/changed diffs |
| Material instance | Create from parent, list parameter, set 0.8 scalar override and read it back within float tolerance |
| Reflection | Nested instance schema, edit-condition/type refusals with unchanged-value readback |
| Persistence | Five material/function/instance candidates saved; each `IsDirty=false` |

No material appearance, runtime MID/MPC behavior, cook, mobile shader platform,
Substrate/layer editing or texture-import regression was exercised by this
acceptance pass. Use the existing domain workflows and their own acceptance
criteria for those operations.

Saving or compiling can start an editor slow task. This build sometimes
responded `Not run ... made no changes` to a subsequent request, including
schema discovery. Wait for that task to finish and retry the explicitly
unexecuted operation. A timeout has unknown completion and requires readback
before any retry.
