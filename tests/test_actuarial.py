import numpy as np
import pytest

from liferisk.actuarial import cashflows, policy, SHOCKS


def test_one_year_by_hand():
    # 10% mortality, $1,000 face, $10 start maintenance, $20 end claim cost,
    # $5 acquisition, 2% variable, 3% profit and 10% annual interest.
    r, s = cashflows(
        [0.1],
        0.7,
        0.1,
        1000,
        maintenance=10,
        claim=20,
        acquisition=5,
        variable=0.02,
        margin=0.03,
    )
    assert r["premium"] == pytest.approx((15 + 102 / 1.1) / 0.95)
    assert r["pv_profit"] == pytest.approx(0.03 * r["premium"])
    assert s.expiry[0] == pytest.approx(0.27)
    assert s.next_active[0] == 0


def backward(q, l, rate, face, premium, maint, claim, c):
    value = 0.0
    for death in reversed(q):
        value = (
            maint
            - (1 - c) * premium
            + (death * (face + claim) + (1 - death) * (1 - l) * value) / (1 + rate)
        )
    return value


def test_independent_backward_price_and_reserve():
    from scipy.optimize import brentq

    q = [0.01, 0.04, 0.08]
    # Recursive liability plus target PV premiums equals zero at issue.
    p = brentq(
        lambda x: 200 + backward(q, 0.1, 0.06, 50000, x, 45, 300, 0.06 + 0.05), 0, 20000
    )
    result, s = cashflows(q, 0.1, 0.06, 50000)
    assert result["premium"] == pytest.approx(p)
    assert s.acquisition.tolist() == [200, 0, 0]
    val, _ = cashflows(q[1:], 0.1, 0.06, 50000, premium=p, acquisition=0)
    assert val["liability"] == pytest.approx(
        backward(q[1:], 0.1, 0.06, 50000, p, 45, 300, 0.06)
    )
    assert val["liability"] == pytest.approx(s.pv_loss[1:].sum() * 1.06 / s.in_force[1])


@pytest.mark.parametrize("q,l", [(0, 0), (1, 1), (0.02, 1), (1, 0), (0.01, 0.03)])
def test_conservation(q, l):
    _, s = cashflows([q] * 20, l, 0, 100000)
    np.testing.assert_allclose(
        s.in_force, s.deaths + s.lapses + s.next_active + s.expiry
    )
    assert s.deaths.sum() <= 1 + 1e-12
    if q == 0:
        assert s.benefits.sum() == 0


@pytest.mark.parametrize(
    "kwargs",
    [
        dict(q=[1.01]),
        dict(lapse=-0.01),
        dict(rate=-1),
        dict(margin=0.95),
        dict(face=-1),
        dict(q=[float("nan")]),
    ],
)
def test_reject_invalid(kwargs):
    params = dict(q=[0.1], lapse=0.04, rate=0.03, face=50000)
    with pytest.raises(ValueError):
        cashflows(**(params | kwargs))


def test_maturity_and_sunk_costs():
    r, _ = policy(40, "F", "ns", 250000, "demo")
    v, s = policy(40, "F", "ns", 250000, "demo", 20, r["premium"])
    assert v["liability"] == 0 and s.empty
    v, _ = policy(40, "F", "ns", 250000, "demo", 0, r["premium"])
    assert v["liability"] == pytest.approx(r["liability"] - 200)
