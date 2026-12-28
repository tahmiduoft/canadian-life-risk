import numpy as np
import pytest
from liferisk.portfolio import book, simulate, stress, tail
from liferisk.actuarial import SHOCKS, policy


@pytest.fixture(scope="module")
def portfolio():
    return book(1500, "demo")


def test_book_and_scenarios(portfolio):
    policies, c = portfolio
    assert (
        len(policies) == 1500
        and c["count"].sum() == 1500
        and policies.synthetic_id.is_unique
    )
    s, a, seg = stress(c, "demo")
    s = s.set_index("scenario")
    for name in SHOCKS:
        assert s.loc[name, "liability"] == pytest.approx(
            a.loc[a.scenario == name, "pv_loss"].sum()
        )
        assert s.loc[name, "delta_liability"] == pytest.approx(
            seg.loc[seg.scenario == name, "delta"].sum(), abs=1e-8
        )
        year = a[(a.scenario == name) & (a.year == 1)].iloc[0]
        assert year.premiums == pytest.approx(policies.premium.sum())
    assert s.loc["Base", "delta_liability"] == 0
    assert (
        s.loc["Mortality +20%", "delta_liability"]
        > 0
        > s.loc["Mortality -20%", "delta_liability"]
    )
    assert s.loc["Expense level +15%", "delta_liability"] > 0
    assert SHOCKS["Interest -100bp"].rate_shift == -0.01


def test_seed_and_treaty(portfolio):
    _, c = portfolio
    a = simulate(c, "demo", 200)
    assert a.equals(simulate(c, "demo", 200))
    assert not a.equals(simulate(c, "demo", 200, 18))
    assert ((a.deaths + a.lapses + a.expiries) == 1500).all()
    assert (a[["deaths", "lapses", "expiries"]] >= 0).all().all()
    np.testing.assert_allclose(
        a.retained_loss, a.gross_loss + a.ceded_premium * 0.88 - a.recoveries
    )
    b = simulate(c, "demo", 200, share=0)
    np.testing.assert_array_equal(a.gross_loss, b.retained_loss)
    assert np.isfinite(a).all().all()


def test_no_systematic_reconciliation(portfolio):
    _, c = portfolio
    analytical = sum(
        policy(r.age, r.sex, r.smoke, r.face, "demo", 0, r.premium)[0]["liability"]
        * r.count
        for r in c.itertuples()
    )
    control = tail(simulate(c, "demo", 1000, 44, systematic=False).gross_loss)
    assert abs(control["mean"] - analytical) < 4 * control["se_mean"]


def test_known_empirical_tail():
    r = tail(np.arange(1, 101))
    assert (r["var95"], r["es95"], r["p50"], r["p90"]) == (95, 98, 50, 90)
    # Two equally bad outcomes and fractional mass at boundary.
    assert tail(np.array([0] * 20 + [10] * 2))["es95"] == 10


def test_expense_shock_timing():
    r, s = policy(40, "M", "ns", 250000, "demo", 5, 300, "Expense inflation +2%/yr")
    assert s.maintenance.iloc[0] == 45 and s.claim_expense.iloc[0] == pytest.approx(
        s.deaths.iloc[0] * 300 * 1.02
    )
    assert s.maintenance.iloc[1] == pytest.approx(45 * 1.02 * s.in_force.iloc[1])
