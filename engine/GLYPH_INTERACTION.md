# 字符实体：动作、接触、规则与组装

底层通用模型是「实体 + 局部字符向量 + 部件/骨骼 + 实例姿态」。动物、机械、魔法没有各自的运行器。

1. **动作**：`glyph-actions/1` 从动作目录选择预设，编译为现有运动轨道。调整的是关节、轴、角度、速度或行程，而不是每帧重写字符。
2. **输入**：鼠标拖拽只改变实体锚点；要接入 GUI，由 UI 把鼠标位置换成画布列、行，再给 `PreparedContacts.sample(..., base_pose_overrides=...)`。形状和动作不重新解析。
3. **接触**：`PreparedContacts` 使用变形后的三维字符中心及固定世界半径。沿 X 扫描世界包围盒，筛除远处对象，再用三维网格邻域与球体距离确认接触。画面中重叠但深度隔开不会触发。检测是离散采样，球体并集不是封闭实心网格，也没有回弹或连续碰撞。
4. **规则**：`ContactTracker` 给出 enter/stay/exit，`PreparedRules` 按条件创建或移除实体。规则与模板预编译；不在每帧重新解析。进入触发时才改变状态，不是贴住就复制。新增/移除实体后才重建场景几何缓存。
5. **挂接**：`attach_rigid` 把刚性部件按休止态的偏移、旋转和缩放挂到主体或指定骨骼，保留主体自己的骨骼和原始部件。衣服、装饰、机械卡具等均可复用。结果由作者提供模板，也可以用这个函数预先组装；系统不会自行猜测贴合位置。

```json
{
  "id": "evolve",
  "entities": ["rabbit", "armor", "circle"],
  "contacts": [["rabbit", "circle"], ["armor", "circle"]],
  "action": "merge",
  "template": "armored",
  "consume": ["rabbit", "armor"],
  "placement": "authored"
}
```

两条接触关系必须在同一采样同时有效，其中至少一条刚进入。顺序无关，兔子和战甲不必彼此接触。魔法阵留在原地，生成作者模板里用刚性挂接装好的新对象。改用 `spawn` 并去掉 `consume` 可以在保留原物体的情况下生成第三件。规则不做任意几何自动混合。

## 复跑

```powershell
python engine/mechanical_demo.py out/mechanical
python engine/magic_demo.py out/magic
python engine/interaction_demo.py out/contact
python engine/interaction_rules.py out/rules
python engine/evolution_demo.py out/evolution
python engine/benchmark_contact_scale.py --objects 120 --frames 60
```

演化示例以代码模拟两次拖动，不含新增的左键 UI。生成的 JSON 包含源场景、
配方和每一步实际字符画、接触与合成结果，可在无窗口环境查看。
