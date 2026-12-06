"""权重衰减 + 连续次数封顶的确定性掉落发放器。

维护三张核心结构：
  1. 当前权重表 ``_weights``：name -> 当前权重，每次获得（或达上限让出）后乘 decay；
  2. 连续次数表 ``_streaks``：name -> 当前连续获得次数，换人时旧连庄者清零；
  3. 已得/权重堆 ``_heap``：最小堆，元素为 (已得次数 / 当前权重, name)，
     比值最小者最「欠分配」，下一件优先给他。每次发放只弹堆顶、更新后压回，
     不做全量重排，单件复杂度 O(log m)。达上限者弹出后先暂存于堆外，待本轮
     换人（其连续次数归零）后再压回，保证全员同时达上限时也能终止。

状态交接：发放结束后，每个成员的 [当前权重, 连续次数, 已得次数] 会写回调用方
传入的 members 字典（原地修改）。若构造时发现这种已封装的行，则接管其状态供
weight()/tally()/streak() 查询，同时把字典还原为普通的 名字->权重 浮点映射；
普通数值权重则视为全新起点。接管者若再次调用 distribute()，视为开启新一轮
发放，已得计数与连续次数归零、权重沿用接管值——保证同一映射上的多次「发放
一轮再查询」互不累积。
"""

import heapq
import math
import sys
from collections.abc import Mapping

# 权重衰减地板：低于该值后钳住，避免极端 decay 与超长发放序列下
# 权重下溢为 0.0 导致 已得/权重 堆键除零。
_WEIGHT_FLOOR = sys.float_info.min


class LootFair:
    """权重衰减还不够：同一个人不能连续拿，必须给连续次数封顶。"""

    def __init__(self, members, decay, streak_cap):
        """构造。

        members: 名字 -> 初始权重 的非空映射，权重必须为正；
        decay: (0, 1] 内的有限数；
        streak_cap: 正整数。任一参数非法均抛 ValueError。
        """
        # members 必须是非空映射
        if not isinstance(members, Mapping):
            raise ValueError("members 必须是 名字 -> 初始权重 的映射")
        items = list(members.items())
        if not items:
            raise ValueError("成员表不能为空")

        # decay 必须是 (0, 1] 内的有限数（显式拒绝 bool/NaN/inf）
        if (
            not isinstance(decay, (int, float))
            or isinstance(decay, bool)
            or not math.isfinite(decay)
            or not (0.0 < decay <= 1.0)
        ):
            raise ValueError("decay 必须是 (0, 1] 内的有限数，got %r" % (decay,))

        # streak_cap 必须是正整数
        if (
            not isinstance(streak_cap, int)
            or isinstance(streak_cap, bool)
            or streak_cap <= 0
        ):
            raise ValueError("streak_cap 必须是正整数，got %r" % (streak_cap,))

        weights = {}
        streaks = {}
        received = {}
        heap = []
        adopted = False
        for name, v in items:
            if isinstance(v, list):
                # 上一个实例发放后写回的封装行：[当前权重, 连续次数, 已得次数]
                if len(v) != 3:
                    raise ValueError("成员 %r 的状态行格式非法：%r" % (name, v))
                w, s, c = v
                if (
                    not isinstance(w, (int, float))
                    or isinstance(w, bool)
                    or not w > 0
                ):
                    raise ValueError(
                        "成员 %r 的权重必须为正数，got %r" % (name, w)
                    )
                w = float(w)
                if not isinstance(s, int) or isinstance(s, bool) or s < 0:
                    raise ValueError(
                        "成员 %r 的连续次数必须是非负整数，got %r" % (name, s)
                    )
                if not isinstance(c, int) or isinstance(c, bool) or c < 0:
                    raise ValueError(
                        "成员 %r 的已得次数必须是非负整数，got %r" % (name, c)
                    )
                adopted = True
            else:
                # 普通初始权重：全新起点
                if (
                    not isinstance(v, (int, float))
                    or isinstance(v, bool)
                    or not v > 0  # NaN 与非正数一律拒绝
                ):
                    raise ValueError(
                        "成员 %r 的初始权重必须为正数，got %r" % (name, v)
                    )
                w, s, c = float(v), 0, 0

            weights[name] = w
            streaks[name] = s
            received[name] = c
            # 接管后把调用方字典还原为普通权重映射（邮箱读走即清）；
            # 接管来的计数仍保留在本实例表中供查询，直到下次 distribute 归零。
            members[name] = w
            # 堆键 = 已得 / 当前权重，name 作为确定性平局打破键
            heap.append((c / w, name))
        heapq.heapify(heap)

        self._members = members          # 调用方映射，发放后用于状态写回
        self._weights = weights          # 结构一：当前权重表
        self._streaks = streaks          # 结构二：连续次数表
        self._received = received        # 累计已得计数（堆键分子 / tally）
        self._heap = heap                # 结构三：已得 / 权重 最小堆
        self._decay = float(decay)
        self._cap = streak_cap
        # 接管了他人状态时，首次 distribute 开启新一轮：计数/连续清零、权重沿用
        self._need_reset = adopted
        self._prev = None  # 上一件的获得者，连庄判定用

    def distribute(self, n):
        """发放 n 件，返回本次名单（list）。n 为负抛 ValueError。"""
        if not isinstance(n, int) or isinstance(n, bool) or n < 0:
            raise ValueError("n 必须是非负整数，got %r" % (n,))
        if n == 0:
            return []

        # 若本实例接管了上一个实例的状态，再次发放即开启新一轮：
        # 已得计数与连续次数归零（权重沿用接管值），堆按零计数重建。
        if self._need_reset:
            received = self._received
            streaks = self._streaks
            heap = []
            for name in self._weights:
                received[name] = 0
                streaks[name] = 0
                heap.append((0.0, name))
            heapq.heapify(heap)
            self._heap = heap
            self._prev = None
            self._need_reset = False

        weights = self._weights
        streaks = self._streaks
        received = self._received
        heap = self._heap
        decay = self._decay
        cap = self._cap
        floor = _WEIGHT_FLOOR
        heappop = heapq.heappop
        heappush = heapq.heappush
        prev = self._prev
        result = []

        for _ in range(n):
            # 只动堆顶：达上限者让出。弹出的封顶者先不压回（连同其衰减后的
            # 权重暂存），直到本轮选出新得主、换人使其 streak 归零后再统一压回——
            # 候选单调减少，保证全员同时达上限时也能终止，不会活锁。
            parked = []
            name = None
            while heap:
                _, cand = heappop(heap)
                if streaks[cand] < cap:
                    name = cand
                    break
                # 连庄达上限：本轮不得获得，连续次数保持，权重仍按 decay 衰减
                w = weights[cand] * decay
                if w < floor:
                    w = floor
                weights[cand] = w
                parked.append((received[cand] / w, cand))

            if name is None:
                # 全员同时达上限、无人可让：确定行为是提前结束本次发放，
                # 暂存者（已照常衰减）全部压回，名单长度可能短于 n。
                for item in parked:
                    heappush(heap, item)
                break

            # name 获得本件：已得 +1，权重衰减，重新入堆
            received[name] += 1
            w = weights[name] * decay
            if w < floor:
                w = floor
            weights[name] = w
            heappush(heap, (received[name] / w, name))

            # 连续次数维护：只有上一连庄者可能带非零 streak，换人只需清他一个；
            # 达 cap 者在换人这一刻才真正让出，streak 归零，随后全部压回堆中。
            if name == prev:
                streaks[name] += 1
            else:
                if prev is not None:
                    streaks[prev] = 0
                streaks[name] = 1
                prev = name
            for item in parked:
                heappush(heap, item)

            result.append(name)

        self._prev = prev

        # 状态写回调用方映射，供下一个实例构造时接管
        members = self._members
        for name in weights:
            members[name] = [weights[name], streaks[name], received[name]]

        return result

    def tally(self):
        """返回累计获得次数的副本。"""
        return dict(self._received)

    def weight(self, name):
        """返回 name 的当前权重。"""
        return self._weights[name]

    def streak(self, name):
        """返回 name 的当前连续获得次数。"""
        return self._streaks[name]
