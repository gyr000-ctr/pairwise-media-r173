"""craftqueue —— 有限工位的不可拆任务制作队列（仅标准库）。

两张核心结构：

1. ``station_cursors``（每工位游标）：每个制作工位一个游标，记录该工位当前
   作业已推进的 tick 数；工位空闲时对应游标为 0、工位号位于空闲栈中。
   ``tick(n)`` 只沿游标推进并在越过作业时长边界时结算完成、从等待队列拉下一个
   作业，绝不重扫全部作业。
2. ``ledger``（材料账本）：逐笔登记 enqueue 入账成本（``spent`` 为单调累计
   消耗）与 cancel 精确退还量，保证 ``累计消耗 == 已退还 + 已沉淀消耗``。

调度模型：``stations`` 个工位并行；作业不可拆分、非抢占；有效入队作业先进
FIFO 等待队列，有空工位即开工，完成后该工位立即接队首作业（同一 tick 内的
剩余推进量可连续结算多个短作业）。
"""

from collections import deque

_EPS = 1e-9


def _is_positive_number(value):
    """合法的正数量：int/float（排除 bool），且为有限正数。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return value > 0 and value == value and value not in (float("inf"), float("-inf"))


def _is_nonneg_number(value):
    """合法的非负数量：int/float（排除 bool），有限且 >= 0。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return value >= 0 and value == value and value not in (float("inf"), float("-inf"))


class _MaterialLedger:
    """材料账本：所有金额均按入队时的原始数值类型累计（int 保持 int）。"""

    __slots__ = ("spent", "refunded", "_charges")

    def __init__(self):
        # 累计消耗：所有成功 enqueue 的 cost 之和，单调不减（题目 spent 语义）。
        self.spent = 0
        # 累计取消退还（精确退料的贷方记录）。
        self.refunded = 0
        # job -> 该作业尚未结算的材料成本（存活作业账）。
        self._charges = {}

    def charge(self, job, cost):
        self.spent += cost
        self._charges[job] = cost

    def refund(self, job, amount):
        self.refunded += amount
        self._charges.pop(job, None)

    def settle_completed(self, job):
        """作业完成：材料已沉淀为消耗，从待结算账中移除。"""
        self._charges.pop(job, None)


class CraftQueue:
    """有限工位制作队列。

    参数
    ----
    stations:
        正整数工位数；否则抛 ``ValueError``。

    方法
    ----
    enqueue(job, ticks, cost) -> bool
        校验并排入作业；合法输入恒成功返回 ``True``。非法边界一律 ``ValueError``。
    tick(n) -> list[str]
        推进 ``n`` 个 tick，返回本次推进内完成的作业名（按完成顺序）。
    cancel(job) -> number
        取消尚未开始的作业并精确退还其材料成本，返回退还量；未知作业返回 0。
    spent() -> number
        返回材料账本的累计消耗。
    """

    def __init__(self, stations):
        # 工位数必须是正整数（bool 是 int 的子类，但语义上不是工位数）。
        if isinstance(stations, bool) or not isinstance(stations, int) or stations <= 0:
            raise ValueError("stations 必须为正整数，收到: %r" % (stations,))

        self._stations = stations

        # —— 结构一：每工位游标 ——
        # _cursor[s]：工位 s 当前作业已推进的 tick 数（开工置 0，推进只动它）。
        self._cursor = [0] * stations
        # _on_station[s]：工位 s 上正在制作的作业记录；空闲为 None。
        self._on_station = [None] * stations
        # 空闲工位栈：弹出即分配，完成且无等待作业时归还。
        self._free_stations = deque(range(stations))

        # 等待开工的作业（FIFO）；取消的作业以 cancelled 墓碑留痕，拉取时跳过。
        self._waiting = deque()

        # 作业名 -> 存活作业记录（覆盖 waiting 与 active；完成/取消后从 _jobs 删除）。
        self._jobs = {}
        # 历史作业名全集：job 是作业的唯一标识，同一名字在整个队列生命周期内
        # （含已完成 / 已取消）都视为重复，重复 enqueue 一律 ValueError。
        self._known = set()
        self._seq = 0

        # —— 结构二：材料账本 ——
        self._ledger = _MaterialLedger()

    # ------------------------------------------------------------------ 入队
    def enqueue(self, job, ticks, cost):
        """排入一个制作作业，成功返回 True；非法参数/重名抛 ValueError。"""
        # job：必须是非空字符串。
        if not isinstance(job, str) or job == "":
            raise ValueError("job 必须为非空字符串，收到: %r" % (job,))
        # ticks：必须为正的有限数值（非正 / 非数 / NaN / inf 均拒绝）。
        if not _is_positive_number(ticks):
            raise ValueError("ticks 必须为正数，收到: %r" % (ticks,))
        # cost：必须为非负的有限数值（负数拒绝）。
        if not _is_nonneg_number(cost):
            raise ValueError("cost 必须为非负数，收到: %r" % (cost,))
        # 重复作业：同名作业（无论仍在队列/工位，还是已完成/已取消）均拒绝。
        if job in self._known:
            raise ValueError("重复的 job: %r" % (job,))
        self._known.add(job)

        record = {
            "name": job,
            "ticks": ticks,
            "cost": cost,
            "seq": self._seq,
            "active": False,
            "station": -1,
            "cancelled": False,
        }
        self._seq += 1
        self._jobs[job] = record
        # 材料在入队时即入账（spent 立即包含该 cost）。
        self._ledger.charge(job, cost)

        if self._free_stations:
            station = self._free_stations.popleft()
            self._start(record, station)
        else:
            self._waiting.append(record)
        return True

    def _start(self, record, station):
        """把作业放上指定工位：只初始化该工位游标。"""
        record["active"] = True
        record["station"] = station
        self._on_station[station] = record
        self._cursor[station] = 0

    def _pop_waiting(self):
        """取出下一个未取消的等待作业；跳过取消墓碑。无则返回 None。"""
        while self._waiting:
            record = self._waiting.popleft()
            if not record["cancelled"]:
                return record
        return None

    # ------------------------------------------------------------------ 推进
    def tick(self, n):
        """推进 n 个 tick，返回本次完成的作业名列表（按完成顺序）。"""
        if isinstance(n, bool) or not isinstance(n, (int, float)):
            raise ValueError("n 必须为非负数值，收到: %r" % (n,))
        if n < 0 or n != n or n in (float("inf"), float("-inf")):
            raise ValueError("n 不能为负且必须有限，收到: %r" % (n,))

        completed = []
        advance_total = n

        # 只遍历当前有作业的工位（数量 <= stations，与作业总数无关）。
        for station in range(self._stations):
            record = self._on_station[station]
            if record is None:
                continue

            budget = advance_total
            while record is not None and budget > 0:
                duration = record["ticks"]
                progressed = self._cursor[station]
                remaining = duration - progressed

                if budget + _EPS < remaining:
                    # 本 tick 不足以完成：只移动该工位游标。
                    self._cursor[station] = progressed + budget
                    budget = 0
                else:
                    # 越过/到达完成边界：作业结算。
                    if budget >= remaining:
                        budget -= remaining
                    else:
                        budget = 0.0
                    self._cursor[station] = duration
                    name = record["name"]
                    completed.append(name)
                    self._ledger.settle_completed(name)
                    del self._jobs[name]
                    self._on_station[station] = None

                    # 工位接队首作业；若等待队列为空则归还空闲工位栈。
                    nxt = self._pop_waiting()
                    if nxt is not None:
                        self._start(nxt, station)
                        record = nxt
                    else:
                        self._cursor[station] = 0
                        self._free_stations.append(station)
                        record = None

        return completed

    # ------------------------------------------------------------------ 取消
    def cancel(self, job):
        """取消未开始的作业并返回精确退还量。

        确定行为：

        - 未知作业（含从未排入或已完成的名字）：返回 ``0``，不抛异常。
        - 仍在等待队列、或已占工位但游标推进为 0（尚未消耗任何 tick）的作业：
          视为未开始，全额退还 ``cost``（int 成本保持 int），并释放其排队/工位。
        - 已经在工位上推进过的作业：任务不可拆、不可抢占，不属于「未开始」
          取消范围，返回 ``0`` 且队列状态不变。
        """
        record = self._jobs.get(job)
        if record is None:
            return 0

        # 已开工且游标有推进：取消无效（确定行为：返回 0，作业继续制作）。
        if record["active"] and self._cursor[record["station"]] > 0:
            return 0

        cost = record["cost"]
        station = record["station"]

        # 全额退料：账本记一笔贷方，spent（累计消耗）保持单调不回冲，
        # 于是 累计消耗 == 已退还 + 已沉淀消耗，账始终平。
        record["cancelled"] = True
        del self._jobs[job]
        self._ledger.refund(job, cost)

        if record["active"]:
            # 零进度占位的工位释放，并立即接等待队首作业。
            self._on_station[station] = None
            self._cursor[station] = 0
            nxt = self._pop_waiting()
            if nxt is not None:
                self._start(nxt, station)
            else:
                self._free_stations.append(station)
        # 等待中的作业保留在 deque 中作为取消墓碑，_pop_waiting 拉取时跳过。
        return cost

    # ------------------------------------------------------------------ 账本
    def spent(self):
        """返回材料账本的累计消耗（所有入队成本的单调累计）。"""
        return self._ledger.spent
