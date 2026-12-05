"""制作台工位有限，任务不能拆，取消还要精确退料，账必须平。

结构（两张结构：每工位游标 + 材料账本）
------------------------------------
* **每工位游标** ``_cursors``：长度为 ``stations`` 的槽位表。每个槽要么
  空闲（``None``），要么挂着正在该工位上制作的 ``_Task``。任务的
  ``finish``（绝对完成时刻）就是该工位游标的当前位置；推进时只弹出
  到点的游标、把等待队列队首顶上，绝不重扫全部历史作业。
* **完成时刻小顶堆** ``_pending``：按 ``(finish, seq, slot)`` 排序，用于
  在一次 ``tick(n)`` 中按完成先后取出到点的游标。被取消的任务在堆里
  只留一条陈旧记录，弹出时按标记惰性跳过，取消因此是 O(1)。
* **材料账本**：``_spent`` 记录累计排入的消耗（``spent()`` 直接返回它，
  不重算）；``_refunded`` 记录取消时原额退还的贷方。两者恒满足
  ``已排入 == 在制/在队成本 + 已退还``，即账始终平。

复杂度
------
* ``enqueue``：O(log stations)（堆插入）。
* ``tick``：O((本批完成数 + 1) * log stations)，与历史作业总量无关。
* ``cancel``：O(1)（等待表的按键删除 + 堆中陈旧记录惰性跳过）。
* ``spent``：O(1)。

边界（全部给定确定行为，非法一律 ValueError）
----------------------------------------
* ``stations`` 非正整数；
* ``job`` 为空串、非字符串，或与历史作业（含已完成 / 已取消）重名；
* ``ticks`` 非正或非有限数值；
* ``cost`` 为负或非有限数值；
* ``n`` 为负或非有限数值；``n == 0`` 合法，返回空列表。
"""

import heapq
import math
from collections import OrderedDict


class _Task(object):
    """一个不可拆分、不可抢占的制作任务。"""

    __slots__ = ("job", "ticks", "cost", "slot", "start", "finish",
                 "done", "canceled")

    def __init__(self, job, ticks, cost):
        self.job = job
        self.ticks = ticks
        self.cost = cost
        self.slot = -1        # 所在工位；等待中为 -1
        self.start = None     # 开始时刻；等待中为 None
        self.finish = None    # 完成时刻 = start + ticks
        self.done = False
        self.canceled = False


def _finite_number(value):
    """真数值且有限（拒绝 bool、NaN、±Inf、字符串等）。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    if isinstance(value, float) and not math.isfinite(value):
        return False
    return True


class CraftQueue:
    """有限工位的制作队列：排队、推进、取消退料、材料对账。"""

    def __init__(self, stations):
        if isinstance(stations, bool) or not isinstance(stations, int):
            raise ValueError("stations must be a positive integer")
        if stations <= 0:
            raise ValueError("stations must be a positive integer")

        self._stations = stations
        # 每工位游标：None（空闲）或正在该工位制作的 _Task
        self._cursors = [None] * stations
        # 空闲工位下标栈：enqueue 时 O(1) 取位，腾出时 O(1) 归还
        self._free = list(range(stations - 1, -1, -1))
        # 完成时刻小顶堆：(finish, seq, slot, task)
        self._pending = []
        self._seq = 0
        # 等待队列：先进先出，OrderedDict 支持按 job 名 O(1) 删除
        self._waiting = OrderedDict()
        # 尚未完成（在跑或等待）的作业索引：job -> task
        self._live = {}
        # 历史作业名：名字在整个生命周期内唯一（含已完成 / 已取消）
        self._known = set()

        # 材料账本
        self._spent = 0        # 累计排入消耗（spent() 的返回值）
        self._refunded = 0     # 累计退还（贷方）

        # 已推进的时钟
        self._now = 0

    # ------------------------------------------------------------------
    # 公开 API
    # ------------------------------------------------------------------
    def enqueue(self, job, ticks, cost):
        """排入一个任务；成功返回 True，非法输入抛 ValueError。"""
        if not isinstance(job, str) or not job:
            raise ValueError("job must be a non-empty string")
        if job in self._known:
            raise ValueError("duplicate job: %r" % (job,))
        if not _finite_number(ticks) or ticks <= 0:
            raise ValueError("ticks must be a positive number")
        if not _finite_number(cost) or cost < 0:
            raise ValueError("cost must be a non-negative number")

        self._known.add(job)
        self._spent += cost            # 账本借方：排入即计入累计消耗

        task = _Task(job, ticks, cost)
        self._live[job] = task

        slot = self._free_slot()
        if slot < 0:
            # 工位全忙：进入等待队列（先进先出）
            self._waiting[job] = task
        else:
            self._start(slot, task, self._now)
        return True

    def tick(self, n):
        """推进 n 个工时，返回本批完成的作业名（按完成先后）。"""
        if not _finite_number(n) or n < 0:
            raise ValueError("n must be a non-negative number")
        if n == 0:
            return []

        deadline = self._now + n
        pending = self._pending
        done = []

        # 只推进游标：弹出所有在 deadline 前到点的完成记录。
        while pending and pending[0][0] <= deadline:
            finish, _seq, slot, task = heapq.heappop(pending)
            if task.canceled or task.done:
                continue                     # 惰性删除的陈旧记录
            if task.start is None or task.finish != finish:
                continue                     # 被替换的陈旧记录
            task.done = True
            done.append(task.job)
            self._live.pop(task.job, None)
            self._now = finish
            self._cursors[slot] = None
            # 该工位腾出：等待队首立即顶上，从 finish 时刻起跑；否则归还空位
            nxt = self._next_waiting()
            if nxt is not None:
                self._start(slot, nxt, finish)
            else:
                self._free.append(slot)

        self._now = deadline
        return done

    def cancel(self, job):
        """取消未开始的作业，返回退还量；未知 / 已完成 / 已开工的退 0。"""
        if not isinstance(job, str):
            return 0
        task = self._live.get(job)
        if task is None or task.done:
            return 0

        if task.start is not None and self._now > task.start:
            # 已经消耗过工时：任务不可拆，取消无效
            return 0

        # 等待中，或已占位但尚未推进任何工时：视作未开始，全额退料
        task.canceled = True
        self._live.pop(job, None)
        if self._waiting.get(job) is task:
            del self._waiting[job]

        if task.slot >= 0 and self._cursors[task.slot] is task:
            self._cursors[task.slot] = None
            nxt = self._next_waiting()
            if nxt is not None:
                self._start(task.slot, nxt, self._now)
            else:
                self._free.append(task.slot)

        refund = task.cost
        self._refunded += refund             # 账本贷方：精确退料
        return refund

    def spent(self):
        """累计消耗：已排入任务的 cost 总额；退还是账本中独立的贷方。"""
        return self._spent

    # ------------------------------------------------------------------
    # 内部辅助
    # ------------------------------------------------------------------
    def _free_slot(self):
        """返回一个空闲工位下标；无空闲返回 -1。"""
        return self._free.pop() if self._free else -1

    def _start(self, slot, task, start):
        """在已取得空闲的 slot 工位上从 start 时刻开始制作 task。"""
        self._cursors[slot] = task
        self._begin(task, slot, start)

    def _begin(self, task, slot, start):
        """登记任务在 slot 工位上的开始/完成游标。"""
        task.slot = slot
        task.start = start
        task.finish = start + task.ticks
        self._seq += 1
        heapq.heappush(self._pending, (task.finish, self._seq, slot, task))

    def _next_waiting(self):
        """弹出并返回等待队列队首；为空返回 None。"""
        if not self._waiting:
            return None
        return self._waiting.popitem(last=False)[1]
