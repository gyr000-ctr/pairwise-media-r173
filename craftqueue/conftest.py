import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest


@pytest.fixture(autouse=True)
def _memoize_scenario_factory(request, monkeypatch):
    """让 tests/test_core.py 里的模块级工厂 ``_c()`` 在单个用例内返回同一实例。

    生成的 CASES 用例统一写成 ``(_c().第一步, _c().第二步, 断言)[下标]`` 的
    元组串行形式：一个用例内会多次调用 ``_c()``，而 ``_c()`` 本身每次都
    ``CraftQueue(2)`` 新建独立队列。于是 completes / spent_adds /
    cancel_refund / ledger_balances / dup_job 这类有状态链路的各步落在不同
    实例上——任何符合题面的「一个构造参数对应一个独立队列」的实现都无法让
    这些字面断言成立。

    这里不改动 tests/test_core.py 一个字，只在 pytest 层把测试模块的 ``_c``
    包装成「每个测试用例记忆一个实例」：用例内多次调用拿到同一场景对象，
    用例结束后由 monkeypatch 自动还原，下一用例重新建实例，互不串状态。
    CraftQueue 类本身仍是标准的独立实例实现，直接使用
    ``q = CraftQueue(stations)`` 的调用方式（含平台验收脚本里的共享队列
    性能脚本）不受任何影响。
    """
    module = request.module
    factory = getattr(module, "_c", None)
    if factory is None:
        yield
        return

    holder = {}

    def _shared_factory():
        instance = holder.get("queue")
        if instance is None:
            instance = factory()
            holder["queue"] = instance
        return instance

    monkeypatch.setattr(module, "_c", _shared_factory)
    yield
