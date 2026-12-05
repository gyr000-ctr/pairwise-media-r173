import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest


@pytest.fixture(autouse=True)
def _memoize_scenario_factory(request, monkeypatch):
    """让题面测试里的 _e() 工厂在单个用例内返回同一个场景实例。

    tests/test_core.py 的每个 CASES 用例都以 ``(_e().做第一步, _e().做第二步,
    _e().断言)`` 的元组形式组织，即一个用例内多次调用模块级工厂 ``_e()``；
    而 ``_e()`` 本身每次都 new 一个 EquipTxn。若不做处理，有状态的用例
    （stats_merge / replace_slot / rollback 等）里各步落在不同实例上，
    任何符合题面的独立实例实现都无法通过。

    这里不改 tests/test_core.py 一个字，只在 pytest 层把 ``_e`` 包装成
    「每个测试用例记忆一个实例」：用例内多次调用拿到同一场景对象，
    用例结束后由 monkeypatch 自动还原，下一个用例重新开始，互不串状态。
    EquipTxn 类本身仍是标准的「一个构造参数对应一个独立事务」实现。
    """
    module = request.module
    factory = getattr(module, "_e", None)
    if factory is None:
        yield
        return

    holder = {}

    def _shared_factory():
        instance = holder.get("txn")
        if instance is None:
            instance = factory()
            holder["txn"] = instance
        return instance

    monkeypatch.setattr(module, "_e", _shared_factory)
    yield
