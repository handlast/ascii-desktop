# 大模型如何选择字符动作

`glyph-actions/1` 是一份可编辑动作配方。选择对象、预设与参数，不写 Python，也不逐字符提交位置。预设按语义命名，底层仍复用 `glyph-motion/1` 的平移、旋转、缩放、骨骼摆动和相位错开的链式波动。配方在出帧前只编译一次；实时路径仍只求原有轨道。

## 运行兔子和方块示例

在仓库根目录运行：

```powershell
python engine/action_demo.py demo-actions
python engine/action_library.py demo-actions/action-demo.source.json demo-actions/action-demo.catalog.json
python engine/action_library.py demo-actions/action-demo.source.json demo-actions/action-demo.compiled.json --recipe demo-actions/action-demo.recipe.json
python engine/glyph_scene_io.py demo-actions/action-demo.compiled.json --time 0.125
python engine/glyph_scene_io.py demo-actions/action-demo.compiled.json --shape-at 0.125
```

只改 `action-demo.recipe.json`，重跑编译和重放。例如把耳朵动作的 `amplitude_deg` 从
18 改为 25；把 `bone` 从 `ear-left` 改为 `ear-right`，即可让另一只耳朵摆动；
也可以给兔子的 `foreleg`、`hindleg` 加 `walk`，与摇尾叠加。方块示例同时绕 y
轴翻转、沿 x 拉伸、沿 y 压缩。示例的站姿是模型预设的站姿，并不是把任意几何
自动摆成站立。

## 给模型的约定

把 catalog 和当前 recipe 给模型：只输出符合 `glyph-actions/1` 的 JSON。只能使用
catalog 中的动作、实体 ID、真实骨骼 ID 及参数范围；用户没要求的动作保持不变。
未绑定该关节或动作不可能时，指出缺少什么，不编造 ID。链条必须按直接父→子的
顺序排列；并行修饰直接写在同一 actions 数组里。

配方替换目标实体的动作轨道，保留基础姿态和未指定实体。角度单位为度，频率单位
为 Hz，缩放量以该轴基础尺寸的百分比表达。每个实体同一轴最多一个缩放类动作；
站姿也不能重复。节奏、翻转、摆动目前是连续或循环动作，不支持带开始/结束时刻
的编排、走路的脚底约束、真实跳跃物理或自动建骨骼。扩充语义动作从
`engine/action_library.py` 的 `ACTIONS` 注册表开始；已有底层类型可以换一套默认
参数再复用，增加新的底层运动类型才需要扩大发动机能力。

## 机械和魔法使用同一动作配方

| 动作 ID | 约定 |
|---|---|
| `hinge_cycle` | 一根骨骼在基础角与基础角加 `sweep_deg` 之间往复。 |
| `motor_spin` | 一根骨骼按带正负号的转速 `rpm` 连续旋转。 |
| `linear_slide` | 整个独立实体沿选定锚点轴往复。附件/滑台应独立建实体，不是骨骼平移。 |
| `gripper_cycle` | 两个同父骨骼各转总开合角的一半，方向相反。 |
| `gear_pair` | 两个同父骨骼模拟外啮合，第二个以反向齿数比旋转。不模拟真实接触、啮合相位或转矩。 |
| `rune_spin`、`orbit` | 符文环旋转或围绕已绑定的骨骼枢轴公转。 |
| `energy_pulse`、`sigil_rise` | 阵心大小脉动，或让符印来回升降。 |

```powershell
python engine/mechanical_demo.py demo-mechanical
python engine/magic_demo.py demo-magic
python engine/interaction_demo.py demo-contact
```

配方里的机械驱动不能与别的动作同时写入同一根骨骼的同一轴（或同一滑台轴）。
动作本身不预测物体接触，也不提供真实机械控制。魔法阵没有另开运行器，
继续用 `glyph_scene_io.py` 的 `--time` 和 `--shape-at` 重放或检查。

## 连续重放的性能

对连续播放，`glyph_scene_io.prepare_source(source)` 一次解析并冻结几何和轨道，
随后反复调用 `prepared.render(t)`。编辑配方后重新准备一次。静态字符数据
不必每帧重新建立 Python 对象；变形、采样与投影仍按实际时间逐帧计算。

```powershell
python engine/benchmark_action_replay.py demo-mechanical/mechanical-demo.compiled.json --frames 120
```

这是离屏 CPU 比较，不含 Windows 窗口绘制或碰撞图层，不可用作整屏帧率。
