---
title: 工作习惯转 Skill
type: method
description: 什么固定动作值得做成 skill、怎么拆、怎么写、怎么验收
created: 2026-11-28
updated: 2026-11-28
tags: [skill, SOP, 工作习惯]
---

# 工作习惯转 Skill

> 反复做的事，不要只写成一篇说明，要做一个 skill。
> skill 是给 Agent 的工具书：触发时加载，按步骤执行，能调脚本，能验收。

## 一、skill 是什么

一个 skill 就是一个文件夹：

```text
<skill-name>/
  SKILL.md          必需；YAML frontmatter 只有 name + description
  scripts/          可选；确定性代码
  references/       可选；按需加载的细则
  templates/        可选；可复制模板
```

三层加载：

1. **发现**：启动时只读 `name` 和 `description`，决定要不要用；
2. **激活**：判断相关后，读 `SKILL.md` 正文；
3. **执行**：正文指向的 `references/`、`scripts/`、`templates/`，用到才读。

所以：**description 决定它会不会被用，正文只写这一步怎么做，细则往下沉。**

参考：

- Anthropic, *Equipping agents for the real world with Agent Skills*：https://www.anthropic.com/research/equipping-agents-for-the-real-world-with-agent-skills
- Claude Platform Docs, *Agent Skills overview*：https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview
- Strands Agents, *agent-sop*：https://github.com/strands-agents/agent-sop

## 二、什么习惯值得做成 skill

四个条件同时满足：

| 条件 | 判断 |
|---|---|
| 重复 | 已经做过 3 次以上，或每周都会做 |
| 稳定 | 步骤基本固定，不会每次大改 |
| 可触发 | 能用一句话说清「什么时候该用它」 |
| 可验收 | 做完有明确标准：能跑、能查、能回原文、能过审校 |

**不该做成 skill 的：**

- 一次性任务（「帮我写这篇稿」——那是任务，不是能力）；
- 纯判断、没有稳定步骤（「帮我想想定位」——那是脑，不是手）；
- 每步都要你现场拍板、流程每次都变；
- 只是查一个文件是否存在（启动顺序里已有的事，不再包一层）。

## 三、一个 skill 只做一件事

反例：一个 skill 同时管「找资料、写稿、排版、发布、复盘」——触发词打架，正文过长，改一处伤全身。

正例：把流程拆成单一职责，主 skill 只编排：

```text
收件 skill      输入 → 分流
铸卡 skill      经验 → 卡片
项目 skill      项目状态 → 下一步
复盘 skill      结果 → 判断变化
```

复杂流程用「主 skill 编排 + 子 skill 执行」，不把五件事塞进一个 `SKILL.md`。

## 四、确定性交给脚本，判断交给 AI

| 类型 | 谁做 | 例子 |
|---|---|---|
| 对就是对、可回归 | 脚本 | 建目录、去重、索引、备份、格式转换 |
| 需要理解、会变 | AI | 这条信息值不值得入档、这个方案说明什么、这段文字像不像 AI 写的 |

判断标准：**同一输入第二次跑，结果必须一样 → 脚本；允许不一样、但要讲理 → AI。**

## 五、SKILL.md 模板

```markdown
---
name: <kebab-case>
description: <做什么、什么时候用、不用于什么>
---

# <中文名>

## 定位
这一步解决什么问题；在整条链路里接谁、交给谁。

## 启动检查
| 用户意图 | 动作 |
|---|---|
| ... | 读 references/xxx 或运行 scripts/xxx |

## 流程
1. ...
2. ...

## 输出
产出什么文件/格式，落到哪。

## 边界
不做什么；哪些必须人工确认；隐私红线。

## 失败时
缺数据怎么办、跑不通怎么办、什么时候停下来问。

## 可复用资源
- references/...
- scripts/...
- templates/...
```

`description` 写法：先写「做什么」，再写「什么时候用」，最后写「不用于什么」；把用户会说的原话放进去。

## 六、验收清单

- [ ] `description` 能在正确的时候触发，错误的时候不触发；
- [ ] 正文只写这一步，不把上下游都塞进来；
- [ ] 有明确的输入和输出；
- [ ] 确定性逻辑有脚本，能重复跑出同样结果；
- [ ] 脚本有回归测试或至少一个可复现的验收命令；
- [ ] 中间产出落文件，能断点续跑；
- [ ] 有边界：不做什么、什么必须人工确认；
- [ ] 有失败路径：缺数据、路径不对、权限不足时怎么办；
- [ ] 引用外部资料用路径，不复制正文；
- [ ] 版本号和变更记录写清「为什么改、依据什么」。

## 七、一个完整例子

**习惯**：每周五整理本周客户/合作方反馈，归成问题，决定下周跟进谁。

值得做成 skill 吗？

- 重复：每周都做 → 是；
- 稳定：收集 → 归类 → 排优先级 → 出跟进清单 → 是；
- 可触发：「整理本周反馈」 → 是；
- 可验收：产出一张问题簇表和一张跟进清单 → 是。

拆法：

```text
feedback-collect skill   收集原始反馈 → 去重、标来源
feedback-cluster skill   合并成问题簇 → 按频次和影响排序
followup-plan skill      问题簇 → 下周跟进清单
```

每个 `SKILL.md` 只写自己那一步；主 skill 用自然语言串起来。
中间产物落文件（`本周反馈.md`、`问题簇.md`、`跟进清单.md`），断点可续。

**反例**：「帮我写一篇关于客户反馈的文章」——一次性任务，不该做成 skill。

## 八、和 knowledge-base-builder 的关系

`knowledge-base-builder` 是建库的基座，它自带八个日常模块（收件、铸卡、项目、复盘、体检等），
这些模块本身就是 skill 模板。

你先用它把库建起来、把一条回路跑顺；回路里反复出现的固定动作，再按本文方法固化成新 skill。
**先跑回路，再固化 skill；不要一上来写十个 skill。**
