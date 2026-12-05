# bountyaudit

## 题面（可直接粘贴）

结算不能只看当前：每次分赃都要留档，事后要能查第 k 次的份额并校验守恒。构造参数 targets 是 目标 -> 需求数 的映射，否则抛 ValueError。credit(target, player, n) 累加返回是否成功；progress(target) 返回进度；settle(target) 结算返回份额字典或 None；history(target, k) 返回第 k 次结算份额；rounds(target) 返回结算次数。边界：目标未登记、n 非正、player 空串、需求为 0、k 越界，都要给出确定行为；其中前四类抛 ValueError 或 KeyError，k 越界抛 IndexError。硬性能：二十万次 credit 分散在两百个目标上总耗时不超过 250 毫秒；朴素做法每次遍历全部目标，必然超时。结构性要求：必须维护「目标→贡献表 + 目标→结算历史」两级四级结构，结算只遍历该目标。领域约束：每次结算的份额之和必须为 1，history 必须能逐一回放且与当次结果一致。 工作目录为仓库内的 bountyaudit/。 验收：cd bountyaudit && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd bountyaudit && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
