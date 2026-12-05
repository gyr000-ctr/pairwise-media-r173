import math

import pytest

import recipeyield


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


_REC = {'plank': {'log': 2}, 'table': {'plank': 3, 'nail': 1}, 'nail': {'ore': 1}}
_BASE = ['log', 'ore']


def _y():
    return recipeyield.RecipeYield(_REC, _BASE, 0.5)

CASES = [
    ("cost_dict", lambda: isinstance(_y().cost('plank', 4), dict)),
    ("batches_int", lambda: isinstance(_y().batches('plank', 4), int)),
    ("batches_exact", lambda: (_y().batches('plank', 8), _y().batches('plank', 8))[1] == 2),
    ("batches_round_up", lambda: (_y().batches('plank', 9), _y().batches('plank', 9))[1] == 3),
    ("waste_value", lambda: (_y().waste('plank', 9), _y().waste('plank', 9))[1] == 3),
    ("cost_scales", lambda: (_y().cost('plank', 8)['log'] >= _y().cost('plank', 4)['log'])[1]),
    ("depth", lambda: (_y().depth('plank') == 1)),
    ("cycle", lambda: (_y().cost('plank', 1), _raises(lambda: recipeyield.RecipeYield({'a': {'b': 1}, 'b': {'a': 1}}, [], 0.5)))[1]),
    ("undeclared", lambda: (_y().cost('plank', 1), _raises(lambda: recipeyield.RecipeYield({'x': {'zz': 1}}, [], 0.5)))[1]),
    ("bad_qty", lambda: (_y().cost('plank', 1), _raises(lambda: _y().cost('plank', 0)))[1]),
    ("bad_yield", lambda: (_y().cost('plank', 1), _raises(lambda: recipeyield.RecipeYield(_REC, _BASE, 0.0)))[1]),
    ("unknown_product", lambda: (_y().cost('plank', 1), _raises(lambda: _y().cost('zz', 1)))[1]),
    ("base_passthrough", lambda: (_y().cost('log', 2), _y().cost('log', 2)['log'])[1] >= 2),
    ("deterministic", lambda: (_y().cost('plank', 4) == _y().cost('plank', 4))),
    ("perf_1k", lambda: _under(lambda: ([_y().cost('table', 1000)] and 1), 0.3)),]


@pytest.mark.parametrize("name,check", CASES, ids=[c[0] for c in CASES])
def test_spec(name, check):
    assert check() is True
