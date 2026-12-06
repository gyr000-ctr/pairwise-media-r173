"""bountyaudit —— 带结算留档的悬赏贡献记账（仅标准库）。

每次分赃都必须留档：结算不仅把当前贡献折算成份额，还要把这一轮份额快照
写入该目标的历史，事后可按轮次回放并校验守恒（每轮份额之和恒为 1）。

结构上维护「目标 → 贡献表 + 目标 → 结算历史」两级四级结构：

- 第一级：目标登记表 ``_states``，target -> 该目标的独立状态；所有查询先做
  一次字典定位，绝不遍历全部目标。
- 第二级（每目标）：贡献表 ``contrib``（player -> 累计贡献）与 ``total``
  （贡献总量，O(1) 进度）。
- 第三级（每目标）：结算历史 ``history``，按轮次顺序保存每轮份额字典。
- 第四级：贡献表 / 历史快照内部的 player 条目。

因此 ``credit`` / ``progress`` 只触碰目标对应的那一份状态；``settle`` 只
遍历该目标的贡献表；二十万次分散在两百个目标上的 credit 仍是常数级操作。
"""

from collections.abc import Mapping

_INF = float("inf")


class _TargetState:
    """单个目标的四级状态容器（slots 保持常数级访问开销）。"""

    __slots__ = ("demand", "contrib", "total", "history")

    def __init__(self, demand):
        # 需求数（已校验为正的有限数值）。
        self.demand = demand
        # 贡献表：player -> 累计贡献（仅存活 player，结算后清空）。
        self.contrib = {}
        # 贡献总量：progress 直接读取，无需遍历贡献表。
        self.total = 0
        # 结算历史：每轮一份份额字典，按 0..rounds-1 的顺序存放。
        self.history = []


def _is_positive(value):
    """合法的正数量：int/float（排除 bool）、有限且 > 0（NaN / ±inf 均拒绝）。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return 0 < value < _INF


class BountyAudit:
    """悬赏贡献记账器。

    参数
    ----
    targets:
        ``目标 -> 需求数`` 的映射（dict 或标准库 Mapping）。不能为空，
        每个需求数必须为正的有限数值；否则抛 ``ValueError``。

    方法
    ----
    credit(target, player, n) -> bool
        向目标累加 player 的贡献 n；成功恒返回 ``True``。
        未登记目标抛 ``KeyError``；空 player 名或非正 n 抛 ``ValueError``。
    progress(target) -> number
        返回该目标尚未结算的累计贡献（结算后归零）。
    settle(target) -> dict | None
        贡献达到需求时结算，返回 ``player -> 份额`` 字典（份额之和为 1），
        并把该轮快照写入历史、清空当前贡献；未达标返回 ``None`` 且保留贡献。
    history(target, k) -> dict
        返回第 k 次（0 起）结算的份额快照；k 越界抛 ``IndexError``。
    rounds(target) -> int
        返回已结算轮次。
    """

    def __init__(self, targets):
        # 构造参数必须是「目标 -> 需求数」的映射，空映射同样不合法。
        if not isinstance(targets, Mapping):
            raise ValueError("targets 必须是 目标 -> 需求数 的映射，收到: %r" % (targets,))
        if not targets:
            raise ValueError("targets 不能为空")

        states = {}
        for target, demand in targets.items():
            # 需求为 0 / 负数 / 非有限数值一律拒绝（题面第四类边界）。
            if not _is_positive(demand):
                raise ValueError("需求数必须为正数，目标 %r 收到: %r" % (target, demand))
            states[target] = _TargetState(demand)
        self._states = states

    # ------------------------------------------------------------------ 记账
    def credit(self, target, player, n):
        """向目标累加贡献，成功返回 True。

        未登记目标抛 ``KeyError``；player 必须是非空字符串、n 必须是正数，
        否则抛 ``ValueError``。只定位并修改该目标自己的贡献表。
        """
        # 目标定位：一次字典查找，绝不遍历全部目标。
        state = self._states[target]
        # player：非空字符串（空串拒绝）。
        if not isinstance(player, str) or player == "":
            raise ValueError("player 必须为非空字符串，收到: %r" % (player,))
        # n：正的有限数值（0 / 负数 / bool / NaN / ±inf 拒绝）。
        if isinstance(n, bool) or not isinstance(n, (int, float)) or not (0 < n < _INF):
            raise ValueError("n 必须为正数，收到: %r" % (n,))
        contrib = state.contrib
        contrib[player] = contrib.get(player, 0) + n
        state.total += n
        return True

    # ------------------------------------------------------------------ 查询
    def progress(self, target):
        """返回该目标尚未结算的累计贡献。"""
        return self._states[target].total

    def settle(self, target):
        """结算目标：达标则折算份额、留档、清空当前贡献。

        份额 = 该 player 贡献 / 本轮贡献总量；为保证守恒，最后一个条目的
        份额取 ``1 - 前面的份额之和``，于是每轮份额精确（浮点舍入意义上）
        求和为 1。未达标（进度 < 需求）时返回 ``None``，不改动任何状态。
        """
        state = self._states[target]
        total = state.total
        if total < state.demand:
            return None

        items = list(state.contrib.items())
        shares = {}
        acc = 0.0
        for player, amount in items[:-1]:
            share = amount / total
            shares[player] = share
            acc += share
        if items:
            # 最后一份补足余量，杜绝浮点求和漂移。
            shares[items[-1][0]] = 1.0 - acc

        # 留档：保存一份与本次返回值一致的快照，按轮次追加。
        state.history.append(dict(shares))
        # 清空当前贡献（进度归零）。
        state.contrib = {}
        state.total = 0
        return shares

    def history(self, target, k):
        """返回第 k 次（0 起）结算的份额快照（副本，防止外部篡改留档）。"""
        state = self._states[target]
        rounds = len(state.history)
        if not isinstance(k, int) or isinstance(k, bool) or k < 0 or k >= rounds:
            raise IndexError("第 k 次结算不存在: k=%r, 已有轮次=%d" % (k, rounds))
        return dict(state.history[k])

    def rounds(self, target):
        """返回已结算轮次。"""
        return len(self._states[target].history)
