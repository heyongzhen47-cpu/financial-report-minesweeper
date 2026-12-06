import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.evaluate_rules import RULES, evaluate, score


ROOT = Path(__file__).resolve().parents[1]


def rows(year, **values):
    return [{"end_date": f"{year - i}1231", **dict(zip(values, row))}
            for i, row in enumerate(zip(*values.values()))]


class RulesTest(unittest.TestCase):
    def test_documented_coverage(self):
        reference = ROOT / "skill/references/checklist-rules.md"
        self.assertEqual(tuple(re.findall(r"^### Rule (\d\.\d) ", reference.read_text(encoding="utf-8"), re.M)), RULES)
        self.assertEqual(len(RULES), 32)

    def test_missing_data_does_not_get_low_risk(self):
        result = evaluate({}, 2024)
        self.assertEqual(result["scoring"]["evaluated"], 0)
        self.assertIsNone(result["scoring"]["risk_level"])
        self.assertIsNone(result["scoring"]["observed_score_band"])

    def test_audit_target_year_and_deadline(self):
        data = {"audit": rows(2025, audit_result=["保留意见", "标准无保留意见"],
                              ann_date=["20260401", "20250430"])}
        result = evaluate(data, 2024)
        self.assertEqual(result["rules"]["0.1"]["status"], "PASS")
        self.assertEqual(result["rules"]["0.2"]["status"], "PASS")
        data["audit"][1]["ann_date"] = "20250501"
        self.assertEqual(evaluate(data, 2024)["scoring"]["risk_level"], "直接排除")
        data["audit"][1]["ann_date"] = "20250431"
        self.assertEqual(evaluate(data, 2024)["rules"]["0.2"]["status"], "SKIP")
        data["audit"][1]["audit_result"] = "带强调事项段的无保留意见"
        self.assertEqual(evaluate(data, 2024)["rules"]["0.1"]["status"], "FAIL")

    def test_cash_streak_does_not_bridge_year_gap(self):
        data = {"cashflow": rows(2024, n_cashflow_act=[-1, -2, 4, -3, 3])}
        self.assertEqual(evaluate(data, 2024)["rules"]["2.2"]["status"], "WARN")
        data["cashflow"][2]["n_cashflow_act"] = -3
        self.assertEqual(evaluate(data, 2024)["rules"]["2.2"]["status"], "FAIL")
        del data["cashflow"][1]
        self.assertEqual(evaluate(data, 2024)["rules"]["2.2"]["status"], "SKIP")

    def test_cash_profit_denominator(self):
        data = {"cashflow": rows(2024, n_cashflow_act=[5, 6, 7, 10, 11]),
                "income": rows(2024, n_income_attr_p=[10] * 5)}
        self.assertEqual(evaluate(data, 2024)["rules"]["4.1"]["status"], "FAIL")
        data["income"][1]["n_income_attr_p"] = 0
        self.assertEqual(evaluate(data, 2024)["rules"]["4.1"]["status"], "SKIP")

    def test_inventory_strict_boundaries_and_conflict(self):
        data = {"indicators": rows(2024, inv_turn=[8, 10], grossprofit_margin=[34, 30])}
        self.assertEqual(evaluate(data, 2024)["rules"]["3.2"]["status"], "WARN")
        data["indicators"][0]["inv_turn"] = 7.99
        self.assertEqual(evaluate(data, 2024)["scoring"]["observed_points"], 15)
        data["indicators"].append(dict(data["indicators"][0], inv_turn=9))
        self.assertEqual(evaluate(data, 2024)["rules"]["3.2"]["status"], "SKIP")

    def test_investment_inflow_is_not_an_outflow(self):
        data = {"cashflow": rows(2024, n_cashflow_act=[100] * 5, n_cashflow_inv_act=[120] * 5)}
        self.assertEqual(evaluate(data, 2024)["rules"]["2.1"]["status"], "PASS")
        for row in data["cashflow"][:4]:
            row["n_cashflow_inv_act"] = -120
        self.assertEqual(evaluate(data, 2024)["rules"]["2.1"]["status"], "FAIL")

    def test_all_combo_points_and_veto(self):
        statuses = dict.fromkeys(RULES, "PASS")
        for rule in ("3.2", "2.3", "4.1", "1.2", "3.1"):
            statuses[rule] = "FAIL"
        self.assertEqual(score(statuses)["base_points"], 28)
        self.assertEqual(score(statuses)["observed_points"], 52)
        self.assertEqual(score(statuses)["risk_level"], "极高风险")
        statuses["0.2"] = "FAIL"
        self.assertEqual(score(statuses)["risk_level"], "直接排除")
        with self.assertRaises(ValueError):
            score({"0.1": "PASS"})

    def test_cli_with_cited_review(self):
        with tempfile.TemporaryDirectory() as folder:
            raw, reviews, output = [Path(folder) / name for name in ("raw.json", "notes.json", "out.json")]
            raw.write_text("{}", encoding="utf-8-sig")
            reviews.write_text(json.dumps({"5.9": {"status": "WARN", "source": "Synthetic report p. 5"}}))
            cmd = [sys.executable, str(ROOT / "scripts/evaluate_rules.py"), str(raw),
                   "--year", "2024", "--output", str(output), "--reviews", str(reviews)]
            subprocess.run(cmd, check=True, capture_output=True)
            result = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(result["scoring"]["observed_points"], 1)
            self.assertEqual(result["rules"]["5.9"]["evidence"]["source"], "Synthetic report p. 5")
            reviews.write_text(json.dumps({"5.9": {"status": "WARN", "source": " "}}))
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)

