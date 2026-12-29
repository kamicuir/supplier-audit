import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from supplier_audit.model import parse_supplier
from supplier_audit.report import question_list, render_report
from supplier_audit.rules import classify, risk_grade, risk_score, run_rules

ROOT = os.path.join(os.path.dirname(__file__), "..")


def load_example(name):
    with open(os.path.join(ROOT, "examples", name), encoding="utf-8") as fh:
        return parse_supplier(json.load(fh))


def flag_ids(supplier):
    return {f.rule_id for f in run_rules(supplier)}


class TestExamples(unittest.TestCase):
    def test_factory_is_clean(self):
        s = load_example("factory.json")
        self.assertEqual(classify(s).kind, "factory_likely")
        self.assertLess(risk_score(run_rules(s)), 15)
        self.assertEqual(risk_grade(risk_score(run_rules(s))), "Low")

    def test_trading_claiming_factory(self):
        s = load_example("trading-claiming-factory.json")
        self.assertEqual(classify(s).kind, "trading_likely")
        ids = flag_ids(s)
        self.assertIn("scope_no_manufacturing", ids)
        self.assertIn("name_trading", ids)
        self.assertIn("platform_older_than_company", ids)
        self.assertIn("cert_unverifiable", ids)
        self.assertIn("too_many_categories", ids)
        self.assertGreaterEqual(risk_score(run_rules(s)), 35)

    def test_high_risk(self):
        s = load_example("high-risk.json")
        ids = flag_ids(s)
        self.assertIn("capital_tiny", ids)
        self.assertIn("risky_payment", ids)
        self.assertIn("cert_expired", ids)
        self.assertIn("residential_address", ids)
        self.assertGreaterEqual(risk_score(run_rules(s)), 60)
        self.assertEqual(risk_grade(risk_score(run_rules(s))), "Critical")


class TestRules(unittest.TestCase):
    def base(self, **kw):
        data = {"company_name": "Test Co."}
        data.update(kw)
        return parse_supplier(data)

    def test_missing_name_rejected(self):
        with self.assertRaises(ValueError):
            parse_supplier({})

    def test_sparse_data_flagged_not_scored(self):
        s = self.base()
        flags = run_rules(s)
        self.assertIn("data_sparse", {f.rule_id for f in flags})
        self.assertEqual(classify(s).kind, "unknown")

    def test_future_year(self):
        self.assertIn("future_established", flag_ids(self.base(established_year=2999)))

    def test_paid_in_gap(self):
        s = self.base(registered_capital_cny=10_000_000, paid_in_capital_cny=100_000)
        self.assertIn("capital_unpaid", flag_ids(s))

    def test_scope_list_input(self):
        s = self.base(business_scope=["生产：玩具", "销售：玩具"], claimed_type="factory")
        self.assertNotIn("scope_no_manufacturing", flag_ids(s))

    def test_area_mismatch(self):
        s = self.base(employees=10, factory_area_sqm=5000)
        self.assertIn("area_staff_mismatch", flag_ids(s))

    def test_questions_dedup_and_chinese(self):
        s = load_example("high-risk.json")
        qs = question_list(run_rules(s))
        self.assertEqual(len(qs), len(set(qs)))
        self.assertTrue(any("对公账户" in q for q in qs))
        self.assertTrue(any("营业执照" in q for q in qs))

    def test_report_contents(self):
        s = load_example("trading-claiming-factory.json")
        report = render_report(s, classify(s), run_rules(s))
        self.assertIn("Illustrative example data", report)
        self.assertIn("Red flags", report)
        self.assertIn("not legal advice", report)
        self.assertIn("中文", report)


class TestCli(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "supplier_audit", *args],
            cwd=ROOT, capture_output=True, text=True,
        )

    def test_audit_exit_codes(self):
        self.assertEqual(self.run_cli("audit", "examples/factory.json").returncode, 0)
        self.assertEqual(self.run_cli("audit", "examples/high-risk.json").returncode, 1)
        self.assertEqual(self.run_cli("audit", "examples/nope.json").returncode, 2)

    def test_audit_json(self):
        out = self.run_cli("audit", "examples/factory.json", "--json")
        payload = json.loads(out.stdout)
        self.assertEqual(payload["assessment"], "factory_likely")
        self.assertIn("questions_cn", payload)

    def test_init_template(self):
        out = self.run_cli("init")
        self.assertIn("company_name", json.loads(out.stdout))


if __name__ == "__main__":
    unittest.main()
