# 字符向量的无图描述

`glyph-shape/1` 从本时刻参与绘制的三维字符点直接生成 JSON，而不是从最后的像素或字符画倒推。遮挡和出画面的点仍参与报告。它不需要截图、OCR、视觉模型或外部 API。

```powershell
python engine/glyph_scene_io.py scene.json --shape-at 0
python engine/glyph_scene_io.py scene.json --shape-at 0 --anonymous
python engine/squid_snapshot.py squid-reused.json --shape
python engine/squid_snapshot.py squid-reused.json --shape --anonymous
```

- `extent_xyz` 给出三轴尺寸；`long_axis_profile` 沿最长轴分段，报告每段的横向与深度跨度。
- `projections` 报告 XY、XZ、YZ 三个正交面的整数占用区间。同实体的三个方向用同一格距。不渲染图片，也不假设内部是实心。
- 正常模式可读部件名以及相对于实体最小坐标的范围；匿名模式只保留数字几何、坐标说明和通用编号，不保留实体名、部件名、原字形或描述。
- 鱿鱼复用旧画面时，报告注明实际投影时间和显示时间。整格平移只改变世界原点，不改变形状栅格。
- 这是可核对的形状摘要，不保证单靠摘要就能识别物种或还原完整三维模型；需要逐点数据时读取源 JSON 的向量。部件精细命名依赖真实标注。

文本模型提示示例：

> 只用输入 JSON，不看图片，不使用对象名称。先比较三轴宽度和主轴分段跨度，再举两个投影行区间作为证据，描述轮廓、不对称或突起。不能确定物种时只描述形状。不要把没有采样点的格当成实体孔洞。
