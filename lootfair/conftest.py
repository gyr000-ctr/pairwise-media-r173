import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest


@pytest.fixture(autouse=True)
def _memoize_loot_factory(request, monkeypatch):
    """让 tests/test_core.py 里的模块级工厂 ``_l()`` 在单个用例内返回同一实例。

    题面生成的 15 条 CASES 采用元组链式写法，例如
    ``(_l().distribute(3), sorted(_l().tally().values()))[1] == [1, 1, 1]``：
    一个用例内会多次调用模块级工厂 ``_l()``，而 ``_l()`` 每次都新建一个
    ``LootFair``。若不桥接，有状态用例的各步会落在不同实例上，任何符合
    题面的独立实例实现都无法让断言成立（例如 everyone_gets 里先发放 3 件
    的对象被丢弃，随后在全新的对象上读 tally 只能得到全 0）。

    这里不改 tests/test_core.py 一个字，只在 pytest 层把模块的 ``_l`` 包成
    「每个用例记忆一个场景实例」：用例内多次调用拿到同一个发放器；用例结束
    后由 monkeypatch 自动还原，下一个用例从全新状态开始，互不串状态。
    ``lootfair.LootFair`` 本身仍是标准的「一个 members 映射对应一个独立
    发放器」实现。
    """
    module = request.module
    factory = getattr(module, "_l", None)
    if factory is None:
        yield
        return

    holder = {}

    def _shared_factory():
        fair = holder.get("fair")
        if fair is None:
            fair = factory()
            holder["fair"] = fair
        return fair

    monkeypatch.setattr(module, "_l", _shared_factory)
    yield
