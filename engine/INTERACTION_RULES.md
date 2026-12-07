# 声明式交互世界

交互层把“模型能画什么”和“世界会发生什么”分开。上游模型描述对象、
部位、动作和规则；本地运行时只执行经过校验的事件、条件和操作，不运行模型
临时生成的 Python。

## 对象边界

- 一个 `VectorEntity` 是一个稳定的整体对象，拥有唯一 ID。
- 每个字符继续通过 `part` 指向身体、头部、根、叶片等部位。
- `InteractionActor` 在实体外面增加标签、性状、状态、位姿偏移、可见性和持有关系。
- 投影后的字符格保留所属实体和 `glyph_index`，因此点击命中的永远是一个整体；
  内部坐标用于判断具体是哪个部位被点中。

## 当前世界规则

### 物理层

- 整体使用 `aabb / ellipse / capsule / disc / mesh` 声明碰撞意图。
- 当前运行期接触检测使用投影后的整体包围盒，供碰撞、接近和场景过滤使用。
- `hold / release / translate / hide / show` 只改变世界状态，不删除实体记录。
- 物体被消耗后仍保留状态和来源，后续可查询“它被谁吃掉”，不是静默移除。

### 生物层

- 食物通过 `edible`、`food_class` 等标签和性状声明。
- 取食者通过 `diet` 声明可食用类别。
- 喂食规则必须同时满足持有、可食、类别和取食者状态条件。
- 取食完成后物品变为 `consumed` 并隐藏，取食者进入 `fed` 状态。

### 魔法/第三世界

- 第三世界的准确名称尚待确认；规则运行时暂以 `magical` 作为扩展槽。
- 魔法规则与物理、生物规则共用事件、条件、状态和对象关系，只增加新的受控操作内核。
- 在出现真实需求前不实现抽象施法系统，避免把未经验证的术语固化成代码。

## 规则格式

格式为 `interaction-rules/1`。当前事件是 `click` 和 `contact.enter`，域是
`physical / biological / magical`。

```json
{
  "id": "rabbit-eats-carrot",
  "domain": "biological",
  "when": {
    "event": "click",
    "target": {"category": "animal", "has_tag": "rabbit"}
  },
  "require": [
    {"subject": "held", "has_tag": "edible"},
    {"subject": "target", "trait": "diet", "includes": "plant"}
  ],
  "do": [
    {"op": "set_state", "subject": "held", "key": "consumed", "value": true},
    {"op": "hide", "subject": "held"},
    {"op": "release"},
    {"op": "set_state", "subject": "target", "key": "fed", "value": true}
  ]
}
```

可用操作：

| 操作 | 作用 |
|---|---|
| `set_state` | 写入对象状态，例如 `grounded`、`fed`、`consumed` |
| `translate` | 对对象当前显示位姿施加三轴偏移 |
| `reset_pose` | 恢复对象创建时的初始位姿并清除临时偏移 |
| `hold` / `release` | 建立或解除世界级持有关系 |
| `hide` / `show` | 改变可见状态，不删除对象记录 |
| `schedule` | 在指定延迟后向一个对象派发自定义事件 |
| `emit` | 记录供场景或后续规则消费的语义事件 |

`require` 当前支持对象存在、可见性、标签、状态值和性状包含关系。所有条件在
执行动作前统一判断，未知字段或操作会在加载规则时直接失败。

## 示例

- 规则：[carrot-rabbit.json](examples/interaction-rules/carrot-rabbit.json)
- 胡萝卜语义模型：[interactive-carrot.json](examples/semantic-plan/interactive-carrot.json)
- 兔子语义模型：[interactive-rabbit.json](examples/semantic-plan/interactive-rabbit.json)
- 实时入口：`python engine/ascii_wallpaper.pyw --preview --scene interaction-lab`

示例闭环现在是：

```text
拖动胡萝卜到兔子
→ 胡萝卜 consumed + hidden
→ schedule("carrot.regrow", 5 秒)
→ reset_pose + show
→ carrot 恢复 grounded
→ rabbit 恢复可再次取食
```

定时事件仍经过同一套规则校验、目标匹配和状态条件，不是场景里额外写死的“五秒后
显示某个对象”。

## 已知边界

- 当前接触检测是屏幕空间整体 AABB，尚未实现刚体速度、恢复系数、重力或连续碰撞。
- 当前持有状态支持预览窗口和桌面上的按下、移动、释放；尚未支持多指、惯性拖拽
  和对象间绑定拖动。
- `emit` 仍只记录事件；`schedule` 已进入可执行事件队列，但延迟事件尚缺持久化、
  去重和多目标广播。
- 视觉身份仍需按对象类别单独验收；规则通过不等于模型外观通过。
