# ASCAI 字符向量场

字符向量场是 ASCAI 的可选几何层，用来描述硬表面、软体和其他非海洋对象。
它不是截图，也不是把三维模型逐帧烘焙成字符画：静止模型只保存一次，动画帧保存
姿态，最终字符画由源数据确定性生成。

## 数据结构

- 每个非空字符样本保存模型空间位置 `(x, y, z)`。
- 每个样本保存单位法向量 `(nx, ny, nz)`、字符、颜色和透明度。
- 软体字符可以关联一根或两根骨骼，并保存合计为 1 的线性混合权重。
- 骨骼保存稳定 ID、父级和静止关节位置。
- 帧只保存实体锚点、旋转、缩放和骨骼局部旋转，不重复保存整份模型。
- 旋转单位为弧度，矩阵固定为 `Rz(z) @ Ry(y) @ Rx(x)`。
- 输出包含独立 `Pose semantics` 小节，明确坐标系、投影、骨骼空间、蒙皮、
  深度、tie-break、splat 和轨道求值规则。

坐标系为右手系：`+x` 向右、`+y` 向上、`+z` 指向观察者。画布使用字符单元，
因此投影像素行高需要按 `cell_aspect` 折算。渲染时使用正交投影、逐字符深度缓冲
和法线光照；`splat_radius` 控制稀疏样本在最终字符画中的局部覆盖半径。

`render_frame(..., camera=OrbitCamera(...))` 提供透视轨道相机。相机开启时实体
`anchor` 使用世界坐标 `(x, y, z)`；未开启时继续使用原有屏幕字符格坐标。相机只改变
观察位置和透视，不改变实体、骨骼、部件、法线光源和逐字符遮挡语义。实现和许可：
`CAMERA3D.md`、`THIRD_PARTY_NOTICES.md`。每帧通过 `OrbitCamera.projector()`
预构建一次观察基向量和焦距，全部字符共享该投影上下文。
- 默认演示包含逐格 `Render trace`，可追踪最终字符所属实体、源字符编号、深度、
  颜色和透明度；跨对象遮挡数量单列，不与被泼溅覆盖的格数混为一谈。
- 跨对象遮挡事件会同时列出落败字符、获胜字符、示例格和双方深度。

`render_frame(..., cells_only=True, compact=True)` 返回共享缓存、Numba JIT 或
NumPy 后备路径生成的 `GlyphCellBatch`；每条源字符仍可追踪到实体和局部字符编号。
批量后端要求 `coverage="source"`，且不能同时使用逐字符 `deformer` 或
`on_world_glyph`。性能、输出契约和容量边界见 `GLYPH_BATCH.md`。

## 输出文件

演示文件包含：

- `Record`：格式、画布、背景和坐标系。
- `Environment`：光源和投影规则。
- `Cast`：实体类型、材质、字符数和骨骼数。
- `Motion`：按实体 ID 存放的 JSON 运动轨道，可用任意时间求值。
- `Glyph field`：按实体拆分的 JSONL；每行一个字符的位置、法线、颜色、透明度和权重。
- `Checks`：面法线数量、骨骼数、权重覆盖、轨迹一致性和跨对象遮挡结果。
- `Frame`：姿态、贡献字符数、跨对象遮挡数、精确字符画、颜色统计和逐格渲染轨迹。
- `Reading contract`：说明几何层与字符画各自代表的权威信息。

每个实体的 JSONL 行号从 0 开始，就是该实体在 `Render trace` 中使用的
`glyph_index`。实体旋转在缩放后执行；骨骼旋转位于父骨骼局部空间，二者都使用
`Rz(z) @ Ry(y) @ Rx(x)`。`splat_radius: 1` 会把一个样本覆盖为 3×3 区域，
每个目标格仍由最近深度的样本胜出。

投影固定为 `column=floor(anchor_x+world_x+0.5)`、
`row=floor(anchor_y-world_y/cell_aspect+0.5)`、
`depth=anchor_z+world_z`。骨骼使用父空间局部旋转；蒙皮位置为
`p'=sum(w_b*(J_b+R_b*(p-rest_joint_b)))`，法线按同一权重旋转后归一化。
同深度时，后处理的实体、字符编号和泼溅偏移优先。帧是确定性关键姿态，
格式本身不声明中间帧插值。

## 原生实时预览

独立预览窗口直接播放引擎选出的字符格，不经过截图、GIF 或视频：

```powershell
pythonw engine\vector_live_preview.py --backend gpu
```

GPU 模式需要 `requirements-gpu.txt` 中的依赖；也可以直接双击项目根目录的
`启动字符向量实时预览.cmd`。窗口标题栏关闭或按 Esc 都会正常退出。

`render_frame(..., coverage="detail")` 和
`GpuVectorEngine(..., coverage="detail")` 使用源字符单点投影，并由渲染器封闭
四周都有表面的空字符格，重复传播直到内部空洞消失；外轮廓和开放间隙不会扩展。默认的
`coverage="source"` 仍严格遵循模型自带的 `splat_radius`。GPU 的 detail 覆盖修复
在 OpenGL 中做 8 次双缓冲邻域传播，不把字符格拉回 Python 逐格修补。

detail 模式还执行字形墨迹覆盖归一化：闭合表面内部的 `░`、`▒` 会以 `▓` 呈现，
避免稀疏阴影字形让背景从笔画间透出。源字符编号仍保存在
`GpuCellBatch.source_indexes`，`GpuCell.source_char` 也保留原字符；`char`
表示最终呈现字符。因此画面更实，同时不丢失 AI 可追踪的模型语义。

字符权重会归入主体、鳍和每根独立肢体。覆盖修复只在同一部件内部传播，并且
只对主体和鳍做实心墨迹归一化；腕足保留原始 `░/▒/\|o` 字符及其开放间隙，
不会因全局补洞被融合成整块。GPU 的时域选项 `temporal_smoothing`、
`glyph_hold_frames`、`component_hold_frames` 分别平滑颜色并抑制单帧深度翻转。

## 可执行运动轨道

`glyph-motion/1` 的 `base_pose` 是实体的初始姿态。`tracks` 中每一条轨道的值叠加到
指定目标。同一目标可接收多条轨道。时间从 0 开始，以秒计。轴索引 0、1、2 分别
对应 x、y、z。实体锚点的 y 是行坐标，向上飞行使用负速度。

- `["anchor", axis]` 平移，`["rotation", axis]` 转动，`["scale", axis]` 改变该轴的缩放。
- `["bones", bone_id, axis]` 旋转指定骨骼。骨骼 ID 对应几何中的 ID，字符按权重跟随。
- `linear` 使用 `rate * t`，适合持续平移或旋转。
- `sine` 使用 `amplitude * sin(omega * t + phase)`。频率 `omega` 为弧度每秒，
  相位 `phase` 为弧度，省略时为 0。

例如，火箭上升可以给 `["anchor", 1]` 设置 `linear` 和 `rate: -8`。
鸟的两翼各设一根骨骼，使用同频、镜像振幅的 `sine` 轨道。熊猫和猫的四肢，
以及虫与螃蟹的多条腿，可以用同一轨道结构给各肢体设置相位差。骨骼和字符外形由
各物种模型提供。调用 `sample_motion(motion, t)` 后，把姿态交给 `render_frame()`
即可在任意时刻渲染。大王酸浆鱿预览用同一求值器驱动两片鳍与各腕足。

`Glyph field` 是 `glyph-field/1`；外层仍使用 ASCAI/1，因此不认识向量扩展的
读取器仍可读取 Cast、Frame 和精确字符画。

## 生成

```powershell
python engine\glyph_vectors.py `
  --output "比赛交付\Ascll-Vector-Demo.ascai.md" `
  --columns 128 `
  --rows 64
```

默认包含逐格渲染轨迹；完整场景体积较大时可加 `--no-trace` 生成紧凑版。

通用场景可调用 `capture_motion_scene(entities, motions, timestamps, columns, rows)`。
它将字符向量、骨骼、运动轨道和采样帧保存为同一文档。火箭与飞鸟示例共用这个
入口，可以直接生成包含两份可编辑运动定义的 ASCAI：

```powershell
python engine\motion_examples.py --output tmp\rocket-bird-motion.ascai.md
```

示例分别以锚点的线性轨道驱动火箭上升、以肩部和翼尖的局部旋转轨道驱动飞鸟。
采样帧中的姿态方便阅读。重放时以 `Motion` 中的参数和 `Glyph field` 中的源向量为准。

## 引擎源文件与逐向量查询

`glyph-engine/1` JSON 保存实际执行的几何、骨骼、轨道和渲染参数。
源字符的键是 `(entity_id, glyph_index)`，与渲染轨迹中的编号一致。
单个向量的 `part` 标识所属形状部件；向量数组保存组成部件的实际坐标和法线。
实体的 `geometry_source` 指向生成这些向量的代码。渲染阶段列出对应的引擎函数。

查询结果给出直接绑定的骨骼、来自父骨骼链的轨道、整实体轨道和各轨道参数。
这些关系由现有权重和父链计算，编辑运动轨道后查询与重放会使用同一份数据。

```powershell
python engine\motion_examples.py --output tmp\rocket-bird-motion.ascai.md --source tmp\glyph-engine-source.json
python engine\glyph_scene_io.py tmp\glyph-engine-source.json
python engine\glyph_scene_io.py tmp\glyph-engine-source.json --entity bird --part wing-+1
python engine\glyph_scene_io.py tmp\glyph-engine-source.json --entity bird --glyph 696
python engine\glyph_scene_io.py tmp\glyph-engine-source.json --time 0.25
```

当前 JSON 可重放数据轨道。鱿鱼整体泳姿、呼吸与转身弯曲仍有 Python
程序形变，后续需把这部分纳入带版本的形变表达，才能从 JSON 重放完整泳姿。

当前演示包含两个通用对象：

- 旋转硬表面立方体：验证六面法线、旋转、光照和深度遮挡。
- 五节骨骼软体触腕：验证双骨骼权重和连续弯曲。

视觉验收图：

- `tmp\vector-glyph-demo-20261204.png`
- `tmp\vector-glyph-demo-20261204.gif`

## 边界

- 当前使用字符样本和局部泼溅，不是三角网格或体渲染。
- 最终字符画只显示深度缓冲后的表面；被遮挡的字符不能仅从画面反推。
- 线性混合权重适合轻量动画，不替代完整物理求解或碰撞。
- 字符泼溅和深度缓冲生成的是可见表面；逐格轨迹只证明本次正交投影的结果。
- 正式鱼群壁纸已使用向量字符渲染鱿鱼基线。轨道驱动的新鱿鱼、火箭与飞鸟分别在预览或演示中验收。

## 检查变形后的轮廓和碰撞候选

同一份 JSON 可以直接给模型读取，也可在指定时刻重放并导出结构化摘要：

```powershell
python engine\glyph_scene_io.py tmp\glyph-engine-source.json --inspect-at 0.25
python engine\glyph_scene_io.py tmp\glyph-engine-source.json --inspect-at 0.25 --padding 0.5
```

`glyph-inspection/1` 的实体和部件包围盒取自 CPU 渲染器完成骨骼、缩放、
旋转、平移后的字符中心。计算发生在画布裁剪和深度遮挡之前，因此背面和画布外
仍参与形状与包围盒计算。屏幕可见格数另列。它不改变实时预览或已批准模型。

坐标是 +x 向右、+y 向上、+z 朝观察者；水平一列等于一个字符单位。碰撞盒按
`--padding` 向 3 个轴的两侧扩张，默认 0；不会把屏幕泼溅格当成实体。碰撞结果
仅是轴对齐包围盒（AABB）的候选对，分别标为正体积重叠和零体积边界接触，不
代表精确形状接触，也没有弹开、阻挡或速度响应。本入口按指定时刻离散采样，
不检测两帧之间的穿越。

给读场景的大模型：先读摘要的 `semantics`、实体名和描述，再用 `parts` 看
各部件目前的范围；要追溯某个字符在静止模型中的位置、骨骼和轨道，用
`--entity ID --glyph INDEX`。字符坐标本身并不告诉模型它属于鳍还是触腕，
部件语义来自源文件标注；未标注的部件明确显示为 `null`。

## 大王酸浆鱿 v1

`build_anatomical_colossal_entity()` 默认生成已在 2026-12-05 由操作者验收的 v1。
它与旧字符几何共用同一实体 ID、骨骼和运动格式，但缩短加粗胴体、圆润端鳍，
并为胴体、头、眼、鳍、八腕和两根触腕保留稳定部件标签。
`_ColossalSquidMotion.MODEL_V1` 默认开启；传 `--legacy-squid` 只用于回看旧外形。

```powershell
pythonw engine\vector_squid_wallpaper.pyw --preview --aquarium
python engine\squid_snapshot.py tmp\colossal-squid-v1.snapshot.json --shape
python engine\squid_snapshot.py tmp\colossal-squid-v1.snapshot.json --shape --anonymous
```

验收图、正式鱼群整合预览、快照、具名/匿名形状摘要和源码/预览哈希见
仓库根目录 `预览-大王酸浆鱿-v1.png`、`预览-大王酸浆鱿-v1-整屏.png`，以及
`大王酸浆鱿-v1.release.json`。正式场景与独立字符实时预览均默认使用 v1。

## 全部本地鱼体分层重建

从 `engine\approved_models` 的七层已验收数据重建全部 20 种生物、近中远三组，
共 60 个体积模型。保留原字符、颜色、透明度和纹理，按二维轮廓距离生成前后
表面与侧壁，并把主体、头、眼、尾、鳍、触须等写成稳定部件名。生成物不自动
接入运行壁纸。

```powershell
python engine\fish_vector_rebuild.py --approved
```

本次候选位于 `engine\model_drafts\2026-12-05-fish-approved-v1\`：
`review-01.png` 至 `review-04.png` 是壁纸字符表面的近景左/正/右转、中景和
远景四页复核图；`metrics.json` 记录 60 模型和性能，`shapes.json` 保存 60 份
`glyph-shape/1` 摘要，`fish-approved-v1.ascai.md` 是可重放单文件版本。
