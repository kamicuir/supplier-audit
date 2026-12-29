"""supplier-audit CLI.

Usage:
    supplier-audit audit supplier.json [--out report.md] [--json]
    supplier-audit questions supplier.json
    supplier-audit init > supplier.json

Exit codes: 0 = Low/Moderate risk, 1 = High/Critical risk, 2 = input error.
The exit code makes the tool usable as a CI / pipeline gate.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict

from .model import parse_supplier
from .report import question_list, render_report
from .rules import classify, risk_grade, risk_score, run_rules

TEMPLATE = {
    "company_name": "Example Co., Ltd.",
    "name_cn": "示例有限公司",
    "claimed_type": "factory",
    "registered_capital_cny": 5000000,
    "paid_in_capital_cny": 5000000,
    "established_year": 2015,
    "business_scope": "生产、销售：…；货物进出口",
    "address": "…工业园…号",
    "address_type": "industrial_park",
    "platform": "1688",
    "platform_years": 6,
    "employees": 120,
    "factory_area_sqm": 8000,
    "certifications": [{"name": "ISO 9001", "issuer": "…", "number": "…", "expiry_year": 2028}],
    "product_lines": ["…"],
    "production_equipment": ["…"],
    "contact_email": "sales@example.com",
    "website": "https://example.com",
    "payment_terms": "30% deposit, 70% before shipment, company account",
    "moq": 500,
    "oem_odm": True,
    "qc_process": True,
}


def _load(path: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return parse_supplier(json.load(fh))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: cannot read supplier record: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="supplier-audit", description="Red-flag audit for Chinese suppliers.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_audit = sub.add_parser("audit", help="audit one supplier JSON record")
    p_audit.add_argument("input")
    p_audit.add_argument("--out", help="write Markdown report to this file instead of stdout")
    p_audit.add_argument("--json", action="store_true", help="emit machine-readable JSON")

    p_q = sub.add_parser("questions", help="print the Chinese question list only")
    p_q.add_argument("input")

    sub.add_parser("init", help="print a blank input template")

    args = parser.parse_args(argv)

    if args.command == "init":
        print(json.dumps(TEMPLATE, ensure_ascii=False, indent=2))
        return 0

    supplier = _load(args.input)
    verdict = classify(supplier)
    flags = run_rules(supplier)
    score = risk_score(flags)

    if args.command == "questions":
        for i, q in enumerate(question_list(flags), 1):
            print(f"{i}. {q}")
        return 0

    if args.json:
        payload = {
            "company_name": supplier.company_name,
            "assessment": verdict.kind,
            "confidence": verdict.confidence,
            "factory_signals": verdict.factory_signals,
            "trading_signals": verdict.trading_signals,
            "risk_score": score,
            "risk_grade": risk_grade(score),
            "completeness": round(supplier.completeness(), 2),
            "flags": [asdict(f) for f in flags],
            "questions_cn": question_list(flags),
        }
        text = json.dumps(payload, ensure_ascii=False, indent=2)
    else:
        text = render_report(supplier, verdict, flags)

    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"report written to {args.out} (score {score}/100, {risk_grade(score)})")
    else:
        print(text)
    return 1 if score >= 35 else 0


if __name__ == "__main__":
    raise SystemExit(main())
