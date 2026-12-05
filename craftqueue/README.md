# craftqueue

## 题面（可直接粘贴）

制作台工位有限，任务不能拆，取消还要精确退料，账必须平。构造参数 stations 为正整数工位数，否则抛 ValueError。enqueue(job, ticks, cost) 排入返回是否成功；tick(n) 推进并返回完成名单；cancel(job) 取消未开始任务返回退还量；spent() 返回累计消耗。边界：job 空串或重复、ticks 非正、cost 为负、n 为负，都要给出确定行为；全部抛 ValueError。硬性能：十万次 enqueue 与 tick 交替执行总耗时不超过 300 毫秒；朴素做法每次重扫全部 job，必然超时。结构性要求：必须维护「每工位游标 + 材料账本」两张结构，推进只动游标。 工作目录为仓库内的 craftqueue/。 验收：cd craftqueue && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd craftqueue && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
