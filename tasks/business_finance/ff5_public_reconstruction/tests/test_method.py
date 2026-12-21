"""Offline regression cases for the formation, deduction and source checks."""

import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

import score_bundle as scorer


def groups(values, nyse, labels):
    cuts = np.percentile(values[nyse], [30, 70])
    return np.array(list(labels))[np.digitize(values, cuts, right=True)]


def formation():
    rng = np.random.default_rng(614)
    size = np.arange(1, 121, dtype=float)
    nyse = size > 30
    table = pd.DataFrame({"ticker": [f"Test{int(rank)}" for rank in size], "cik": size,
                          "year": 2014, "nyse": nyse, "me_june": size, "me_dec": rng.permutation(size),
                          "be": rng.permutation(size), "op": (rng.permutation(size) + size / 2) / 100,
                          "inv": rng.permutation(size) / 200 - 0.3})
    table["size_group"] = np.where(size <= 75.5, "S", "B")
    table["bm_group"] = groups(table.be / table.me_dec, nyse, "LNH")
    table["op_group"] = groups(table.op, nyse, "WNR")
    table["inv_group"] = groups(table.inv, nyse, "CNA")
    return table


def audit_data():
    issuers = pd.DataFrame(scorer.ISSUERS.items(), columns=["ticker", "cik"])
    table = issuers.merge(pd.DataFrame({"year": scorer.YEARS}), how="cross")
    panel = issuers.merge(pd.DataFrame({"month": scorer.MONTHS}), how="cross").assign(me_lag=100.0)
    table = table.assign(nyse=~table.ticker.isin(scorer.NASDAQ_SAMPLE), me_june=100.0, me_dec=105.0,
                         bm_group="H", op_group="R", inv_group="C")
    sec = table[["cik", "year"]].rename(columns={"year": "fyear"})
    sec.fyear -= 1
    for field in [*scorer.DEFERRED_TAX, "itc", "se_nci", "nci", "liabilities", "interest", "rnd",
                  "sga", "rev_bank", "gross", "opinc", "dep"]:
        sec[field] = np.nan
    bank = table.ticker.isin(scorer.BANK_SAMPLE)
    sec = sec.assign(se=100.0, ps=np.where(bank, 20.0, 0.0), dt_noncurrent=np.where(bank, 0.0, 20.0),
                     rev=200.0, cogs=50.0, assets=100.0 + 40 * (sec.fyear % 2), assets_prev=100.0)
    table["be"] = sec.se - sec.ps + sec.dt_noncurrent
    table["op"] = 150 / table.be
    table["inv"] = sec.assets / sec.assets_prev - 1
    floats = table[["cik", "year"]].assign(public_float=9e7)
    return table, panel, sec, floats


class MethodTests(unittest.TestCase):
    def test_recomputed_bundles(self):
        valid = formation()
        conditional = valid.copy()
        for _, cell in valid.groupby("size_group"):
            conditional.loc[cell.index, "op_group"] = groups(cell.op, cell.nyse, "WNR")
        june_bm = valid.assign(bm_group=groups(valid.be / valid.me_june, valid.nyse, "LNH"))
        all_median = valid.assign(size_group=np.where(valid.me_june <= 60.5, "S", "B"))
        rf = pd.Series(np.linspace(0.0, 0.45, len(scorer.MONTHS)), index=scorer.MONTHS)
        panel = valid[["ticker", "me_june"]].rename(columns={"me_june": "me_lag"})
        panel = panel.merge(pd.DataFrame({"month": scorer.MONTHS}), how="cross")
        panel["ret"] = np.cos(panel.month.dt.month) / 15 + np.sin(panel.me_lag) / 10
        with tempfile.TemporaryDirectory(dir=".") as directory:
            root = Path(directory)
            rf.rename("rf").to_csv(root / "rf_monthly.csv", index_label="month")
            panel.to_csv(root / "monthly_returns.csv", index=False)
            for sample, wrong in [(valid, None), (conditional, "op_group"), (june_bm, "bm_group"),
                                  (all_median, "size_group")]:
                table = pd.concat([sample.assign(year=year) for year in scorer.YEARS], ignore_index=True)
                table.sample(frac=1, random_state=2).to_csv(root / "june_assignments.csv", index=False,
                                                             encoding="utf-8-sig", float_format="%.6g")
                factors, _ = scorer.recompute(panel, table, rf)
                path = root / "ff5_factors_monthly_2015_onward.csv"
                factors.to_csv(path, index_label="date")
                result = scorer.score(root, root)
                if wrong:
                    self.assertEqual(result["failed_check"], 4)
                    self.assertGreater(result["breakpoints"][wrong]["share"], 0.01)
                else:
                    self.assertEqual(result["failed_check"], 6)
                    for multiplier in (1, 2):
                        factors.assign(MKT_RF=factors.MKT_RF + multiplier * rf).to_csv(path, index_label="date")
                        result = scorer.score(root, root)
                        self.assertEqual(result["failed_check"], 5)
                        self.assertFalse(result["treasury"]["ok"])

    def test_eligibility_ties_and_rounding(self):
        table = formation()
        table.loc[0, ["be", "bm_group", "op_group", "op"]] = [-1, "", "", np.nan]
        table.loc[1, ["me_dec", "bm_group"]] = [np.nan, ""]
        table.loc[2:3, "me_june"] = [75.5, 75.50001]
        table.loc[2:3, "size_group"] = ["B", "S"]
        self.assertTrue(all(check["share"] == 0 for check in scorer.breakpoints(table).values()))
        for row, group, label in [(0, "bm_group", "L"), (0, "op_group", "W"), (1, "bm_group", "H"),
                                  (0, "inv_group", "")]:
            changed = table.copy()
            changed.loc[row, group] = label
            with self.assertRaises(scorer.Fail):
                scorer.breakpoints(changed)
        for changed in (table.assign(nyse=False), table.drop(columns="me_dec")):
            with self.assertRaises(scorer.Fail):
                scorer.breakpoints(changed)

    def test_assignment_formats(self):
        table = pd.concat([formation().assign(year=year) for year in scorer.YEARS], ignore_index=True)
        with tempfile.TemporaryDirectory(dir=".") as directory:
            path = Path(directory) / "june_assignments.csv"
            table.assign(nyse=table.nyse.astype(int)).to_csv(path, index=False)
            self.assertTrue(scorer.load_assignments(path).nyse.equals(table.nyse))
            for changed in (table.drop(columns="nyse"), table.assign(nyse=""), table.assign(me_dec=0)):
                changed.to_csv(path, index=False)
                with self.assertRaises(scorer.Fail) as failure:
                    scorer.load_assignments(path)
                self.assertEqual(failure.exception.check, 2)

    def test_bill_conventions(self):
        yields = np.repeat([0.1, 2.0, 5.2, 3.0], 12)
        previous = pd.Series(yields / 12)
        month_end = previous.shift(-1).fillna(previous)
        average = (previous + 2 * month_end) / 3
        gross = pd.Series(np.cos(np.arange(len(previous))) * 5)
        for rate in (previous, month_end, average):
            self.assertTrue(scorer.treasury_check((gross - rate).round(2), gross - previous, previous)["ok"])
        for rate in (0, -previous, previous.mean(), previous * 0.8):
            self.assertFalse(scorer.treasury_check(gross - rate, gross - previous, previous)["ok"])

    def test_issuer_checks(self):
        table, panel, sec, floats = audit_data()
        market = pd.concat([panel, panel.iloc[:1].assign(ticker="NEW-A")], ignore_index=True)
        scorer.issuer_audit(table.iloc[1:], market, sec, floats)
        banks = table.ticker.isin(scorer.BANK_SAMPLE)
        for changed, check in [(table.assign(nyse=True), 7), (table.assign(cik=table.cik + 1), 7),
                               (table[~banks], 7), (table.assign(op_group=table.op_group.mask(banks, "")), 8),
                               (table.assign(inv=0.4 - table.inv), 8),
                               (table.assign(be=table.be.mask(banks, 100)), 8),
                               (table.assign(be=table.be.mask(~banks, 100)), 8),
                               (table.assign(me_dec=200), 9), (table.assign(me_june=500), 9)]:
            with self.assertRaises(scorer.Fail) as failure:
                scorer.issuer_audit(changed, panel, sec, floats)
            self.assertEqual(failure.exception.check, check)
        for ticker in ("SPY", "TSM", "SPG"):
            with self.assertRaises(scorer.Fail) as failure:
                scorer.issuer_audit(table, market.replace({"ticker": {"NEW-A": ticker}}), sec, floats)
            self.assertEqual(failure.exception.check, 7)

    def test_adjustment_alternatives(self):
        _, _, sec, _ = audit_data()
        row = sec.iloc[:1].assign(se=100.0, ps=0.0, dt_noncurrent=20.0, dt_gross=35.0)
        for be in (120.0, 135.0):
            self.assertTrue(scorer.adjusted_equity(row.assign(be=be))["tax"]["ok"])
        for be in (100.0, 155.0):
            self.assertFalse(scorer.adjusted_equity(row.assign(be=be))["tax"]["ok"])
        credit_only = row.assign(dt_noncurrent=np.nan, dt_gross=np.nan, itc=10.0)
        self.assertTrue(scorer.adjusted_equity(credit_only.assign(be=110.0))["tax"]["ok"])
        self.assertFalse(scorer.adjusted_equity(credit_only.assign(be=100.0))["tax"]["ok"])

    def test_consistent_basis(self):
        table, panel, sec, floats = audit_data()
        competing = sec.ps.eq(0)
        sec.loc[competing, ["dt_income_net", "dt_gross"]] = [10.0, 50.0]

        def audit(values):
            equity = table.be.mask(competing, values)
            return scorer.issuer_audit(table.assign(be=equity, op=150 / equity), panel, sec, floats)

        for values in (110, 120, 150, np.where(table.cik % 2, 110, 150)):
            self.assertEqual(audit(values)["adjustments"]["tax"]["share"], 1.0)
        alternating = np.where(table.year % 2, 110, 150)
        with self.assertRaises(scorer.Fail) as failure:
            audit(alternating)
        self.assertEqual(failure.exception.check, 8)
        result = failure.exception.details["issuer_audit"]["adjustments"]["tax"]
        self.assertEqual(result["share"], 0.5)
        self.assertEqual(result["basis_conflicts"], result["matched"])
        sec.loc[table.year % 2 == 0, "dt_income_net"] = np.nan
        self.assertEqual(audit(alternating)["adjustments"]["tax"]["share"], 1.0)

    def test_live_availability(self):
        history = pd.Series(0.01, index=scorer.MONTHS[:30])
        panel = pd.DataFrame({"ticker": [str(number) for number in range(100)]})
        panel = panel.merge(pd.DataFrame({"month": history.index}), how="cross").assign(me_lag=10, ret=0.01)
        requested = set()

        def fetch(ticker):
            if ticker == "0" and ticker not in requested:
                requested.add(ticker)
                return None
            if ticker in ("1", "2", "3", "4", "5", "6"):
                return None
            return history

        result = scorer.online_returns(panel, "1234", fetch)
        self.assertEqual(result["share"], 0.94)
        self.assertEqual(result["not_served"], 6)
        self.assertTrue(result["review_availability"])
        self.assertEqual(len(result["retried"]), 7)
        self.assertTrue(result["detail"]["0"]["agree"])
        self.assertIn("history_sha256", result["detail"]["0"])
        self.assertFalse(scorer.agreement(history, history.iloc[10:])["agree"])
        self.assertFalse(scorer.agreement(history + 0.01, history)["agree"])
        with self.assertRaises(RuntimeError):
            scorer.online_returns(panel, "1234", lambda ticker: None)
        with self.assertRaises(RuntimeError):
            scorer.online_returns(panel[panel.ticker.astype(int) < 39], "1234", lambda ticker: history)


if __name__ == "__main__":
    unittest.main()
