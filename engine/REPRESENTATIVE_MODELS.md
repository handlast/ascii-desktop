# 代表性语义模型

这一组样机用来验证新的职责边界：大模型只描述对象、部件、骨骼、动作和约束，
本地编译器负责展开全部字符向量。

## 当前样机

- `crab`：椭圆甲壳、复眼和眼柄、八条三关节步足、一对大型螯钳；
  `limb-wave` 驱动腿螯，`breathe` 驱动轻微壳甲起伏。
- `steam-engine`：圆柱锅炉、驾驶室、烟囱、汽包、车轮、轮辐、侧连杆和车灯；
  `rotate` 驱动四个车轮骨骼，其余结构保持刚体。

两种对象都输出 `semantic-composition/1`。每个字符仍可查询位置、法线、材质、
局部方位、部件职责、骨骼权重、受影响动作和最近插槽。

## 模型可直接写的建模计划

`semantic-model-plan/1` 是上层模型真正使用的窄接口。模型只选择几何原语、部件、
关节和动作约束，本地编译器负责展开字符：

```powershell
python engine\semantic_plan.py --schema
python engine\semantic_plan.py `
  engine\examples\semantic-plan\orbital-crawler.json
```

当前原语包括 `ellipsoid / cylinder / box / tube / disc / bar / ring`。每种原语都
带有可组成物件的 affordance，例如圆柱可形成锅炉或管道，圆盘可形成车轮、传送门
或封阵，管可以形成带骨骼的肢体、触手或缆线。

## 查询与预览

```powershell
python engine\representative_models.py crab
python engine\representative_models.py steam-engine
pythonw engine\ascii_wallpaper.pyw --preview --scene constructs
pythonw engine\ascii_wallpaper.pyw --preview --scene magic
```

## GitHub 参考

本轮只借鉴结构和工程分工，没有复制项目素材或代码：

- <https://github.com/alecjacobson/ascii3d>：三角网格先经过空间渲染，再做字符映射。
- <https://github.com/egorshest/webgl-ascii-hero>：3D 模型与字符后处理层分离。
- <https://github.com/Zacsluss/Ascii-3D-Animator>：
  `模型 -> 场景 -> 光照 -> 字符着色器 -> 画布` 的实时管线。
- <https://github.com/MKAbuMattar/asciiquarium-python>：
  `Entity / Animation / Frame / Z-depth / Collision` 分开管理。

因此本引擎不要求大模型一次输出完整点云，而是要求它输出高层结构。逐字符数据只在
需要解释、碰撞或调试时按索引查询。

## 边界

这些是代表性样机，不是最终资产验收。动作正确、几何存在和身份可辨是不同门禁；
当前 Magic 与 Constructs 场景仍需操作者目视确认。
