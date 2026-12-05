# recipeyield

## 题面（可直接粘贴）

制作有折损：一批只出一部分成品，要凑够数量必须多开批，废料还得记账。构造参数 recipes 是 产物 -> {原料: 数量} 的映射，base 是基础材料集合，yield_rate 为 (0,1] 内有限数；单批标称 8 件，实际产出为 yield_rate 乘以 8，否则抛 ValueError。cost(product, qty) 返回考虑折损后的基础材料字典；batches(product, qty) 返回所需批次数；waste(product, qty) 返回多生产出来的废料数；depth(product) 返回链深。边界：配方成环、原料未声明、qty 非正、yield_rate 越界、产物未登记，都要给出确定行为；其中前两类与 qty、yield_rate 非法抛 ValueError，未登记抛 KeyError。硬性能：两千配方、qty 一千、链深五十上一次展开总耗时不超过 300 毫秒；朴素做法重复递归，必然超时。结构性要求：必须维护「产物→(单批材料, 单批产量)」的记忆化表，同一产物只展开一次。领域约束：batches 必须是 ceil(qty / 单批产量)，waste 必须等于 batches*单批产量 - qty。 工作目录为仓库内的 recipeyield/。 验收：cd recipeyield && python -m pytest tests -q。 实现只允许使用 Python 标准库。

## 运行方式

```bash
cd recipeyield && python -m pytest tests -q
```

初始 15 failed（实现前）。仅使用 Python 标准库。

## 字段

- 所属领域：游戏、图形与多媒体
- 子方向：游戏开发
- 任务类型：Bugfix
- 语言/框架：Python 3, pytest
- 环境可复现等级：无外部依赖
