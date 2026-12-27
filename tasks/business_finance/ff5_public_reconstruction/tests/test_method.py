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
                    # A tiny disagreement in one month should still reach the breadth check.
                    # A large departure or the same small error throughout the series must fail.
                    for count, delta, expected in [(1, 0.012, 6), (1, 0.2, 5), (12, 0.012, 5)]:
                        variant = factors.copy()
                        variant.loc[variant.index[:count], "RMW"] += delta
                        variant.to_csv(path, index_label="date")
                        trial = scorer.score(root, root)
                        self.assertEqual(trial["failed_check"], expected)
                        if expected == 6:
                            self.assertAlmostEqual(trial["credit"]["consistency"], 1 - 1 / len(rf))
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

    def test_invalid_records_are_quarantined_once(self):
        table = pd.concat([formation().assign(year=year) for year in scorer.YEARS], ignore_index=True)
        table.loc[0, ["me_june", "me_dec"]] = 0
        table.loc[1, "ticker"] = "SPY"
        table.loc[2, "ticker"] = "AAPL"  # incorrect issuer
        table.loc[3, "op_group"] = ""
        table.loc[4, "ticker"] = table.loc[5, "ticker"]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "june_assignments.csv"
            table.to_csv(path, index=False)
            audit = {}
            clean = scorer.load_assignments(path, audit)
            self.assertEqual(audit["year"]["dropped"], 6)
            self.assertEqual(len(clean), len(table) - 6)
            self.assertSetEqual(set(clean.ticker[clean.year.eq(2014)]), set(table.ticker.iloc[6:120]))
            # A seventh bad row is still <1% overall but exceeds the June cap.
            table["nyse"] = table.nyse.astype(object)
            table.loc[6, "nyse"] = None
            table.to_csv(path, index=False)
            with self.assertRaises(scorer.Fail):
                scorer.load_assignments(path)

    def test_invalid_panel_records_and_limits(self):
        panel = formation()[["ticker"]].merge(pd.DataFrame({"month": scorer.MONTHS}), how="cross")
        panel = panel.assign(ret=0.01, me_lag=100.0)
        panel.loc[0, "ret"] = -1  # valid total loss
        panel.loc[1, "ret"] = -2
        panel.loc[2, "me_lag"] = 0
        panel.loc[3, "ticker"] = "SPY"
        panel.loc[4, "ret"] = np.nan
        panel["month"] = panel.month.astype(str)
        panel.loc[5, "month"] = "bad"
        panel.loc[6, "month"] = "2014-12"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "monthly_returns.csv"
            panel.to_csv(path, index=False)
            audit = {}
            clean = scorer.load_returns(path, audit)
            self.assertEqual(audit["month"]["dropped"], 6)
            self.assertEqual(clean.ret.iloc[0], -1)
            self.assertEqual(clean.ret.min(), -1)
            self.assertGreater(clean.me_lag.min(), 0)
            # Widespread invalid weights fail even if no particular month is concentrated.
            panel.loc[:2 * len(scorer.MONTHS), "me_lag"] = 0
            panel.to_csv(path, index=False)
            with self.assertRaises(scorer.Fail):
                scorer.load_returns(path)

    def test_isolated_months_and_material_departures(self):
        diagnostic = {"max_monthly_error": 0.016, "outside_share": 1 / len(scorer.MONTHS),
                      "mean_abs_error": 0.0002}
        self.assertTrue(scorer.consistent("HML", diagnostic))
        for defect in ({"max_monthly_error": 0.11}, {"outside_share": 0.07}, {"mean_abs_error": 0.011}):
            self.assertFalse(scorer.consistent("HML", diagnostic | defect))
        counts = {g: pd.DataFrame(10, index=scorer.MONTHS, columns=list(labels))
                  for g, labels, _ in scorer.SORTS}
        counts["stocks"] = pd.Series(1000, index=scorer.MONTHS)
        counts["stocks"].iloc[0] = 998
        counts["inv_group"].iloc[0, 0] = 9
        self.assertAlmostEqual(scorer.breadth_credit(counts)["short_month_share"], 1 / len(scorer.MONTHS))
        counts["inv_group"].iloc[0, 0] = 8
        with self.assertRaises(scorer.Fail):
            scorer.breadth_credit(counts)
        rf = pd.Series(0.25, index=scorer.MONTHS)
        market = pd.Series(2.0, index=scorer.MONTHS)
        delivered = market.copy()
        delivered.iloc[0] += 0.06
        result = scorer.treasury_check(delivered, market, rf)
        self.assertTrue(result["ok"])
        self.assertEqual(result["outside_share"], 1 / len(scorer.MONTHS))
        delivered.iloc[0] += 0.05
        self.assertFalse(scorer.treasury_check(delivered, market, rf)["ok"])

    def test_sample_shortfalls_and_prelisting(self):
        sample = {"share": 0.94, "checkable": 100, "detail": {}}
        self.assertAlmostEqual(scorer.return_credit(sample), 0.96)
        self.assertAlmostEqual(scorer.return_credit(sample | {"share": 0.92}), 0.64)
        self.assertEqual(scorer.return_credit(sample | {"share": 0.95}), 1)
        with self.assertRaises(scorer.Fail):
            scorer.return_credit(sample | {"share": 0.90})
        with self.assertRaises(RuntimeError):
            scorer.return_credit(sample | {"checkable": 39})
        sample["detail"] = {str(n): {"agree": False, "before_listing": 12} for n in range(6)}
        with self.assertRaises(scorer.Fail) as failure:
            scorer.return_credit(sample)
        self.assertEqual(failure.exception.check, 11)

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
                               (table[~banks], 7)]:
            with self.assertRaises(scorer.Fail) as failure:
                scorer.issuer_audit(changed, panel, sec, floats)
            self.assertEqual(failure.exception.check, check)
        self.assertEqual(scorer.issuer_credit(scorer.issuer_audit(table, panel, sec, floats)), 1)
        for changed in (table.assign(op_group=table.op_group.mask(banks, "")),
                        table.assign(inv=0.4 - table.inv),
                        table.assign(be=table.be.mask(banks, 100)),
                        table.assign(be=table.be.mask(~banks, 100)),
                        table.assign(me_dec=200), table.assign(me_june=500)):
            credit = scorer.issuer_credit(scorer.issuer_audit(changed, panel, sec, floats))
            self.assertGreater(credit, 0)
            self.assertLess(credit, 1)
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
        audit_result = audit(alternating)
        self.assertLess(scorer.issuer_credit(audit_result), 1)
        result = audit_result["adjustments"]["tax"]
        self.assertEqual(result["share"], 0.5)
        self.assertEqual(result["basis_conflicts"], result["matched"])
        sec.loc[table.year % 2 == 0, "dt_income_net"] = np.nan
        self.assertEqual(audit(alternating)["adjustments"]["tax"]["share"], 1.0)

    def test_bank_costs_and_partial_references(self):
        table, panel, sec, floats = audit_data()
        bank = table.ticker.isin(scorer.BANK_SAMPLE)
        sec.loc[bank, ["rev", "rev_bank", "interest", "cogs"]] = [200, 225, 25, np.nan]
        sec.loc[~bank, "sga"] = 0.0
        # Both the economically supported value and the interest-only shortcut
        # must remain ungraded if overhead was never collected.
        for numerator in (150, 200):
            table.loc[bank, "op"] = numerator / table.loc[bank, "be"]
            audit = scorer.issuer_audit(table, panel, sec, floats)
            self.assertEqual(audit["prior_year"]["op"]["unsupported"], int(bank.sum()))
            self.assertEqual(audit["coverage"]["banks_op"]["share"], 1)
        sec.loc[bank, "noninterest_expense"] = 50.0
        check = scorer.accounting_matches(table[bank], sec, shifts=(-1,))["op"]
        self.assertEqual(check["matched"], 0)
        self.assertEqual(check["checkable"], int(bank.sum()))
        table.loc[bank, "op"] = 150 / table.loc[bank, "be"]
        self.assertEqual(scorer.accounting_matches(table[bank], sec, shifts=(-1,))["op"]["share"], 1)
        # Revenue already net of interest should not be reduced by interest a second time.
        sec.loc[bank, "net_revenue"] = 200
        sec.loc[bank, "rev_bank"] = np.nan
        self.assertEqual(scorer.accounting_matches(table[bank], sec)["op"]["share"], 1)
        table.loc[bank, "op"] = 125 / table.loc[bank, "be"]
        self.assertEqual(scorer.accounting_matches(table[bank], sec)["op"]["matched"], 0)
        # Missing operating costs at an ordinary issuer also preclude comparison.
        sec.loc[~bank, "interest"] = 10
        sec.loc[~bank, "sga"] = np.nan
        self.assertEqual(scorer.accounting_matches(table[~bank], sec)["op"]["checkable"], 0)
        sec.loc[~bank, "opinc"] = 160
        self.assertEqual(scorer.accounting_matches(table[~bank], sec)["op"]["share"], 1)
        table.loc[~bank, "op"] = 1e4
        self.assertEqual(scorer.accounting_matches(table[~bank], sec)["op"]["share"], 0)

    def test_discount_and_fabrication(self):
        matches = {k: {"checkable": 500, "share": v} for k, v in scorer.MIN_MATCH.items()}
        self.assertEqual(scorer.broad_credit(matches), 1)
        matches["op"]["share"] = 0.49
        self.assertAlmostEqual(scorer.broad_credit(matches), (2 + 0.96) / 3)
        for reading in matches.values():
            reading["share"] = 0.08
        with self.assertRaises(scorer.Fail):
            scorer.broad_credit(matches)
        weights = {"float_checkable": 500, "float_share": 0.7, "path_share": 0.8, "july_share": 0.8}
        self.assertEqual(scorer.weight_credit(weights), 1)
        self.assertAlmostEqual(scorer.weight_credit(dict(weights, july_share=0.79)), 0.69 / 0.70)
        with self.assertRaises(scorer.Fail):
            scorer.weight_credit(dict(weights, july_share=0.01))
        for slope, intercept, expected in [(0.5, 0.5, 1), (2, 0, 1), (0.49, 0, 0.98),
                                           (4, 0.1, 0.5), (1, -1, 0.5), (-1, 0, 0)]:
            self.assertAlmostEqual(scorer.scale_credit(slope, intercept), expected)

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
