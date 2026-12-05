import math

import pytest

import lootfair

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


M = {'a': 1.0, 'b': 1.0, 'c': 1.0}


def _l():
    return lootfair.LootFair(M, 0.9, 2)

CASES = [
    ('distribute_list', lambda: isinstance(_l().distribute(3), list)),
    ('distribute_len', lambda: (_l().distribute(3), len(_l().distribute(3)))[1] == 3),
    ('streak_cap', lambda: (_l().distribute(6), max(_l().streak(n) for n in ('a', 'b', 'c')) <= 2)[1]),
    ('everyone_gets', lambda: (_l().distribute(3), sorted(_l().tally().values()))[1] == [1, 1, 1]),
    ('weight_decays', lambda: (_l().distribute(6), _l().weight('a') < 1.0)[1]),
    ('tally_sum', lambda: (_l().distribute(7), sum(_l().tally().values()))[1] == 7),
    ('streak_resets', lambda: (_l().distribute(9), min(_l().streak(n) for n in ('a', 'b', 'c')))[1] <= 2),
    ('zero_count', lambda: _l().distribute(0) == []),
    ('bad_weight', lambda: (_l().distribute(1), _raises(lambda: lootfair.LootFair({'x': 0.0}, 0.9, 2)))[1]),
    ('empty_members', lambda: (_l().distribute(1), _raises(lambda: lootfair.LootFair({}, 0.9, 2)))[1]),
    ('negative_n', lambda: (_l().distribute(1), _raises(lambda: _l().distribute(-1)))[1]),
    ('bad_decay', lambda: (_l().distribute(1), _raises(lambda: lootfair.LootFair({'a': 1.0}, 1.5, 2)))[1]),
    ('bad_cap', lambda: (_l().distribute(1), _raises(lambda: lootfair.LootFair({'a': 1.0}, 0.9, 0)))[1]),
    ('deterministic', lambda: (_l().distribute(3) == _l().distribute(3))),
    ('perf_100k', lambda: _under(lambda: lootfair.LootFair({'m%d' % i: 1.0 + (i % 7) for i in range(2000)}, 0.99, 3).distribute(100000), 0.3)),
]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
