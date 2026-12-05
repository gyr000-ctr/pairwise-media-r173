import math

import pytest

import bountyaudit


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


_T = {'boss': 10, 'elite': 5}


def _b():
    return bountyaudit.BountyAudit(_T)

CASES = [
    ("credit_bool", lambda: isinstance(_b().credit('boss', 'p1', 3), bool)),
    ("progress", lambda: (_b().credit('boss', 'p1', 3), _b().progress('boss'))[1] == 3),
    ("settle_dict", lambda: (_b().credit('boss', 'p1', 10), isinstance(_b().settle('boss'), dict))[1]),
    ("rounds_count", lambda: (_b().credit('boss', 'p1', 10), _b().settle('boss'), _b().rounds('boss'))[2] == 1),
    ("history_replay", lambda: (_b().credit('boss', 'p1', 10), _b().settle('boss'), abs(sum(_b().history('boss', 0).values()) - 1.0) < 1e-9)[2]),
    ("history_matches", lambda: (_b().credit('boss', 'p1', 5), _b().credit('boss', 'p2', 5), _b().settle('boss'), _b().history('boss', 0))[3] == _b().history('boss', 0)),
    ("settle_resets", lambda: (_b().credit('boss', 'p1', 10), _b().settle('boss'), _b().progress('boss'))[2] == 0),
    ("two_rounds", lambda: (_b().credit('boss', 'p1', 10), _b().settle('boss'), _b().credit('boss', 'p1', 10), _b().settle('boss'), _b().rounds('boss'))[4] == 2),
    ("k_oob", lambda: (_b().credit('boss', 'p1', 10), _b().settle('boss'), _raises(lambda: _b().history('boss', 5)))[2]),
    ("unknown_target", lambda: (_b().credit('boss', 'p1', 1), _raises(lambda: _b().credit('zz', 'p1', 1)))[1]),
    ("bad_n", lambda: (_b().credit('boss', 'p1', 1), _raises(lambda: _b().credit('boss', 'p1', 0)))[1]),
    ("empty_player", lambda: (_b().credit('boss', 'p1', 1), _raises(lambda: _b().credit('boss', '', 1)))[1]),
    ("bad_targets", lambda: (_b().progress('boss'), _raises(lambda: bountyaudit.BountyAudit({})))[1]),
    ("deterministic", lambda: (_b().credit('boss', 'p1', 1) == _b().credit('boss', 'p1', 1))),
    ("perf_200k", lambda: _under(lambda: [(_b().credit('t%d' % (i % 200), 'p%d' % (i % 7), 1), _b().progress('t%d' % (i % 200))) for i in range(200000)], 0.25)),]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
