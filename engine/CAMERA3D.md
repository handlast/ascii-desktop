# 3D 轨道相机

## 开源依据

相机约定参考 raylib 的公开 Camera3D 数学实现：

- 仓库：<https://github.com/raysan5/raylib>
- 固定提交：`c7cb7fb311df9c78b7bb2c08161469919cfc8cc7`
- 许可：Zlib
- 参考文件：`src/raymath.h` 的 `MatrixLookAt`、`MatrixPerspective`，
  `src/rcamera.h` 的相机 eye / target / up、透视 FOV 和轨道移动约定。

本实现是适配字符单元的 Python 重写，不链接或加载 raylib 运行时。下载证据位于
`tmp/open-source-camera/`，其中包含固定提交、原始许可和源码 SHA-256。

## 坐标和投影

- 世界坐标：`+x` 向右，`+y` 向上，`+z` 指向初始观察者。
- 相机：球面轨道围绕 `target`，由 `yaw / pitch / distance / fov_y` 控制。
- 观察基向量：由 eye、target 和 up 计算 right / camera-up / forward。
- 透视除法：距离相机更近的字符投影更大，并继续进入现有逐字符 z-buffer。
- 启用相机后，实体 `anchor` 是世界坐标；未启用相机时仍保持原有屏幕字符格坐标，
  因此现有场景不受影响。
- `cell_aspect` 同时作用于透视投影，避免字符行高造成纵向拉伸。

```text
view_x = dot(right, world - eye)
view_y = dot(camera_up, world - eye)
distance = dot(forward, world - eye)

column = width/2 + view_x/distance * focal
row    = height/2 - view_y/distance * focal/cell_aspect
depth  = -distance  # 越近越大，继续沿用现有遮挡比较
```

## 交互

`magic-caster` 预览支持：

- 鼠标左键拖动：绕场景中心旋转视角。
- 鼠标滚轮：推进或拉远相机。
- 俯仰角限制在约 `±83°`，避免 up 向量翻转和万向锁穿透。
- 视角、俯仰和距离显示在场景左上角。

启动：

```powershell
pythonw engine\ascii_wallpaper.pyw --preview --scene magic-caster
```

## 性能

`OrbitCamera.projector()` 每帧只构建一次 eye / forward / right / camera-up
基向量和焦距，7282 个字符共享同一透视上下文。单骨骼蒙皮走直算路径，
`coverage="source"` 不再生成只供 `detail` 覆盖使用的完整组件映射。

254×70 的 `magic-caster` 原生场景循环（含背景、7282 个字符、深度映射和写格，
不含最终窗口栅格/blit）实测中位约 12.6 ms。紧凑批量路径的单次选格约 3.3 ms；
优化前标量路径中位约 148.4 ms。当前配置上限为 12 FPS，因此此场景已明显高于
该上限。复杂场景压力和边界见 `GLYPH_BATCH.md`。

## 当前边界

- 已完成 CPU `render_frame(camera=...)` 路径；当前由 `magic-caster` 预览使用。
- GPU `GpuVectorEngine` 仍使用其原投影路径；下一阶段需把同一 view/projection
  矩阵搬到 GPU 选格着色器。
- 当前没有平移手柄、相机惯性、触摸双指缩放和双击复位。
- 鼠标滚轮缩放目前只接入预览窗口；桌面背景上的全局滚轮捕获需要额外的 Raw Input
  或低层输入通道。
