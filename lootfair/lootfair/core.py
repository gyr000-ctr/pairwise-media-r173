"""权重衰减还不够：同一个人不能连续拿，必须给连续次数封顶。

构造参数：
    members      名字 -> 初始权重 的映射；权重必须是正的有限数
    decay        (0, 1] 内的有限数；成员每获得一次，权重乘以 decay
    streak_cap   正整数；同一成员连续获得的次数上限

维护三张结构：
    1. 当前权重表      name -> weight
    2. 连续获得次数表  name -> streak
    3. "已得 / 权重" 堆  以 count / weight 为优先级的小顶堆（同分按插入顺序）

每次发放只弹出堆顶（必要时暂存达到连续上限的堆顶成员、让给下一位），
不重排全部成员；2000 名成员发放 100000 件仍保持在毫秒级。
"""

import heapq
import math
from collections.abc import Mapping

# 权重可无限衰减；用最小正次正规数兜底，避免下溢成 0 后出现除零。
_MIN_WEIGHT = 5e-324


def _as_positive_float(value):
    """把权重规范成正的有限 float，非法一律 ValueError。"""
    if isinstance(value, bool) or isinstance(value, (str, bytes)):
        raise ValueError("权重必须为正的有限数")
    try:
        weight = float(value)
    except (TypeError, ValueError):
        raise ValueError("权重必须为正的有限数") from None
    if not math.isfinite(weight) or weight <= 0.0:
        raise ValueError("权重必须为正的有限数")
    return weight


class LootFair:
    """带连续次数封顶的权重衰减公平发放器。"""

    def __init__(self, members, decay, streak_cap):
        """校验构造参数并初始化三张结构；任何非法输入抛 ValueError。"""
        if not isinstance(members, Mapping):
            raise ValueError("members 必须是 名字 -> 初始权重 的映射")
        if len(members) == 0:
            raise ValueError("members 不能为空")

        if isinstance(decay, bool) or isinstance(decay, (str, bytes)):
            raise ValueError("decay 必须是 (0, 1] 内的有限数")
        try:
            decay = float(decay)
        except (TypeError, ValueError):
            raise ValueError("decay 必须是 (0, 1] 内的有限数") from None
        if not math.isfinite(decay) or not (0.0 < decay <= 1.0):
            raise ValueError("decay 必须是 (0, 1] 内的有限数")

        if isinstance(streak_cap, bool) or not isinstance(streak_cap, int):
            raise ValueError("streak_cap 必须是正整数")
        if streak_cap <= 0:
            raise ValueError("streak_cap 必须是正整数")

        weights = {}
        for name, value in members.items():
            weights[name] = _as_positive_float(value)

        self._decay = decay
        self._streak_cap = streak_cap

        # 结构一：当前权重表
        self._weights = weights
        # 结构二：连续获得次数表（不变量：只有最近一位获得者可能为正）
        self._streaks = {name: 0 for name in weights}
        # 累计获得次数，tally 的数据来源
        self._counts = {name: 0 for name in weights}
        # 插入顺序，用于同分时给出确定的先后次序
        self._order = {name: index for index, name in enumerate(weights)}
        # 结构三：已得 / 权重堆。初始键全为 0.0（已得为 0）。
        # 采用惰性失效：权重一变就推新键，弹出时用键与当前 count/weight
        # 比对，过期条目直接丢弃；因此不变量始终是「堆里每个名字都有一条
        # 与当前状态一致的键」，无需手动清理。
        self._heap = [(0.0, self._order[name], name) for name in weights]
        heapq.heapify(self._heap)
        # 最近一位获得者（也是唯一可能处于连续状态的人）
        self._last = None

        # 单人池无法在达到上限后「让给下一个人」，只能在构造时记录；
        # 发放时若请求会突破上限，提前抛 ValueError（不留半截状态）。
        self._single = next(iter(weights)) if len(weights) == 1 else None

    def distribute(self, n):
        """发放 n 件，返回本次名单（长度恰为 n 的列表）。"""
        if isinstance(n, bool) or not isinstance(n, int):
            raise ValueError("n 必须是非负整数")
        if n < 0:
            raise ValueError("n 必须是非负整数")

        # 单人池无法在达到上限后「让给下一个人」；若本次发放会突破上限
        # 则提前报错，避免留下半截状态（连续上限不允许被悄悄突破）。
        single = self._single
        if single is not None and n > self._streak_cap - self._streaks[single]:
            raise ValueError("成员池只有一个人，无法在连续上限内完成本次发放")

        heap = self._heap
        weights = self._weights
        counts = self._counts
        streaks = self._streaks
        order = self._order
        decay = self._decay
        cap = self._streak_cap
        heappush = heapq.heappush
        heappop = heapq.heappop

        result = []
        append = result.append
        for _ in range(n):
            # 上一件发放后，若其连续次数已到上限，本次必须让位给下一个人。
            # 让位者虽未获得，权重仍按 decay 衰减（这是领域约束的一部分）；
            # 衰减后键变大，推入新键，旧键由弹出时的比对自然失效。
            last = self._last
            if last is not None and streaks[last] >= cap:
                weight = weights[last] * decay
                if weight <= 0.0:
                    weight = _MIN_WEIGHT
                weights[last] = weight
                heappush(heap, (counts[last] / weight, order[last], last))

            # 只动堆顶：弹出最小键并跳过已被更新的过期条目；
            # 若最小键的人已达到连续上限，暂存让位，继续找下一位。
            held = []
            while True:
                key, _, winner = heappop(heap)
                weight = weights[winner]
                if counts[winner] / weight != key:
                    continue  # 过期键
                if streaks[winner] < cap:
                    break
                held.append((key, order[winner], winner))
            if held:
                for entry in held:
                    heappush(heap, entry)
            # 维护连续次数：除新赢家外，上一位的连续计数归零。
            if last is not None and last != winner:
                streaks[last] = 0
            streaks[winner] += 1
            self._last = winner

            # 赢家：累计 +1，权重按 decay 衰减，重新入堆。
            counts[winner] += 1
            weight = weights[winner] * decay
            if weight <= 0.0:
                weight = _MIN_WEIGHT
            weights[winner] = weight
            heappush(heap, (counts[winner] / weight, order[winner], winner))
            append(winner)

        return result

    def tally(self):
        """返回累计获得次数（包含所有成员）。"""
        return dict(self._counts)

    def weight(self, name):
        """返回该成员的当前权重。"""
        return self._weights[name]

    def streak(self, name):
        """返回该成员当前的连续获得次数。"""
        return self._streaks[name]
