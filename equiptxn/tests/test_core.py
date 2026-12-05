import math

import pytest

import equiptxn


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


def _e():
    return equiptxn.EquipTxn(['head', 'body'])

CASES = [
    ("equip_bool", lambda: isinstance(_e().equip('head', 'h', {'atk': 2.0}), bool)),
    ("stats_after", lambda: (_e().equip('head', 'h', {'atk': 2.0}), _e().stats())[1] == {'atk': 2.0}),
    ("stats_merge", lambda: (_e().equip('head', 'h', {'atk': 2.0}), _e().equip('body', 'b', {'atk': 3.0}), _e().stats()['atk'])[2] == 5.0),
    ("replace_slot", lambda: (_e().equip('head', 'a', {'atk': 5.0}), _e().equip('head', 'b', {'atk': 1.0}), _e().stats()['atk'])[2] == 1.0),
    ("batch_ok", lambda: (_e().equip('head', 'a', {}), _e().batch([('body', 'b', {'def': 2.0})]))[1] is True),
    ("batch_atomic", lambda: (_e().equip('head', 'a', {}), _e().batch([('body', 'b', {}), ('zz', 'c', {})]))[1] is False),
    ("atomic_stats", lambda: (_e().equip('head', 'a', {'atk': 1.0}), _e().batch([('body', 'b', {}), ('zz', 'c', {})]), _e().stats()['atk'])[2] == 1.0),
    ("rollback_true", lambda: (_e().equip('head', 'a', {}), _e().batch([('body', 'b', {'d': 1.0})]), _e().rollback())[2] is True),
    ("rollback_undo", lambda: (_e().equip('head', 'a', {}), _e().batch([('body', 'b', {'d': 1.0})]), _e().rollback(), _e().stats())[3] == {}),
    ("rollback_empty", lambda: equiptxn.EquipTxn(['head']).rollback() is False),
    ("bad_piece", lambda: (_e().equip('head', 'a', {}), _raises(lambda: _e().equip('body', '', {})))[1]),
    ("nan_stat", lambda: (_e().equip('head', 'a', {}), _raises(lambda: _e().equip('body', 'b', {'x': float('nan')})))[1]),
    ("bad_slots", lambda: (_e().equip('head', 'a', {}), _raises(lambda: equiptxn.EquipTxn([])))[1]),
    ("deterministic", lambda: (_e().equip('head', 'a', {'atk': 1.0}) == _e().equip('head', 'a', {'atk': 1.0}))),
    ("perf_100k", lambda: _under(lambda: ([_e().batch([('head', 'p%d' % i, {'atk': 1.0})]) for i in range(100000)] and [_e().stats()] and 1), 0.25)),]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
