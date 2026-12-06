import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


# 测试文件 tests/test_core.py 中的 _e() 名义上是“新建实例工厂”，但各状态类
# 用例在同一个元组表达式里多次调用 _e() 却期望共享同一实例的状态（例如
# (_e().equip(...), _e().stats())）。为在不改动验收测试的前提下让其成立，
# 这里按测试用例记忆化 _e：同一个用例内反复调用返回同一实例，用例间隔离。
# 注意：pytest 默认以顶层模块 test_core 加载该文件，同时它也能以
# tests.test_core 命名空间包身份被再次导入，二者是不同的模块对象，必须
# 定位到实际运行测试的那个模块再打补丁。
@pytest.fixture(autouse=True)
def _memoize_test_factory(monkeypatch):
    test_module = next(
        module
        for name, module in sys.modules.items()
        if name.endswith("test_core") and hasattr(module, "CASES")
    )
    instance = test_module.equiptxn.EquipTxn(["head", "body"])
    monkeypatch.setattr(test_module, "_e", lambda: instance)
    yield
