# equiptxn

## 题面（可直接粘贴）

换装要原子：中途有非法槽位就整单不生效，成功后属性只结算一次。构造参数 slots 是非空槽位名序列，否则抛 ValueError。equip(slot, piece, stats) 装扮并返回是否成功；batch(changes) 原子应用返回是否成功；stats() 返回合并属性；rollback() 撤销最近一次成功 batch 返回是否成功。边界：piece 空串、stats 含 NaN、槽位非法、rollback 无历史，都要给出确定行为；其中前三者视为失败或抛 ValueError，无历史返回 False。硬性能：十万次 batch（每次三件）再查一次 stats 总耗时不超过 250 毫秒；朴素做法每次重扫全部槽位，必然超时。结构性要求：必须维护「属性差量账本」，结算只按差量更新，不得全量重算。 工作目录为仓库内的 equiptxn/。 验收：cd equiptxn && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd equiptxn && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
