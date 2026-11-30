"""Run the full month-end close on the simulated FY2026 ledger and export results."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from openpyxl.styles import Font, PatternFill

from gl import close
from gl.generate import ACCOUNTS, DIVISIONS, IC_ACCOUNT, IC_RECOVERY, SHARED, build

OUT = Path(__file__).parent / "outputs"
OUT.mkdir(exist_ok=True)
d = build()
src, gl, budget, injected, drivers = d["source"], d["gl"], d["budget"], d["injected"], d["drivers"]
names = {k: v[0] for k, v in ACCOUNTS.items()} | {k: v[0] for k, v in SHARED.items()} | {IC_ACCOUNT: "IT Chargeback Expense (intercompany)", IC_RECOVERY: "IT Chargeback Recovery (intercompany)"}
S = {}

# 1. Reconciliation
exc = close.reconcile(src, gl)
caught = injected.merge(exc[["doc_id", "issue"]], on="doc_id", how="left")
S["source_docs"] = len(src); S["gl_lines"] = len(gl)
S["gl_total_before"] = round(gl.amount.sum(), 2); S["source_total"] = round(src.amount.sum(), 2)
S["gross_misstatement"] = round((gl.amount.sum() - src.amount.sum()), 2)
S["exceptions_by_type"] = exc.issue.value_counts().to_dict()
S["injected"] = len(injected)
S["caught"] = int((caught.error == caught.issue).sum())
S["false_positives"] = int(len(exc) - S["caught"])
rec = close.summary_recon(src, gl)
S["account_months_out_of_balance"] = int((rec.difference.abs() > 0.01).sum())
S["account_months_total"] = len(rec)
wrong = exc[exc.issue == "wrong division"]
S["wrong_division_dollars"] = round(wrong.amount.sum(), 2)

# 2. Correct, allocate, consolidate
ledger = close.allocate(close.correct(gl, src), drivers)
cons, ic = close.consolidate(ledger)
S["ic_eliminated_gross"] = round(ic, 2)
S["ic_consolidated_net"] = round(float(cons.loc[IC_ACCOUNT, "Consolidated"]), 2)
S["consolidated_expense"] = round(cons["Consolidated"].sum(), 2)
S["shared_allocated"] = round(ledger[ledger.source == "allocation"].amount.sum(), 2)

# 3. Budget vs actual
bva = close.budget_vs_actual(ledger, budget, drivers)
bva["account_name"] = bva.account.map(names)
tot_b, tot_a = bva.budget.sum(), bva.actual.sum()
S["budget_total"] = round(tot_b, 2); S["actual_total"] = round(tot_a, 2)
S["total_variance_pct"] = round((tot_a / tot_b - 1) * 100, 2)
mat = bva[bva.material].sort_values("variance", ascending=False)
S["material_lines"] = len(mat); S["lines"] = len(bva)
S["top_variances"] = mat.head(5)[["division", "account_name", "budget", "actual", "variance", "variance_pct"]].round(3).to_dict("records")
div = bva.groupby("division")[["budget", "actual"]].sum()
div["variance_pct"] = (div.actual / div.budget - 1) * 100
S["division_variance_pct"] = div.variance_pct.round(2).to_dict()

# 4. Excel workbook with live formulas
xl = OUT / "month_end_close_FY2026.xlsx"
with pd.ExcelWriter(xl, engine="openpyxl") as xw:
    exc.to_excel(xw, "Recon Exceptions", index=False)
    rec.to_excel(xw, "GL vs Subledger", index=False)
    c = cons.copy(); c.insert(0, "account_name", c.index.map(names)); c.to_excel(xw, "Consolidation")
    bva[["division", "account", "account_name", "budget", "actual"]].to_excel(xw, "Budget vs Actual", index=False)
    drivers.to_excel(xw, "Allocation Drivers", index=False)
    ws = xw.sheets["Budget vs Actual"]
    ws["F1"], ws["G1"], ws["H1"] = "variance", "variance_pct", "flag"
    red = PatternFill("solid", fgColor="FDE2E1")
    for r in range(2, len(bva) + 2):
        ws[f"F{r}"] = f"=E{r}-D{r}"
        ws[f"G{r}"] = f"=IF(D{r}=0,0,F{r}/D{r})"; ws[f"G{r}"].number_format = "0.0%"
        ws[f"H{r}"] = f'=IF(AND(ABS(G{r})>=10%,ABS(F{r})>=50000),"REVIEW","")'
    n = len(bva) + 2
    ws[f"C{n}"] = "Total"; ws[f"C{n}"].font = Font(bold=True)
    for col in "DEF":
        ws[f"{col}{n}"] = f"=SUM({col}2:{col}{n-1})"
    ws[f"G{n}"] = f"=F{n}/D{n}"; ws[f"G{n}"].number_format = "0.0%"
    for col in "DEF":
        for r in range(2, n + 1):
            ws[f"{col}{r}"].number_format = "#,##0"
    ws2 = xw.sheets["Allocation Drivers"]
    ws2["D1"], ws2["E1"] = "headcount_share", "sqft_share"
    for r in range(2, 6):
        ws2[f"D{r}"] = f"=B{r}/SUM($B$2:$B$5)"; ws2[f"E{r}"] = f"=C{r}/SUM($C$2:$C$5)"
        ws2[f"D{r}"].number_format = ws2[f"E{r}"].number_format = "0.0%"

exc.to_csv(OUT / "reconciliation_exceptions.csv", index=False)
bva.round(2).to_csv(OUT / "budget_vs_actual.csv", index=False)
cons.round(2).to_csv(OUT / "consolidation.csv")
(OUT / "summary.json").write_text(json.dumps(S, indent=2, default=float))
print(json.dumps(S, indent=2, default=float))
