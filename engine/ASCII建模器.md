# ASCII 字符建模器

双击项目根目录的 `启动字符建模器.cmd`。在窗口中可以从图片新建字符模型，
或载入已有鱼种；左键绘制、右键擦除，`Ctrl+Z` 撤销笔画。保存的 JSON 可重新打开。
近、中、远景分别编辑。每个景别的图层可增删、改名、排序和设置透明度；
字符可以单独设置颜色、透明度、水平和垂直的 1/16 字符错位。

预览使用壁纸同一套 GDI 字符字形与颜色合成核心。窗口显示静态模型，
下面的验收图展示对应方向和景别；它不能单独证明游动流畅或场景光照效果。
字符模型保存的是
字符、颜色和图层数据，不把输入图片当作壁纸纹理。

## CLI：AI 和脚本调用

以下命令在项目根目录的 PowerShell 运行；`python` 也可以替换为本机解释器的绝对路径。

```powershell
python engine/ascii_model_cli.py --help
python engine/ascii_model_cli.py species
python engine/ascii_model_cli.py import-image 'D:\图片\鲸鱼.png' 'D:\模型\鲸鱼.json' --width 160
python engine/ascii_model_cli.py import-species blue_whale 'D:\模型\蓝鲸草稿.json'
python engine/ascii_model_cli.py inspect 'D:\模型\蓝鲸草稿.json'
python engine/ascii_model_cli.py inspect 'D:\模型\蓝鲸草稿.json' --cells
```

图像导入默认使用 `natural` 字符模式：先把每个字符格扩为 4×4 墨迹采样，
再按覆盖误差选择 `≋≈~·:/\\+*=` 等自然字形。旧的亮度斜坡 `ramp`，以及
`ascii`、`shade` 模式可在命令行通过 `--glyph-mode` 切换。

成功的 CLI 命令通过标准输出返回 JSON；自动测试进度写到标准错误，AI 可按退出码与 JSON 结果判断。
`import-species` 优先读取已验收模型；没有已验收版本时从壁纸运行版的模型生成可编辑草稿。
图片默认按左上角取背景色并裁掉空白边缘；`--tolerance` 调整背景容差，
`--keep-background` 保留背景，`--no-crop` 保留边缘。图片转换是草稿，
对低分辨率或复杂背景的图片仍需人工修改；三个景别各自保存，互不覆盖。

批量修改用 UTF-8 JSON 操作数组：图层索引从底层 0 开始，图层名必须唯一。

```json
[
  {"op":"layer_add", "lod":"near", "name":"尖刺", "opacity":200},
  {"op":"set", "lod":"near", "layer":"尖刺", "x":40, "y":3,
   "char":"^", "color":"#f0b080", "alpha":230, "ox":3, "oy":0},
  {"op":"erase", "lod":"near", "layer":"尖刺", "x":41, "y":3}
]
```

```powershell
python engine/ascii_model_cli.py apply 'D:\模型\蓝鲸草稿.json' 'D:\模型\操作.json'
python engine/ascii_model_cli.py apply 'D:\模型\蓝鲸草稿.json' 'D:\模型\操作.json' --output 'D:\模型\另一版本.json'
```

`apply` 也支持从标准输入读取 UTF-8 JSON 操作（用 `-` 作为操作文件名），支持
`layer_remove`、`layer_move`（`position`）、`layer_visible`（`visible`）、
`layer_opacity`（`opacity`）、`layer_rename`（`name`）和 `resize`（`width`、`height`）。
缩小画布会丢字符时默认报错；明确设置 `"crop": true` 才裁切。整个操作数组
检查通过后才替换文件；任何操作失败时原文件保持不变。

## 渲染验收与安装

```powershell
python engine/ascii_model_cli.py preview 'D:\模型\蓝鲸草稿.json' --species blue_whale --output 'D:\模型\蓝鲸预览.png'
```

此命令先运行项目自动检查，再使用壁纸的字符合成和游鱼模型管线输出近、中、远景
及两个方向的预览。章鱼和水母输出两个时刻。预览旁边生成同名 `.review.json`
凭据，记录模型、渲染代码及预览图片的哈希。自动测试通过后仍要查看预览，
确认物种特征、轮廓和层叠效果符合要求；图片转换不自动上桌面。

只有实际查看预览并决定接受后，才执行：

```powershell
python engine/ascii_model_cli.py approve 'D:\模型\蓝鲸草稿.json' --species blue_whale --preview 'D:\模型\蓝鲸预览.png' --reviewed
```

任何模型、预览图或相关代码变化都会使旧凭据失效，须重新生成预览。安装后的
模型会在壁纸进程重启后加载；被替换的已安装模型保存在 `approved_models/history/`。
壁纸启动默认使用当前运行版的模型快照，只有验收指纹相符的模型才覆盖对应鱼种。
图层采用稀疏存储，空图层开销较低；
大量重叠字符会增加渲染时间和内存占用。字符透明度在渲染时按约 16 个等级量化。
