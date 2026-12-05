import math

import pytest

import craftqueue


def _raises(fn):
    try:
        fn()
    except Exception:
        return True
    return False


def _under(fn, limit):
    import time
    t0 = time.perf_counter()
    fn()
    return (time.perf_counter() - t0) <= limit


def _c():
    return craftqueue.CraftQueue(2)

CASES = [
    ("enqueue_bool", lambda: isinstance(_c().enqueue('a', 3, 5), bool)),
    ("tick_list", lambda: (_c().enqueue('a', 1, 0), isinstance(_c().tick(1), list))[1]),
    ("completes", lambda: (_c().enqueue('a', 1, 0), _c().tick(1))[1] == ['a']),
    ("spent_adds", lambda: (_c().enqueue('a', 5, 7), _c().spent())[1] == 7),
    ("cancel_refund", lambda: (_c().enqueue('a', 5, 7), _c().cancel('a'))[1] == 7),
    ("cancel_unknown", lambda: (_c().enqueue('a', 5, 7), _c().cancel('zz'))[1] == 0),
    ("parallel_cap", lambda: ([_c().enqueue('j%d' % i, 2, 0) for i in range(5)], _c().tick(2), len(_c().tick(0)))[2] <= 2),
    ("ledger_balances", lambda: (_c().enqueue('a', 9, 7), _c().cancel('a'), abs(_c().spent() - 7.0) < 1e-9)[2]),
    ("empty_job", lambda: (_c().enqueue('a', 1, 0), _raises(lambda: _c().enqueue('', 1, 0)))[1]),
    ("dup_job", lambda: (_c().enqueue('a', 1, 0), _raises(lambda: _c().enqueue('a', 1, 0)))[1]),
    ("bad_ticks", lambda: (_c().enqueue('a', 1, 0), _raises(lambda: _c().enqueue('b', 0, 0)))[1]),
    ("bad_cost", lambda: (_c().enqueue('a', 1, 0), _raises(lambda: _c().enqueue('b', 1, -1)))[1]),
    ("bad_n", lambda: (_c().enqueue('a', 1, 0), _raises(lambda: _c().tick(-1)))[1]),
    ("bad_stations", lambda: (_c().enqueue('a', 1, 0), _raises(lambda: craftqueue.CraftQueue(0)))[1]),
    ("perf_100k", lambda: _under(lambda: [(_c().enqueue('j%d' % i, 2, 1), _c().tick(1)) for i in range(100000)], 0.3)),]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
