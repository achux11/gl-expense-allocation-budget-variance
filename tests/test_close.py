import pandas as pd
import pytest

from gl import close
from gl.generate import IC_ACCOUNT, SHARED, build


@pytest.fixture(scope="module")
def d():
    return build()


def test_reconciliation_catches_every_injected_error(d):
    exc = close.reconcile(d["source"], d["gl"])
    m = d["injected"].merge(exc[["doc_id", "issue"]], on="doc_id", how="left")
    assert (m.error == m.issue).all()
    assert len(exc) == len(d["injected"])  # no false positives


def test_corrected_ledger_ties_to_subledger(d):
    led = close.correct(d["gl"], d["source"])
    assert led.amount.sum() == pytest.approx(d["source"].amount.sum(), abs=0.01)


def test_allocation_preserves_shared_cost(d):
    led = close.correct(d["gl"], d["source"])
    before = led[led.account.isin(SHARED)].amount.sum()
    after = close.allocate(led, d["drivers"])
    assert after[after.account.isin(SHARED)].amount.sum() == pytest.approx(before, abs=1)
    assert (after[after.account.isin(SHARED)].division != "Corporate").all()


def test_intercompany_eliminates_to_zero(d):
    led = close.allocate(close.correct(d["gl"], d["source"]), d["drivers"])
    cons, ic_gross = close.consolidate(led)
    assert cons.loc[IC_ACCOUNT, "Consolidated"] == pytest.approx(0, abs=0.01)
    assert ic_gross > 0


def test_consolidated_equals_sum_of_divisions_less_eliminations(d):
    led = close.allocate(close.correct(d["gl"], d["source"]), d["drivers"])
    cons, _ = close.consolidate(led)
    assert cons["Consolidated"].sum() == pytest.approx(led.amount.sum(), abs=1)


def test_materiality_flag_needs_both_thresholds():
    led = pd.DataFrame({"division": ["A", "A"], "account": [1, 2], "amount": [115_000, 2_000],
                        "doc_id": "x", "source": "s", "period": "2026-01"})
    bud = pd.DataFrame({"division": ["A", "A"], "account": [1, 2], "budget": [100_000, 1_000],
                        "period": "2026-01"})
    t = close.budget_vs_actual(led, bud, pd.DataFrame({"division": ["A"], "headcount": [1], "square_feet": [1]}))
    flags = t.set_index("account").material
    assert not flags[1] and not flags[2]  # 15% but only $15K; 100% but only $1K
