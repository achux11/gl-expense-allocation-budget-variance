# Month-End Close: GL Reconciliation, Expense Allocation, Consolidation & Budget vs. Actual

![tests](https://github.com/achux11/gl-expense-allocation-budget-variance/actions/workflows/ci.yml/badge.svg)

A Python and Excel model of a corporate finance team's month-end close for a **simulated
4-division company** (FY2026, $44.6M of operating expense). It reconciles the general ledger
to its source systems, corrects misposted expenses, allocates shared costs to divisions,
consolidates the divisions with intercompany eliminations, and explains budget-vs-actual
variances to management.

> The data is simulated (see `gl/generate.py`), so the errors and variance drivers are known
> in advance. That lets the tests prove the close process finds every one of them.

## Results

| Step | Result |
|---|---|
| **GL reconciliation** | Matched **3,360 source documents** (AP invoices, payroll, intercompany) to the GL. Found **38 of 132 account-months** out of balance and a **$184K overstatement** of expense |
| **Exceptions** | Caught **all 120** injected errors with **0 false positives**: 60 wrong-division codings ($248K), 25 duplicate postings, 20 invoices never posted, 15 amount keying errors |
| **Expense allocation** | Allocated **$6.6M** of shared rent and IT cost to 4 divisions by square feet and headcount |
| **Consolidation** | Eliminated **$1.43M** of intercompany IT chargebacks, both expense and recovery, so the consolidated P&L shows **$44.58M** of external expense only |
| **Budget vs. actual** | Total spend landed **0.18% under budget**, but that flat total hid **4 material variances** (both ±10% **and** ±$50K) |

### Material variances explained

| Division | Account | Budget | Actual | Variance | Driver |
|---|---|---|---|---|---|
| Optical Labs | Contract Labor | $792K | $642K | **-$150K (-19.0%)** | Contractor hiring freeze |
| Retail | Marketing | $924K | $1,039K | **+$115K (+12.4%)** | Unbudgeted holiday campaign |
| Digital | Software & Licenses | $288K | $351K | **+$63K (+21.7%)** | Mid-year licensing overrun |
| Insurance Services | Travel | $194K | $248K | **+$54K (+27.7%)** | Client onsite visits after a new contract |

The lesson for management: a total that matches budget can still hide cost overruns that
were offset by underspending somewhere else.

## Excel deliverable

`outputs/month_end_close_FY2026.xlsx` has these sheets:
- **Recon Exceptions:** every exception, classified.
- **GL vs Subledger:** balances by account and month.
- **Consolidation:** division columns, eliminations, consolidated.
- **Budget vs Actual:** live `variance`, `variance %` and `REVIEW` flag formulas, plus totals.
- **Allocation Drivers:** live driver-share formulas.

## How it works

```
gl/generate.py   simulated chart of accounts, budget, subledgers and GL with injected errors
gl/close.py      reconcile -> correct -> allocate -> consolidate -> budget_vs_actual
run.py           runs the close and writes outputs/ (CSV, Excel, summary.json)
tests/           6 pytest checks: every error caught, ledger ties to subledger,
                 allocations preserve cost, intercompany nets to zero, materiality rule
```

```bash
pip install -r requirements.txt
python -m gl.generate && python run.py
pytest -q
```

## Limits

Simulated data. Revenue, accruals and balance sheet accounts are out of scope. The model
covers operating expense only.
