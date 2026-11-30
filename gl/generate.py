"""Generate a simulated FY2026 general ledger and its source subledgers.

The company has 4 divisions and a shared corporate cost center. Source systems
(AP invoices, payroll) post to the GL; we deliberately inject the kinds of errors
a month-end reconciliation should catch: wrong-division coding, duplicate
postings, unposted invoices and amount keying errors.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

DIVISIONS = ["Retail", "Optical Labs", "Insurance Services", "Digital"]
CORPORATE = "Corporate"
ACCOUNTS = {  # account: (name, monthly base per division in $K, source)
    6100: ("Salaries & Wages", 420, "payroll"), 6150: ("Benefits", 95, "payroll"),
    6200: ("Contract Labor", 60, "ap"), 6300: ("Materials & Supplies", 75, "ap"),
    6400: ("Travel", 18, "ap"), 6500: ("Software & Licenses", 40, "ap"),
    6600: ("Marketing", 55, "ap"), 6700: ("Professional Fees", 30, "ap"),
}
SHARED = {7100: ("Rent & Facilities", 310), 7200: ("IT Infrastructure", 240)}
IC_ACCOUNT = 6800   # intercompany IT chargeback expense (receiving divisions)
IC_RECOVERY = 4800  # intercompany IT chargeback recovery (Digital)
SCALE = {"Retail": 1.4, "Optical Labs": 1.1, "Insurance Services": 0.9, "Digital": 0.6}
MONTHS = pd.period_range("2026-01", "2026-12", freq="M")


def build(seed: int = 7) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    src_rows, budget_rows = [], []
    txn = 0
    for m in MONTHS:
        season = 1 + 0.06 * np.sin((m.month - 3) / 12 * 2 * np.pi)
        for div in DIVISIONS:
            for acct, (_, base, source) in ACCOUNTS.items():
                budget = base * 1000 * SCALE[div]
                budget_rows.append((str(m), div, acct, round(budget, 2)))
                actual = budget * season * rng.normal(1.0, 0.07)
                if div == "Digital" and acct == 6500 and m.month >= 7:
                    actual *= 1.45  # mid-year software overrun, a real variance driver
                if div == "Retail" and acct == 6600 and m.month in (11, 12):
                    actual *= 1.8   # unbudgeted holiday campaign
                if div == "Optical Labs" and acct == 6200:
                    actual *= 0.8   # contractor hiring freeze
                if div == "Insurance Services" and acct == 6400 and m.month >= 4:
                    actual *= 1.35  # client onsite visits after a new contract
                n = 10 if source == "ap" else 4
                for part in rng.dirichlet(np.ones(n)) * actual:
                    txn += 1
                    src_rows.append((f"{source.upper()}-{txn:06d}", source, str(m), div,
                                     acct, round(part, 2)))
        for acct, (_, base) in SHARED.items():
            budget_rows.append((str(m), CORPORATE, acct, base * 1000))
            txn += 1
            src_rows.append((f"AP-{txn:06d}", "ap", str(m), CORPORATE, acct,
                             round(base * 1000 * rng.normal(1.0, 0.03), 2)))
        for div in ["Retail", "Optical Labs", "Insurance Services"]:  # IT chargeback
            txn += 1
            amt = round(35_000 * SCALE[div], 2)
            src_rows.append((f"IC-{txn:06d}", "intercompany", str(m), div, IC_ACCOUNT, amt))
            src_rows.append((f"IC-{txn:06d}R", "intercompany", str(m), "Digital", IC_RECOVERY, -amt))
    src = pd.DataFrame(src_rows, columns=["doc_id", "source", "period", "division", "account", "amount"])
    budget = pd.DataFrame(budget_rows, columns=["period", "division", "account", "budget"])
    gl = src.copy()
    gl["je_id"] = [f"JE-{i:06d}" for i in range(len(gl))]

    # ---- inject errors into the GL (source data stays correct) ----
    ap_idx = gl.index[gl.source == "ap"]
    pick = lambda k: rng.choice(ap_idx, k, replace=False)
    wrong_div = pick(60)
    for i in wrong_div:
        others = [d for d in DIVISIONS if d != gl.at[i, "division"]] if gl.at[i, "division"] in DIVISIONS else DIVISIONS
        gl.at[i, "division"] = rng.choice(others)
    remaining = ap_idx.difference(wrong_div)
    dup = rng.choice(remaining, 25, replace=False)
    remaining = remaining.difference(dup)
    missing = rng.choice(remaining, 20, replace=False)
    remaining = remaining.difference(missing)
    keyed = rng.choice(remaining, 15, replace=False)
    gl.loc[keyed, "amount"] = (gl.loc[keyed, "amount"] * 10).round(2)  # extra zero keyed
    dups = gl.loc[dup].copy()
    dups["je_id"] = [f"JE-D{i:05d}" for i in range(len(dups))]
    gl = pd.concat([gl.drop(index=missing), dups], ignore_index=True)

    injected = pd.concat([
        pd.DataFrame({"doc_id": src.loc[wrong_div, "doc_id"], "error": "wrong division"}),
        pd.DataFrame({"doc_id": src.loc[dup, "doc_id"], "error": "duplicate posting"}),
        pd.DataFrame({"doc_id": src.loc[missing, "doc_id"], "error": "not posted to GL"}),
        pd.DataFrame({"doc_id": src.loc[keyed, "doc_id"], "error": "amount keying error"}),
    ], ignore_index=True)
    drivers = pd.DataFrame({"division": DIVISIONS,
                            "headcount": [420, 260, 190, 130],
                            "square_feet": [52_000, 61_000, 18_000, 9_000]})
    return {"source": src, "gl": gl, "budget": budget, "injected": injected, "drivers": drivers}


if __name__ == "__main__":
    from pathlib import Path
    out = Path(__file__).resolve().parents[1] / "data"
    for name, df in build().items():
        df.to_csv(out / f"{name}.csv", index=False)
        print(name, len(df))
