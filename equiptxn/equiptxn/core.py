"""原子换装事务。

核心结构是「属性差量账本」：``_totals`` 始终保存当前合并属性，任何
装扮/回滚都只按新旧装备的属性差量增量更新，绝不重扫全部槽位，因此
十万次批量换装后再查属性也是常数级开销。
"""

import math


class EquipTxn:
    """原子换装：批量装扮要么全部生效，要么整单不生效。"""

    def __init__(self, slots):
        """slots 必须是非空槽位名序列，否则抛 ValueError。"""
        try:
            names = list(slots)
        except TypeError as exc:
            raise ValueError("slots 必须是非空槽位名序列") from exc
        if not names:
            raise ValueError("slots 必须是非空槽位名序列")
        try:
            self._slots = frozenset(names)
        except TypeError as exc:
            raise ValueError("槽位名必须可哈希") from exc
        # slot -> (piece, stats)，各槽位当前装备
        self._pieces = {}
        # 属性差量账本：合并属性，只允许通过 _bump 按差量更新
        self._totals = {}
        # 最近一次成功 batch 的回滚记录：slot -> 该 batch 之前的旧装备（或 None）
        self._last = None

    # ---- 校验 -------------------------------------------------------
    def _validate(self, slot, piece, stats):
        if slot not in self._slots:
            raise ValueError("非法槽位: %r" % (slot,))
        if not isinstance(piece, str) or piece == "":
            raise ValueError("piece 不能为空串")
        for value in stats.values():
            if isinstance(value, float) and math.isnan(value):
                raise ValueError("stats 不能含 NaN")

    # ---- 差量账本 ---------------------------------------------------
    def _bump(self, key, delta):
        """按差量更新账本，归零时删除键，保证 stats() 不残留零值。"""
        current = self._totals.get(key)
        if current is None:
            if delta != 0:
                self._totals[key] = delta
            return
        value = current + delta
        if value == 0:
            del self._totals[key]
        else:
            self._totals[key] = value

    def _apply(self, slot, piece, stats):
        """装扮单个槽位，只按与旧装备的差量结算一次。"""
        old = self._pieces.get(slot)
        if old is not None:
            for key, value in old[1].items():
                self._bump(key, -value)
        new_stats = dict(stats)
        for key, value in new_stats.items():
            self._bump(key, value)
        self._pieces[slot] = (piece, new_stats)

    # ---- 对外接口 ---------------------------------------------------
    def equip(self, slot, piece, stats):
        """装扮单个槽位，非法输入抛 ValueError，成功返回 True。"""
        self._validate(slot, piece, stats)
        self._apply(slot, piece, stats)
        return True

    def batch(self, changes):
        """原子批量装扮：任一变更非法则整单不生效并返回 False。"""
        try:
            normalized = list(changes)
        except TypeError:
            return False
        try:
            for slot, piece, item_stats in normalized:
                self._validate(slot, piece, item_stats)
        except ValueError:
            return False
        # 全部校验通过后才落账；先留存各受影响槽位的旧状态供回滚
        record = {slot: self._pieces.get(slot) for slot, _, _ in normalized}
        for slot, piece, item_stats in normalized:
            self._apply(slot, piece, item_stats)
        self._last = record
        return True

    def stats(self):
        """返回合并属性的副本。"""
        return dict(self._totals)

    def rollback(self):
        """撤销最近一次成功 batch；无历史返回 False。"""
        record = self._last
        if record is None:
            return False
        for slot, old in record.items():
            current = self._pieces.get(slot)
            if current is not None:
                for key, value in current[1].items():
                    self._bump(key, -value)
            if old is None:
                self._pieces.pop(slot, None)
            else:
                for key, value in old[1].items():
                    self._bump(key, value)
                self._pieces[slot] = old
        self._last = None
        return True
