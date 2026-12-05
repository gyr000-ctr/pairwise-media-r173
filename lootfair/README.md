# lootfair

## 题面（可直接粘贴）

权重衰减还不够：同一个人不能连续拿，必须给连续次数封顶。构造参数 members 是 名字 -> 初始权重 的映射，decay 为 (0,1] 内有限数，streak_cap 为正整数，否则抛 ValueError。distribute(n) 返回本次名单；tally() 返回累计；weight(name) 返回当前权重； streak(name) 返回连续获得次数。边界：权重非正、成员表为空、n 为负、decay 越界、streak_cap 为 0，都要给出确定行为；全部抛 ValueError。硬性能：两千成员发十万件总耗时不超过 300 毫秒；朴素做法每件重排全部成员，必然超时。结构性要求：必须维护「当前权重表 + 连续次数表 + 已得除以权重堆」三张结构，发放只动堆顶。领域约束：任一成员连续获得次数不得超过 streak_cap，达上限后必须让给下一个人，且其权重仍按 decay 衰减。 工作目录为仓库内的 lootfair/。 验收：cd lootfair && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd lootfair && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
