"""bountyaudit —— 赏金结算与逐轮留档（仅使用 Python 标准库）。

数据结构（题面要求的「目标 -> 贡献表 + 目标 -> 结算历史」两级结构）
------------------------------------------------------------------
``BountyAudit._states`` 是第一级：``目标名 -> _TargetState``。每个
``_TargetState`` 持有第二级的两张表：

* ``contrib``：贡献表，``玩家 -> 本轮累计贡献量``；
* ``history``：结算历史，按轮次保存每次结算的份额字典
  （``玩家 -> 份额``，每轮份额之和为 1）。

另有 ``demand``（目标需求数，构造时登记并校验）与 ``accumulated``
（本轮贡献总量，credit 时增量维护，使 ``progress`` 为 O(1)）。

所有读写都只落在单个目标的账本上：``credit`` / ``progress`` /
``settle`` / ``history`` / ``rounds`` 均为 O(1) 或仅遍历该目标自己的
贡献表（结算分摊），绝不扫描全部目标。二十万次 credit 分散在两百个
目标上因此是线性开销。

语义与边界
----------
* 构造参数 ``targets`` 必须是 ``目标 -> 正需求数`` 的映射；非映射、
  空映射、需求为 0 / 负 / 非有限数均抛 ``ValueError``。
* ``credit``：player 必须是非空字符串，n 必须是正数（拒绝 0、负数、
  非数值、NaN/Inf）；目标未登记抛 ``KeyError``。合法累加返回 ``True``。
* ``progress``：返回当前轮（上次结算之后）该目标的贡献总量。
* ``settle``：把本轮贡献按比例换算成份额（和为 1），快照进 ``history``
  并清空本轮贡献；本轮没有任何贡献时返回 ``None`` 且不新增历史轮次。
* ``history(target, k)``：返回第 ``k`` 次结算份额的副本（k 从 0 起）；
  k 越界抛 ``IndexError``。返回副本，外部修改不会污染档案。
* ``rounds(target)``：返回已结算轮数。
"""

import math
from collections.abc import Mapping


def _is_positive_finite_number(value):
    """n / 需求数 是否为可参与累加的正有限数值（bool 按其整数值处理）。"""
    if isinstance(value, bool):
        return value is True  # True 视作 1（合法），False 视作 0（非正）
    if not isinstance(value, (int, float)):
        return False
    if isinstance(value, float) and not math.isfinite(value):
        return False
    return value > 0


class _TargetState:
    """单个目标的账本：需求数 + 本轮贡献表 + 逐轮结算历史。"""

    __slots__ = ("demand", "contrib", "history", "accumulated")

    def __init__(self, demand):
        self.demand = demand
        # 贡献表：player -> 本轮累计 n
        self.contrib = {}
        # 结算历史：第 k 项是第 k 次结算的份额字典快照
        self.history = []
        # 本轮贡献总量（增量维护，progress 直接返回）
        self.accumulated = 0


class BountyAudit:
    """多目标赏金账本：按目标独立累计贡献、结算分摊并永久留档。"""

    def __init__(self, targets):
        if not isinstance(targets, Mapping):
            raise ValueError("targets 必须是 目标 -> 需求数 的映射")
        if len(targets) == 0:
            raise ValueError("targets 不能为空映射：至少登记一个目标")

        # 第一级结构：目标 -> 该目标的账本（贡献表 + 结算历史）
        self._states = {}
        for target, demand in targets.items():
            if not _is_positive_finite_number(demand):
                raise ValueError(
                    "目标 %r 的需求数必须为正有限数，得到 %r" % (target, demand)
                )
            self._states[target] = _TargetState(demand)

    # ------------------------------------------------------------------
    # 内部辅助
    # ------------------------------------------------------------------
    def _state(self, target):
        """取目标账本；未登记抛 KeyError（题面允许 ValueError/KeyError）。"""
        try:
            return self._states[target]
        except KeyError:
            raise KeyError(target) from None

    # ------------------------------------------------------------------
    # 公开 API
    # ------------------------------------------------------------------
    def credit(self, target, player, n):
        """向 ``target`` 的 ``player`` 累加 ``n``；成功返回 ``True``。

        非法参数或未登记目标直接抛异常，且不产生任何副作用。
        """
        if not isinstance(player, str) or player == "":
            raise ValueError("player 必须是非空字符串")
        if isinstance(n, bool):
            n = int(n)
        if not isinstance(n, (int, float)):
            raise ValueError("n 必须是正数值，得到 %r" % (n,))
        if isinstance(n, float) and not math.isfinite(n):
            raise ValueError("n 必须是有限数")
        if n <= 0:
            raise ValueError("n 必须为正数，得到 %r" % (n,))

        state = self._state(target)
        state.contrib[player] = state.contrib.get(player, 0) + n
        state.accumulated += n
        return True

    def progress(self, target):
        """返回 ``target`` 当前轮的累计贡献量（结算后归零）。"""
        return self._state(target).accumulated

    def settle(self, target):
        """结算 ``target`` 本轮贡献，返回 ``玩家 -> 份额`` 字典。

        份额按贡献占比计算，所有份额之和为 1；结果快照入该目标的
        结算历史，随后清空本轮贡献。本轮无贡献时返回 ``None``。
        """
        state = self._state(target)
        if not state.contrib:
            return None

        total = state.accumulated
        # 只遍历本目标自己的贡献表；份额 = 个人贡献 / 本轮总量
        shares = {
            player: amount / total
            for player, amount in state.contrib.items()
        }

        # 留档快照（此后贡献表会被清空，档案必须独立持有）
        record = dict(shares)
        state.history.append(record)

        # 开启新一轮：贡献表与进度归零，历史保留
        state.contrib = {}
        state.accumulated = 0

        # 返回副本：调用方改写返回值不影响已归档的当次结果
        return dict(record)

    def history(self, target, k):
        """返回 ``target`` 第 ``k`` 次结算的份额字典副本（k 从 0 起）。

        k 越界（含超过轮数）由列表索引抛 ``IndexError``。
        """
        state = self._state(target)
        return dict(state.history[k])

    def rounds(self, target):
        """返回 ``target`` 已完成的结算次数。"""
        return len(self._state(target).history)
