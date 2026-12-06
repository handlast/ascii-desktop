# 语义字符体积引擎

目标不是让大模型逐字符修补，而是让模型输出“对象是什么、有哪些部件、部件之间怎样
连接、能做什么动作、放到什么环境”。本地编译器负责把语义变成可渲染字符。

## 数据流

```text
场景意图
  -> 语义对象（类别、物种、部件、材质、关系、动作）
  -> 参数化体积（主体截面、管状肢体、膜状鳍、眼睛）
  -> 字符几何（位置、法线、深度、部件、骨骼权重）
  -> z-buffer 投影
  -> 桌面字符表面
```

## 当前两种表达

- `semantic_engine.py`：把高质量二维部件图编译成轮廓、前后表面和三档 LOD。
- `semantic_volume.py`：直接从生物截面、曲面膜和管状体生成闭合体积，视觉基准
  对齐已验收的大王酸浆鱿 v1。

每种资产同时输出：

- 实际 `VectorEntity`：每个字符都有 `position/normal/color/alpha/part/weights`。
- `semantic-glyph-volume/1` 文档：物种、LOD、身份特征、部件、材质、动作和碰撞。
- `semantic-composition/1` 语义图：把字段含义、字符类别、部件、插槽、动作参数、
  骨骼目标与组合约束放进同一份可查询文档。

## 模型可查询的协议

`semantic_composition.py` 是本地模型与运行时之间的窄接口。模型读取语义图后可以：

```powershell
# 查看某一物种的全部部件、插槽、动作和字段含义
python engine/semantic_composition.py shark --lod near

# 查询单个字符为什么存在、属于哪个部位、受哪些骨骼影响
python engine/semantic_composition.py shark --glyph 120

# 组合动作，不改写任何字符
python engine/semantic_composition.py shark --action swim --action float `
  --time 0.75 --parameters '{"swim":{"frequency":0.9}}'

# 列出全部可查询资产
python engine/semantic_composition.py --catalog
```

Python API 提供同样的能力：

- `describe_glyph(entity, graph, index)`：字符、类别、位置、法线、材质、骨骼。
- `find_socket(graph, accepts)`：按用途查找可连接点。
- `sample_actions(entity, graph, ids, time, parameters)`：执行一个或多个动作。
- `compose(base_entity, base_graph, child_entity, child_graph, socket, ...)`：
  把一个语义对象安装到插槽，生成仍可查询、可渲染的新实体。
- `catalog()`：返回 117 个当前资产，包括 60 个正式桌面近中远模型、51 个语义
  体积模型和六类世界对象。

动作是声明式的 `glyph-motion/1` 参数轨，不是模型临时写出的 Python。当前内核提供
`undulate`、`limb-wave`、`rotate`、`counter-rotate`、`pulse`、`float`；所有参数
都有类型、默认值、上下界和语义说明。

## 身体体积

鱼体不再由一张二维图抬高。每个横截面有独立的上下半径和前后半径：

```text
x = tail_to_head
y = half_height(x) * cos(theta)
z = half_depth(x) * sin(theta)
normal = normalized cross-section gradient
```

因此前后壳、背腹明暗、轮廓边缘和侧面旋转来自同一连续曲面。

身体中心线现在是独立骨架曲线。皇带鱼用大幅起伏的中心线形成缎带形躯干，
鲨鱼、鮟鱇和狮子鱼只保留轻微 S 形；截面、连续法线和脊柱静止关节全部沿这条
中心线计算。表面警戒纹、鳃裂、侧线、小嘴等标记由 `surface_band`、
`surface_line`、`surface_marker` 生成，并拥有独立语义部件。

## 鳍、肢体和眼睛

- 鳍：双面曲面膜，保留薄膜、边缘和独立部件标签。
- 触腕、毒刺、诱饵、背冠：锥形管状表面，带切向和截面法线。
- 眼睛：独立传感器部件，始终拥有视觉覆盖优先级。
- 鱼体：六节脊柱骨骼，字符权重沿长度平滑混合。
- 传感器、下颌等贴面部件带有朝外偏置，不会陷入闭合外壳后被 z-buffer 遮挡。

## 当前验收门禁

- 每个字符必须引用已声明部件。
- 每个字符至少有有效骨骼权重。
- 法线必须归一化。
- 实体必须同时存在观察者前后表面。
- 近景主体/头部连续块面比例不得低于 70%，避免退回稀疏点阵。
- 物种的关键部件在远景仍须存在，例如鮟鱇诱饵、狮子鱼毒刺、章鱼八腕。
- `semantic-identity/1` 物种身份门禁同时检查主体长宽比、中心线波幅、前向眼睛、
  背鳍/尾鳍、诱饵、下颌、齿数、警戒纹、刺、八腕和连续背冠；三档 LOD 任一失败
  都不得到达场景。

## 当前试点

`shark`、`anglerfish`、`lionfish`、`puffer`、`octopus`、`oarfish`，每种生成
`near/mid/far` 三档。它们通过自动门禁后才能进入独立预览；操作者目视通过后才能
替换正式桌面模型。

`whale` 与 `blue_whale` 使用独立体型和身份规则，不共享同一模型换色：座头鲸有
长胸鳍、头部结节和腹褶，蓝鲸有更窄长躯干、后置小背鳍和宽水平尾叶。两者都有
`near/mid/far` 三档，并在 `diversity` 场景优先进入近景。

`jellyfish` 使用不同于鱼类的半球伞盖表面：内外伞层、八条触手和四条口腕分别
标注，动作内核使用 `breathe` 与 `limb-wave`。

`ray` 使用侧向扁平的上下体盘、左右胸翼、长鞭尾、两条头鳍和双眼；它不使用鱼体
圆柱截面，身份门禁检查扁平度、翼展和尾长。

`tuna` 使用流线躯干、新月尾、背/臀鳍和两排鳍列；`grouper` 使用厚实大头、宽口、
连续背鳍、鳃裂和体表斑点，两者分别通过高速型与伏击型身份门禁。

`angel` 使用纵向压缩的菱形躯干、高背/臀鳍和后拖腹鳍；`mandarin` 使用小型
龙首、六根长背棘、大型扇形胸鳍、橙色警戒带和青绿色斑点。

`minnow`、`sardine`、`glassfish` 分别使用暖色纵带、银蓝侧带和半透明骨架线，
并由 `school` 场景按物种组成群游队列。

正式桌面原有的 20 种已重建字符鱼同时通过同一 `semantic-composition/1`
适配暴露部件、插槽和动作；这一步只增加查询与规则能力，不改变正式鱼体几何。
语义预览额外保留已验收大王酸浆鱿，作为同屏体积和材质基准。
