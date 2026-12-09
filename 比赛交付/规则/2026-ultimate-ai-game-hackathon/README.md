# Ultimate AI Game Hackathon 规则快照

最后核对：2026-12-07（UTC）

本目录保存 Starfield Labs「Ultimate AI Game Hackathon」的离线规则基线。
`evidence/` 中的官方原始页面和同名文本是证据；本目录的中文文档是为了开发与
提交执行而制作的可读摘要，不替代官方原文。

开始本赛事相关开发前，先读
[`开发规则.md`](开发规则.md)。准备提交时，逐项使用
[`提交清单.md`](提交清单.md)。

## 赛事摘要

- 名称：Ultimate AI Game Hackathon
- 形式：全线上；当前官方证据没有发现线下签到或线下决赛要求。
- 开放范围：全世界，参赛者须年满 18 岁。
- 团队：1 至 6 人，可以单人参赛。
- 费用：免费。
- 构建期：2026-11-30 18:00 GMT+1 至 2027-01-31 23:59 GMT+1。
- 主题：借助 AI 制作一款可以实际游玩的游戏；任意类型、平台和引擎。
- 核心限制：游戏本身必须为本赛事新建。引擎、库、模型和参赛队自己的早期工具
  可以复用，但必须在公开 README 中说明复用了什么。
- 评判：Gameplay、Use of AI、Technical execution、Architecture and code。
  当前快照没有最终权重，页面称权重将在 kick-off 公布。

## 规则优先级

发生冲突时按以下原则阅读，并把无法消解的冲突留在提交前的人工核验项：

1. Starfield Labs Terms 是平台使用协议。其条款明确：事件规则与平台条款冲突时，
   以平台条款为准；但事件在行为或资格方面设置了更严格要求时，适用更严格要求。
2. 本赛事页的专门规则。通用 Hackathon Rules 明确写明：如果赛事页与本页不同，
   以赛事页为准。
3. Starfield Labs 通用 Hackathon Rules，用于赛事页没有另作规定的事项。
4. FAQ 用于解释注册、团队、评审、提交和代理操作，不覆盖正式规则。
5. Code of Conduct 在赛事、团队聊天、项目、Discord、个人资料以及 Agent 操作中
   全程适用。

## 官方证据

以下 SHA-256 是对 `evidence/*.html` 原始抓取内容的校验值：

| 来源 | 本地证据 | 抓取时间 | SHA-256 |
|---|---|---|---|
| 赛事页 | `evidence/event-page.html` | 2026-12-07T03:06:52Z | `7ea0ef392035da7dec28728c066156263ba2b65ef7ffc1fccfff1590fdc19ac8` |
| 通用赛事规则 | `evidence/hackathon-rules.html` | 2026-12-07T03:08:35Z | `6548ff1e157a2baa808d6e3400d2c39b30e91df8c634763a6692c0be518765f8` |
| FAQ | `evidence/faq.html` | 2026-12-07T03:12:21Z | `245487968e49c726c0e5cebcf88d40c23e32ed45f4d1dbcb4c3209c5285603c4` |
| 行为规范 | `evidence/code-of-conduct.html` | 2026-12-07T03:12:21Z | `e2ee79504024b7ba0bea2ae017d9f5585bc9a1e5144465dc9f09a796da91be60` |
| 平台条款 | `evidence/terms.html` | 2026-12-07T03:08:20Z | `7ad3efd306f1fb4a1fc4536a870197b7007a1a9166eeb089d7a343673fe6de16` |

官方地址：

- 赛事页：https://starfieldlabs.ai/ai-hackathons/ultimate-ai-game-hackathon
- 通用规则：https://starfieldlabs.ai/hackathon-rules
- FAQ：https://starfieldlabs.ai/faq
- 行为规范：https://starfieldlabs.ai/code-of-conduct
- 平台条款：https://starfieldlabs.ai/terms

每个来源另有 `.txt` 可读提取件以及记录了状态码、抓取时间、原始 URL 和哈希的
`.metadata.json`。不要手改 `evidence/`；它是审计基线。

## 已发现的页面不一致

- 赛事页的结构化日期和主事件信息明确写明 kick-off 为 2026-11-30 18:00
  GMT+1；内嵌日程正文仍保留“kick-off date to be announced”的旧文案。开发计划
  采用结构化日期，并保留“日程可能调整”的风险。
- 赛事页允许演示视频使用 YouTube 链接或上传；通用规则要求上传最多 5 分钟的
  MP4/WebM（最大 300 MB），且链接不能替代上传。最稳妥做法是两者都准备。
- 赛事页只要求 `playable build link`；通用规则同时提到 live demo URL 和运行平台。
  提交前必须核对实际表单，并优先提供评委无需付费即可直接打开的浏览器 Demo；
  下载包作为后备。

## 刷新规则

临近提交时应重新抓取五个官方来源。保留旧快照，更新新快照及元数据，再同步修订
本目录中文文档，最后运行：

```powershell
python 比赛交付\规则\2026-ultimate-ai-game-hackathon\verify_rules.py
```

校验通过只证明本地证据、哈希和关键规则没有漂移，不证明赛事主办方没有改变规则。
