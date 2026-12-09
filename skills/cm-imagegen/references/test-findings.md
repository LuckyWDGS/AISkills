# Archived test findings (2026-11-04 to 2026-11-08)

Point-in-time observations from live runs against the configured Sub2API gateway. They record service behaviour at test time, not current capability: re-check with `doctor` and a real saved file before relying on any of them.

The raw archive (original images, prompts, request/response JSON, galleries and one-off run scripts) stays only on the machine that ran the tests, under `local-tests/`, which is git-ignored. It holds the private gateway address, gateway account details and copied third-party gateway code, so it is not distributed with the skill.

## 2026-11-08: generate, then edit the result

- `gpt-image-2.6-sunburst`, `quality=max`, `complexity=high`, requested 2560×1440, one submission each.
- Both `generate` and `edit` returned PNG 1672×941. `--require-exact-size` was off, so the CLI reported success although the size was missed.
- The edit (rainy night to clear winter morning) kept the camera, layout, figures and readable signage, and changed weather, time and light. Single sample; kept locally as a regression baseline.

## 2026-11-07: four-model comparison

Same prompts, `size=2560x1440`, `quality=max`, `n=1`, PNG, `complexity` omitted; first readable result per model and task, scored blind under codes A–D before the models were revealed.

| Requested model | Text-to-image /100 | Edit /100 |
| --- | ---: | ---: |
| gpt-image-2.5-flare | 92 | 96 |
| gpt-image-2.5-sunburst | 95 | 95 |
| gpt-image-2.6-flare | 92 | 96 |
| gpt-image-2.6-sunburst | 96 | 96 |

- None of the 8 images reached 2560×1440: text-to-image returned 1536×1024 (3:2), edits 1672×941. The scores rate those sub-2K images only; they are not a native 2K ranking.
- Both Flare models added background people to text-to-image, breaking an exact four-person constraint. Gaps of 1–4 points come from one sample per cell and one reviewer.
- Three conditions first failed with HTTP 503 and succeeded on a later single rerun.
- The CLI sent `size` unchanged and saved the returned bytes without resizing, so the size loss happened at the gateway or upstream; the layer was not identified.

## 2026-11-07: aspect ratio and output format

- `gpt-image-2.6-sunburst`, `quality=max`, `complexity=high`.
- Changing only `size` (1024x1024, 1536x1024, 1024x1536) returned 1536×1024 every time.
- Adding explicit composition text fixed the shape: a 1:1 prompt returned 1254×1254, a 2:3 portrait prompt 1024×1536. The composition phrases in [formats-and-sizes.md](formats-and-sizes.md) come from this.
- Three SVG requests returned PNG (1254×1254 twice, 1536×1024 once) with no SVG markup. Which layer dropped the format was not established.
- Three GIF requests failed with HTTP 400 `GIF output is not enabled for this request.`. Tracing across the gateway layers showed the rejection came from the upstream behind an OAuth subscription account, not a developer-platform API key. The Images API requires GIF preview access for the selected model, and that credential did not provide it.
- Gateway model whitelists, catalog sync, size tiers and passthrough settings do not grant format access. Native GIF/SVG needs an Images upstream whose credential has that access. Until then the skill follows [gif-routing.md](gif-routing.md) and falls back to [local animation](local-animation.md).

## 2026-11-04: 2.6 catalog and `complexity` errors (superseded)

- The gateway's `/v1/models` came from its built-in default list, which stopped at the 2.5 Flare/Sunburst image models, so the 2.6 IDs were missing. That absence did not stop requests from reaching the upstream; it led to the provider-scoped local catalog in [cli.md](cli.md).
- All 10 requests for the two 2.6 models (generate and edit, `complexity=high` or omitted) failed with HTTP 400 `Complexity 'medium' is not supported for this image model.`. The gateway version in use converted 2.6 Images requests into Codex Responses calls and dropped `complexity`. The client sent the field unchanged and never set `medium`. No images, no scores.
- By 2026-11-07 the gateway had been upgraded and 2.6 requests with `complexity=high` returned images, so this failure no longer applies.

## What the skill kept from these runs

- Check the saved file's format and pixels; HTTP 200, a catalog entry or a model name proves nothing (SKILL.md workflow).
- Use `--require-exact-size` when the size matters; a successful run can still miss the requested size.
- Put the target aspect ratio in the prompt, not only in `size`.
- Treat an explicit GIF capability rejection as terminal and switch to local animation.
