"""Month-end close steps: reconcile, correct, allocate, consolidate, budget vs. actual."""
from __future__ import annotations

import pandas as pd

from .generate import CORPORATE, DIVISIONS, IC_ACCOUNT, IC_RECOVERY, SHARED

ALLOC_BASIS = {7100: "square_feet", 7200: "headcount"}


def reconcile(src: pd.DataFrame, gl: pd.DataFrame) -> pd.DataFrame:
    """Match every source document to the GL and classify exceptions."""
    g = gl.groupby("doc_id").agg(gl_count=("je_id", "size"), gl_amount=("amount", "first"),
                                 gl_division=("division", "first"))
    m = src.merge(g, on="doc_id", how="left")
    m["issue"] = None
    m.loc[m.gl_count.isna(), "issue"] = "not posted to GL"
    m.loc[m.gl_count > 1, "issue"] = "duplicate posting"
    posted = m.gl_count == 1
    m.loc[posted & ((m.gl_amount - m.amount).abs() > 0.01), "issue"] = "amount keying error"
    m.loc[posted & (m.gl_division != m.division) & m.issue.isna(), "issue"] = "wrong division"
    return m[m.issue.notna()][["doc_id", "source", "period", "division", "gl_division",
                               "account", "amount", "gl_amount", "gl_count", "issue"]]


def summary_recon(src: pd.DataFrame, gl: pd.DataFrame) -> pd.DataFrame:
    """Account-level GL vs. subledger balances by month."""
    a = src.groupby(["period", "account"]).amount.sum().rename("subledger")
    b = gl.groupby(["period", "account"]).amount.sum().rename("gl")
    r = pd.concat([a, b], axis=1).fillna(0)
    r["difference"] = r.gl - r.subledger
    return r.reset_index()


def correct(gl: pd.DataFrame, src: pd.DataFrame) -> pd.DataFrame:
    """Corrected ledger: one posting per source document at the source amount and division."""
    return src.copy()


def allocate(ledger: pd.DataFrame, drivers: pd.DataFrame) -> pd.DataFrame:
    """Allocate shared corporate costs to divisions by driver share."""
    shared = ledger[(ledger.division == CORPORATE) & ledger.account.isin(SHARED)]
    rows = []
    for r in shared.itertuples():
        basis = drivers.set_index("division")[ALLOC_BASIS[r.account]]
        for div, share in (basis / basis.sum()).items():
            rows.append({"doc_id": f"ALLOC-{r.doc_id}", "source": "allocation",
                         "period": r.period, "division": div, "account": r.account,
                         "amount": round(r.amount * share, 2)})
    alloc = pd.DataFrame(rows)
    return pd.concat([ledger.drop(index=shared.index), alloc], ignore_index=True)


def consolidate(ledger: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    """Division P&L columns plus eliminations; intercompany chargebacks net to zero."""
    by = ledger.pivot_table(index="account", columns="division", values="amount",
                            aggfunc="sum", fill_value=0)
    by = by.reindex(columns=DIVISIONS, fill_value=0)
    # Chargebacks are expense to receiving divisions (6800) and a recovery credit to
    # Digital (4800). Eliminate both sides so the consolidated P&L shows external cost only.
    ic_gross = float(by.loc[IC_ACCOUNT, DIVISIONS].sum()) if IC_ACCOUNT in by.index else 0.0
    by["Eliminations"] = 0.0
    for acct in (IC_ACCOUNT, IC_RECOVERY):
        if acct in by.index:
            by.loc[acct, "Eliminations"] = -by.loc[acct, DIVISIONS].sum()
    by["Consolidated"] = by[DIVISIONS].sum(axis=1) + by["Eliminations"]
    return by, ic_gross


def budget_vs_actual(ledger: pd.DataFrame, budget: pd.DataFrame, drivers: pd.DataFrame,
                     pct: float = 0.10, dollars: float = 50_000) -> pd.DataFrame:
    """Annual budget vs. actual by division and account, with a materiality flag."""
    b = allocate(budget.rename(columns={"budget": "amount"}).assign(doc_id="B", source="b"), drivers)
    act = ledger[~ledger.account.isin([IC_ACCOUNT, IC_RECOVERY])].groupby(["division", "account"]).amount.sum()
    bud = b.groupby(["division", "account"]).amount.sum()
    t = pd.concat([bud.rename("budget"), act.rename("actual")], axis=1).fillna(0).reset_index()
    t["variance"] = t.actual - t.budget
    t["variance_pct"] = t.variance / t.budget
    t["material"] = (t.variance_pct.abs() >= pct) & (t.variance.abs() >= dollars)
    return t
