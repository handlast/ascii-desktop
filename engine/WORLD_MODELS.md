# 统一字符世界模型

`world_rules.py` 把动物、植物、建筑、机械、魔法和器物都表示为同一种
`VectorEntity`。类别只约束语义和可用行为，不为每类对象另写一套渲染器。

## 统一对象契约

每个对象必须提供：

- `category`：六类之一，决定必需部件、允许行为和碰撞体。
- `entity.glyphs`：逐字符位置、法线、颜色、透明度与部件标签。
- `entity.bones`：可选的关节树；可动部件必须用骨骼权重绑定。
- `behavior`：`static`、`swim`、`struggle`、`cruise`、`seal` 等动作语义。
- `collision`：`aabb`、`ellipse`、`capsule`、`disc` 或 `mesh`。
- `entity.geometry_source`：可追溯的构造器，避免来源不明的模型进入场景。

同一帧中的对象统一经过：

```text
语义校验 -> 姿态采样 -> 逐字符投影 -> z-buffer 遮挡
-> 场景深度合成 -> ASCAI/桌面字符表面
```

每个对象的 `semantic_document()` 都返回同一套
`semantic-composition/1`：字段含义、部件角色、插槽、动作参数、骨骼目标与
碰撞约束一致。模型不需要记忆某个物种的字符图，只需查询结构并组合声明式动作。

动物鱼体和机械、魔法、建筑共同使用 `semantic_composition.py` 的插槽和动作执行器；
`compose()` 可以把任意可渲染实体安装到动物的 `dorsal`、`mouth`、`ventral`、
`rear`，或机械/建筑/魔法的 `root` 插槽。组合后仍逐字符保留来源部件、法线、
透明度和骨骼命名空间。

## 类别门禁

| 类别 | 必需部件 | 典型行为 | 碰撞 |
|---|---|---|---|
| 动物 | `body`, `head` | `idle`, `swim`, `walk`, `fly`, `crawl`, `struggle` | ellipse, capsule, aabb |
| 植物 | `root`, `stem` | `sway`, `grow` | aabb, ellipse |
| 建筑 | `foundation`, `structure` | `static`, `collapse` | aabb, mesh |
| 机械 | `body`, `mechanism` | `static`, `cruise`, `operate` | aabb, capsule, mesh |
| 魔法 | `ring`, `core` | `pulse`, `rotate`, `seal` | disc, mesh |
| 器物 | `body` | `static`, `float`, `carry` | aabb, ellipse, mesh |

类别、行为或碰撞方式不匹配时，对象在构造阶段直接失败，不自动猜测缺失结构。

## 新增对象

1. 选择类别并给每个字符标注语义部件。
2. 可动部件建立骨骼，字符权重必须合计为 1。
3. 在构造器中记录唯一的 `geometry_source`。
4. 写明行为和碰撞体，再交由 `MythicReefAquarium` 或其他场景组合。
5. 运行 `engine/test_world_rules.py`，并在壁纸字符渲染器中检查近中远尺度、
   遮挡、动作和实际性能。

## 当前样板

`MythicReefAquarium` 组合了：

- 礁石遗迹：建筑，静态，带地基、残拱和古纹饰。
- 海沟潜水艇：机械，巡航，尾桨由骨骼旋转。
- 上古封魔大阵：魔法，双层符文环反向旋转，阵心有裂口。
- 脱阵小恶魔：动物，挣扎，双臂和尾巴按骨骼运动。
- 发光礁珊瑚：植物，从礁石根部长出分枝，枝梢随海流摆动。
- 潮汐罗盘：器物，悬浮旋转，指针由同一套动作内核驱动。

独立预览入口：

```powershell
python engine/ascii_wallpaper.pyw --preview --scene mythic
```
