# 咒域 · 日漫 3D 动作沙盒

## 启动

双击 `启动黑客松-日漫3D版.cmd`。服务监听本机
`http://127.0.0.1:8765`，浏览器画面只是 Three.js 表现层；战斗裁决、
领域对拼、技能与建筑塌方继续由既有 Python 引擎负责。

## 操作

- `C`：依次切换 `CINEMATIC`、`ORBIT`、`PLAYER` 三种镜头。
- `T`：切换 0.25× 子弹时间。
- `R`：重置战局。
- `ORBIT`：鼠标拖拽 360° 环绕，滚轮推拉。
- `PLAYER`：`WASD` 移动五条悟，`1` 苍、`2` 赫、`3` 无限制茈、`4` 黑闪。
- 拖入 `.vrm` / `.glb`：替换五条悟外观；VRM 由
  `@pixiv/three-vrm 3.6.1` 解析，GLB 由 Three.js `GLTFLoader` 解析。
- 底部输入框：自然语言实时改写战场；右侧 `RULE LOG` 展示编译器输出的
  `rule-dsl/1` JSON。

## 结构

- `engine/web_bridge.py`：FastAPI 静态托管、WebSocket 60Hz 状态流、命令桥。
- `engine/prompt_rule_compiler.py`：本地确定性规则编译器，开放
  `llm_provider` 回调；模型输出仍要经过同一份动作/参数 allowlist。
- `web/anime_arena.js`：Toon 材质与反法线描边、角色骨架、三机位、
  Impact Frame、领域/斩击/弹道/碎块 GPU 表现。
- `web/vendor/three` 与 `web/vendor/three-vrm`：本地依赖及 MIT 许可证，
  舞台现场不依赖 CDN。

## 示例规则

- `重力减半`
- `召唤黑洞吞噬大楼`
- `给五条悟满血并放无限制茈`
- `召唤魔虚罗`
- `把宿傩体型放大1.5倍`
- `开启 0.25x 领域对波`

## 验收入口

```powershell
python -m unittest discover -s engine -p "test_*.py"
python engine\web_acceptance.py --duration 20
python engine\web_browser_acceptance.py
python engine\web_browser_acceptance.py --vrm path\to\model.vrm
```

`web_browser_acceptance.py` 使用已安装的 Edge，以 `1920 × 1080`、
设备像素比 1、全画质运行；同时验证三机位、玩家移动、规则 JSON、
GLB 拖入、冲击帧和 200 FPS 门槛。它不会启用自动降分辨率。最新实测
`514.77 FPS`、P95 帧间隔 `3.6 ms`，该数值是关闭 VSync 的渲染余量压力
测试，日常画面仍遵循显示器刷新率。

自动拖入门禁内置最小 GLB 检查；传入 `--vrm` 时会额外验证真实 VRM
解析、Humanoid 骨骼驱动、Toon 材质替换和角色接入战局。官方
`VRM1_Constraint_Twist_Sample.vrm` 已完成端到端拖入验收。
