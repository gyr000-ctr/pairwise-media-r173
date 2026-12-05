"""换装要原子：中途有非法槽位就整单不生效，成功后属性只结算一次。构造参数 slots 是非空槽位名序列，否则抛 ValueError。equip(slot, piece, stats) 装扮并返回是否成功；batch(changes) 原子应用返回是否成功；stats() 返回合并属性；rollback() 撤销最近一次成功 batch 返回是否成功。边界：piece 空串、stats 含 NaN、槽位非法、rollback 无历史，都要给出确定行为；其中前三者视为失败或抛 ValueError，无历史返回 False。硬性能：十万次 batch"""


class EquipTxn:
    """换装要原子：中途有非法槽位就整单不生效，成功后属性只结算一次。构造参数 slots 是非空槽位名序列，否则抛 ValueError。equip(slot, piece, stats) 装扮并返回是否成功；batch(changes) 原子应用返回是否成功；stats() 返回合并属性；rollback() 撤销最近一次成功 batch 返回是否成功。边界：piece 空串、stats 含 NaN、槽位非法、rollback 无历史，都要给出确定行为；其中前三者视为失败或抛 ValueError，无历史返回 False。硬性能：十万次 batch"""

    def __init__(self, slots):
        """构造"""
        raise NotImplementedError

    def equip(self, slot, piece, stats):
        """装扮"""
        raise NotImplementedError

    def batch(self, changes):
        """原子批量"""
        raise NotImplementedError

    def stats(self):
        """合并属性"""
        raise NotImplementedError

    def rollback(self):
        """回滚"""
        raise NotImplementedError

