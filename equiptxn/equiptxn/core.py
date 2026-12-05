"""原子换装事务（equiptxn）。

设计要点
--------
* 原子性：``batch`` 先对整单做完整校验（槽位合法、piece 非空串、stats 合法），
  全部通过后才落账；任何一条非法都整单不生效，状态与账本都不变。
* 属性差量账本：``_totals`` 是差量账本的当前余额，唯一的结算方式是把
  「本次换装相对该槽位原装备的属性差量」累加进去，任何时候都不重扫全部
  槽位做全量求和。``_last_record`` 保存最近一次成功 batch 的差量分录
  （entry 列表，每个 entry 记录旧 piece、旧 stats 与扁平差量
  ``(attr, delta, ...)``），供 rollback 冲销。
* 回滚：``rollback`` 撤销最近一次成功 batch 的分录，按反向差量冲销账本余额
  并按逆序还原各槽位的旧装备；没有可撤销的 batch 历史时返回 ``False``。
  每次成功 batch 都会替换上一条分录，因此回滚作用域严格限定在「最近一次
  成功 batch」，与题面一致。
"""

import math

_isfinite = math.isfinite


class EquipTxn:
    """换装事务：原子批量装扮 + 差量属性结算 + 最近 batch 回滚。"""

    def __init__(self, slots):
        # slots 必须是「非空槽位名序列」：可物化的序列、至少一个、每个元素
        # 都是非空字符串；否则按题面要求抛 ValueError。
        try:
            names = tuple(slots)
        except TypeError as exc:
            raise ValueError("slots 必须是非空槽位名序列") from exc

        if len(names) == 0:
            raise ValueError("slots 至少需要一个槽位")
        for name in names:
            if not isinstance(name, str) or len(name) == 0:
                raise ValueError("每个槽位名都必须是非空字符串")

        self._slot_names = names
        self._slot_set = frozenset(names)

        # 各槽位当前装备：slot -> piece 名 / 该 piece 的属性字典（私有副本，
        # 替换时整体换挂新副本，绝不原地修改旧字典）。
        self._pieces = {}
        self._slot_stats = {}

        # 属性差量账本余额：attr -> 当前合并值。只由差量结算更新。
        self._totals = {}

        # 最近一次成功 batch 的差量分录 / 回滚凭证：
        # entry = (slot, old_piece, old_stats, flat_deltas)
        # flat_deltas = (attr1, delta1, attr2, delta2, ...)，即本次落账差量。
        # 新的成功 batch 整体替换它；rollback 后清空。
        self._last_record = None

    # ------------------------------------------------------------------ #
    # 校验（equip 的边界要求抛 ValueError；batch 的预检只回 False）
    # ------------------------------------------------------------------ #
    @staticmethod
    def _validate_piece(piece):
        if not isinstance(piece, str) or piece == "":
            raise ValueError("piece 必须是非空字符串")

    @staticmethod
    def _validate_stats(stats):
        if not isinstance(stats, dict):
            raise ValueError("stats 必须是属性名 -> 数值的字典")
        for value in stats.values():
            if isinstance(value, float):
                # NaN 与 ±Inf 都不是确定的结算值，一律拒绝。
                if not _isfinite(value):
                    raise ValueError("stats 不得包含 NaN 或无穷值")
            elif not isinstance(value, int):
                raise ValueError("stats 的属性值必须是数值")

    @staticmethod
    def _stats_ok(stats):
        """batch 预检用的快速合法性判断（不抛异常）。"""
        if type(stats) is not dict:
            return False
        for value in stats.values():
            if type(value) is float:
                if not _isfinite(value):
                    return False
            elif type(value) is not int:
                return False
        return True

    # ------------------------------------------------------------------ #
    # 差量结算核心：只按差量更新账本，返回回滚所需 entry
    # ------------------------------------------------------------------ #
    def _post_change(self, slot, piece, stats):
        """把一条已校验的换装按差量记入账本，返回回滚 entry。"""
        old_piece = self._pieces.get(slot)
        old_stats = self._slot_stats.get(slot)
        totals = self._totals
        flat = []  # 扁平 (attr, delta, ...)，避免每个属性再分配一个二元组

        if old_stats is None:
            # 槽位原本空置：新属性的差量就是其自身值。
            for attr, new_value in stats.items():
                if new_value == 0:
                    continue
                flat.append(attr)
                flat.append(new_value)
                balance = totals.get(attr, 0) + new_value
                if balance == 0:
                    totals.pop(attr, None)
                else:
                    totals[attr] = balance
        else:
            # 替换已有装备：逐属性计算 新值 - 旧值。
            for attr, new_value in stats.items():
                delta = new_value - old_stats.get(attr, 0)
                if delta == 0:
                    continue
                flat.append(attr)
                flat.append(delta)
                balance = totals.get(attr, 0) + delta
                if balance == 0:
                    totals.pop(attr, None)
                else:
                    totals[attr] = balance

            # 旧装备有而新装备没有的属性，按 -旧值 冲销。
            for attr, old_value in old_stats.items():
                if attr not in stats and old_value != 0:
                    delta = -old_value
                    flat.append(attr)
                    flat.append(delta)
                    balance = totals.get(attr, 0) + delta
                    if balance == 0:
                        totals.pop(attr, None)
                    else:
                        totals[attr] = balance

        # 换挂新装备（存私有副本，调用方之后修改原 dict 不影响事务）。
        self._pieces[slot] = piece
        self._slot_stats[slot] = dict(stats)

        return (slot, old_piece, old_stats, tuple(flat))

    # ------------------------------------------------------------------ #
    # 公共 API
    # ------------------------------------------------------------------ #
    def equip(self, slot, piece, stats):
        """单个槽位装扮；成功返回 True，非法槽位返回 False。

        piece 为空串/非字符串、stats 含 NaN（或非合法属性表）时抛 ValueError。
        """
        if slot not in self._slot_set:
            return False
        self._validate_piece(piece)
        self._validate_stats(stats)
        # 单装与 batch 走同一条差量结算路径；按题面 rollback 的作用域是
        # 「最近一次成功 batch」，因此 equip 不进入 batch 回滚栈。
        self._post_change(slot, piece, stats)
        return True

    def batch(self, changes):
        """原子应用一组 (slot, piece, stats) 改动。

        任一改动非法（非法槽位、空 piece、NaN/Inf stats、结构不符）则整单
        不生效并返回 False；全部通过后一次性提交为一条账本分录并返回 True。
        """
        slot_set = self._slot_set
        prepared = []

        # 阶段一：整单预检。此阶段只读不写，任何一条不合格都直接拒绝。
        try:
            for change in changes:
                slot, piece, stats = change
                if slot not in slot_set:
                    return False
                if not isinstance(piece, str) or piece == "":
                    return False
                if not self._stats_ok(stats):
                    return False
                prepared.append((slot, piece, stats))
        except (TypeError, ValueError):
            # 三元组结构不符或槽位不可哈希等：整单拒绝，尚未触碰状态。
            return False

        # 阶段二：预检全部通过，逐条按差量结算；整单只产生一条分录。
        record = [self._post_change(slot, piece, stats)
                  for slot, piece, stats in prepared]
        self._last_record = record
        return True

    def stats(self):
        """返回当前合并属性的副本（来自差量账本余额，不重扫槽位）。"""
        return dict(self._totals)

    def rollback(self):
        """撤销最近一次成功 batch 的差量分录；无历史返回 False。"""
        record = self._last_record
        if record is None:
            return False
        # 先清空凭证：无论冲销过程如何，这条「最近 batch」只撤销一次。
        self._last_record = None

        # 同单内若有重复槽位，entry 按提交顺序记录了各自的旧状态，
        # 故按逆序逐条冲销并还原，得到整单提交前的状态。
        for slot, old_piece, old_stats, flat in reversed(record):
            totals = self._totals
            for i in range(0, len(flat), 2):
                attr = flat[i]
                delta = flat[i + 1]
                balance = totals.get(attr, 0) - delta
                if balance == 0:
                    totals.pop(attr, None)
                else:
                    totals[attr] = balance

            if old_piece is None:
                self._pieces.pop(slot, None)
                self._slot_stats.pop(slot, None)
            else:
                self._pieces[slot] = old_piece
                self._slot_stats[slot] = old_stats

        return True
