# Prompt Recipes

## Three-View Module

For a sheet that includes character turnarounds, read [the same-image face standard](../../image-generation-director/references/character-turnaround-face-standard.md) and include its prompt module in the full-sheet prompt and the ready examples below. Their old left-hero/right-turnaround arrangement is optional: the final single image must retain three complete equally scaled bodies and a large clear neutral head-and-shoulders face region; optional art must not shrink these. Keep all four depictions in the project art style. Apply this to the full review board, never to a clean single-view export.

## 1. Full Character Sheet Prompt Formula

```text
Create a tall premium fantasy character design sheet, no tiny generated text inside art panels.
Character: [name], [archetype].
Identity lock: [face, hair, expression, body proportion].
Costume lock: [silhouette, fabric, jewelry, sleeves, train, footwear].
Materials: [material list].
Props and magic motifs: [prop list].
Palette: [main, secondary, highlight, metal, shadow].
Reference strategy: [face/costume/prop/style anchors with priority, weight, crop, focus, and lock].
Layout: large full-body hero illustration on the left, front/side/back turnarounds on the right, face close-up, eye close-up, fabric and accessory detail panels, footwear detail, magic prop panel, palette chips.
Style: [xianxia / mythic / game concept art / dark luxury / ethereal].
Avoid: [avoid list], extra characters, modern objects, random costume changes, unreadable text, comic storyboard timeline.
```

## 2. Chinese Full Sheet Prompt

```text
生成一张竖版高级玄幻角色设定板，画面内不要生成小字，文字后期排版添加。
角色：[角色名]，[角色身份]。
身份锁定：[脸型、发型、眼神、身材比例、气质]。
服装锁定：[服装廓形、袖型、裙摆、披帛、首饰、鞋履]。
材质：[薄纱、丝绸、水晶、玉石、金属、花瓣、星尘等]。
法器/符号：[法器、魔法阵、花枝、星盘、剑、权杖等]。
色彩：[主色、辅助色、光效色、金属色、阴影色]。
参考策略：[脸部/服装/法器/风格锚点的 priority、weight、crop、focus、lock；冲突时先看 priority，再看 weight]。
版式：左侧大幅全身主立绘，右侧正面/侧面/背面三视图，下方脸部特写、眼睛特写、服装材质、法器、鞋履、色卡分区。
风格：唯美玄幻、国风仙侠、游戏美术设定稿、暗色高级长图、细节丰富、角色一致。
避免：多角色混乱、现代物件、科幻机甲、随机换服装、画面内乱码文字、漫画分镜时间线。
```

## 3. Section Prompts

### Hero Full Body

```text
Full-body hero illustration of [name], [archetype], [identity lock], wearing [costume lock], holding or surrounded by [prop/magic motif], [palette], premium fantasy game character concept art, clean no-text art panel.
```

### Turnaround

```text
Single full-body character turnaround view, [front / strict 90-degree side / back], same [name], same face, same hair, same costume silhouette and body proportions, neutral standing pose, head and feet fully visible, clear costume construction, original project art style, no text, no background clutter. This export shows one view of one character.
```

### Face Close-Up

```text
Single neutral front or slight-angle head-and-shoulders face close-up of [name], clear unobstructed eyes and facial features, preserve face shape, age impression, hairstyle, hairline, skin tone, [eye/makeup details], accessories and costume neckline from the full-body views, original project art style, no text. This clean export contains only the face view.
```

### Eye Detail

```text
Extreme close-up of one eye, [iris color/motif], [magic glow], same character identity, high-detail concept-art crop, no text.
```

### Costume Material

```text
Close detail panel of costume materials: [fabric, embroidery, jewelry, transparency, trim], same palette, tactile texture, no text.
```

### Prop Or Magic Device

```text
Design panel for [prop], [shape language], [magic color], [ornament logic], fantasy prop concept art, no text.
```

## 4. Ready Examples

### 星尘神女

```text
生成一张竖版高级玄幻角色设定板，画面内不要生成小字。星尘神女，星灵神女身份，银白长发，冷白肌肤，蓝紫星云瞳孔，清冷神性眼神，修长优雅比例。服装为蓝紫星云薄纱长裙，高开衩，水晶肩饰，透明流光裙摆，星点刺绣，银色高跟鞋。法器为环形星盘和悬浮星尘。色彩为深夜蓝、星云紫、银白、冷月光、水晶透明。版式包含左侧大幅主立绘，右侧正侧背三视图，下方脸部、眼睛、星云布料、星盘法器、鞋履和色卡分区。唯美玄幻、暗色高级、游戏角色设定稿。避免现代物件、科幻机甲、多角色、换服装、乱码文字。
```

### 牡丹仙子

```text
生成一张竖版国风仙侠角色设定板，画面内不要生成小字。牡丹仙子，花神仙子身份，乌黑长发，高发髻，牡丹花钿，温柔坚定眼神，古典鹅蛋脸。服装为红金高开衩长袍纱裙，牡丹刺绣，金色腰链，宽大袖摆和飘带。材质为红色丝绸、金线刺绣、透明薄纱、牡丹花瓣、暖金首饰。法器为牡丹花枝和花神印记。版式包含主立绘、正侧背三视图、脸部眼妆、红金布料、花神法器、鞋履裙摆和色卡。暖色花境、华丽国风、游戏美术设定稿。避免现代礼服、西式婚纱、多角色、乱码文字。
```

### 璇玑女帝

```text
生成一张竖版暗色高级玄幻女帝角色设定板，画面内不要生成小字。璇玑女帝，玄幻女帝身份，银紫长发，冷艳帝王气场，淡紫瞳孔，冷白面容，修长高挑比例。服装为银紫渐变高开衩长裙，星纹胸甲，透明披帛，冰晶冠饰，珠链垂坠。法器为璇玑星轮、冰晶权杖和紫色法阵。版式包含全身主立绘、正侧背三视图、脸部特写、紫瞳细节、银紫材质、星轮法器、脚部鞋履和色卡。唯美玄幻、冰晶帝王、暗色高级游戏角色设定稿。避免甜美少女化、现代晚礼服、随机换冠饰、乱码文字。
```
