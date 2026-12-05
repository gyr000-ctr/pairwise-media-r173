"""结算不能只看当前：每次分赃都要留档，事后要能查第 k 次的份额并校验守恒。构造参数 targets 是 目标 -> 需求数 的映射，否则抛 ValueError。credit(target, player, n) 累加返回是否成功；progress(target) 返回进度；settle(target) 结算返回份额字典或 None；history(target, k) 返回第 k 次结算份额；rounds(target) 返回结算次数。边界：目标未登记、n 非正、player 空串、需求为 0、k 越界，都要给出确定行为；其中前四类抛 ValueError 或 KeyError，k 越界抛 IndexError。硬性能：二十万次 credit 分散在两百个目标上总耗时不超过 250 毫秒；朴素做法每次遍历全部目标，必然超时。结构性要求：必须维护「目标→贡献表 + 目标→结算历史」两级四级结构，结算只遍历该目标。领域约束：每次结算的份额之和必须为 1，history 必须能逐一回放且与当次结果一致。"""


class BountyAudit:
    """结算不能只看当前：每次分赃都要留档，事后要能查第 k 次的份额并校验守恒。构造参数 targets 是 目标 -> 需求数 的映射，否则抛 ValueError。credit(target, player, n) 累加返回是否成功；progress(target) 返回进度；settle(target) 结算返回份额字典或 None；history(target, k) 返回第 k 次结算份额；rounds(target) 返回结算次数。边界：目标未登记、n 非正、player 空串、需求为 0、k 越界，都要给出确定行为；其中前四类抛 ValueError 或 KeyError，k 越界抛 IndexError。硬性能：二十万次 credit 分散在两百个目标上总耗时不超过 250 毫秒；朴素做法每次遍历全部目标，必然超时。结构性要求：必须维护「目标→贡献表 + 目标→结算历史」两级四级结构，结算只遍历该目标。领域约束：每次结算的份额之和必须为 1，history 必须能逐一回放且与当次结果一致。"""

    def credit(self, target, player, n):
        """累加"""
        raise NotImplementedError

    def progress(self, target):
        """进度"""
        raise NotImplementedError

    def settle(self, target):
        """结算"""
        raise NotImplementedError

    def history(self, target, k):
        """历史份额"""
        raise NotImplementedError

    def rounds(self, target):
        """结算次数"""
        raise NotImplementedError

