import math
from bot import target_weights, zscore, CAP_GROSS, CAP_PAIR, FLOOR_GROSS
from bind import nonce


def test_weights_capped_and_floored():
    for zs in ([0, 0, 0, 0], [3, -3, 3, -3], [0.1, 0, 0, 0], [10, 10, 10, 10]):
        w = target_weights(zs)
        assert all(abs(x) <= CAP_PAIR + 1e-9 for x in w)
        assert sum(abs(x) for x in w) <= CAP_GROSS + 1e-9
        assert sum(abs(x) for x in w) >= FLOOR_GROSS - 0.002


def test_mean_reversion_sign():
    w = target_weights([2.0, -2.0, 0.0, 0.0])
    assert w[0] < 0 < w[1]


def test_zscore_flat_series():
    assert abs(zscore([1.1] * 30)) < 1e-6


def test_nonce_shape():
    n = nonce("predicted-forex-week-01", "acct", "agt_x")
    assert n.startswith("mf1:") and len(n) == 44
