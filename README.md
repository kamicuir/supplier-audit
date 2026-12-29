# supplier-audit

**Is that "factory" on 1688 / Alibaba actually a factory?** `supplier-audit` is a
zero-dependency Python CLI that screens a Chinese supplier record for red flags
and explains every judgement: factory-vs-trading-company assessment, a 0–100
red-flag score, an English Markdown report (print it to PDF for your files),
and a copy-paste-ready list of verification questions in Chinese to send the
supplier.

It does **not** scrape any marketplace. You record what you found in public
sources (storefront, business registry, documents the supplier sent you) into a
JSON file; the tool reasons over that record with transparent, auditable rules —
the same checks experienced sourcing agents run by hand:

- Registered scope （经营范围） with no 生产/制造/加工 while claiming to be a factory
- Legal name containing 贸易/商贸/进出口 (trading) behind a "manufacturer" storefront
- Platform tenure older than the legal entity (bought/transferred shop)
- Subscribed-but-unpaid registered capital (headline number is paper)
- Certifications with no number/issuer, or expired
- Retail-level MOQ, free-mail contact, residential registered address,
  8+ unrelated product categories, full-prepayment-to-personal-account terms…

## Quick start

```bash
pip install .            # or just run from the repo: python -m supplier_audit
supplier-audit init > supplier.json     # blank template — fill in what you found
supplier-audit audit supplier.json      # Markdown report to stdout
supplier-audit audit supplier.json --out report.md
supplier-audit audit supplier.json --json
supplier-audit questions supplier.json  # Chinese question list only
```

Exit codes: `0` Low/Moderate risk, `1` High/Critical, `2` input error — usable
as a gate in a sourcing pipeline.

## Example

Three illustrative records ship in [`examples/`](examples/) (fictional
companies, clearly labelled):

```bash
$ supplier-audit audit examples/trading-claiming-factory.json
# Supplier Audit — Guangzhou GlobalMart Trading Co., Ltd. (illustrative)
- Claimed type: factory
- **Assessment: trading likely** (confidence: high)
- **Red-flag score: 64/100 — Critical risk**
...
| high | Claims factory, scope has no manufacturing | A real manufacturer's
registered scope almost always lists 生产/制造/加工 … | scope terms: 进出口， 销售， 电子商务 |
| high | Platform tenure exceeds company age | … | platform 8.0 yrs vs company age 3 yrs |
```

The clean-factory example scores `0/100 Low`; the deposit-fraud-pattern
example scores `100/100 Critical` with 15 flags.

## Input format

Only `company_name` is required; every other field you add sharpens the audit
(the report shows a data-completeness percentage so sparse records can't look
"clean" by omission). Key fields: `name_cn`, `claimed_type`,
`registered_capital_cny`, `paid_in_capital_cny`, `established_year`,
`business_scope` (Chinese registry text, string or list), `address_type`
(`industrial_park|factory|office|residential`), `platform_years`, `employees`,
`factory_area_sqm`, `certifications` (name/issuer/number/expiry_year),
`product_lines`, `production_equipment`, `contact_email`, `website`,
`payment_terms`, `moq`, `oem_odm`. Run `supplier-audit init` for the template.

## How scoring works

Each rule has a severity and point value; the score is the capped sum. Every
flag in the report states **why it matters** and the **evidence** from your
record, and most flags generate a targeted Chinese question (e.g. scope
mismatch → 「贵司经营范围未见生产制造字样，请说明实际生产主体是哪家公司？」).
Missing data never counts as a pass — it lowers completeness and is flagged.

## Disclaimer

Automated screening of data *you* recorded. Not legal advice, not a credit
report, not a substitute for document verification, factory inspection, or
escrow-protected payment. This project does not handle goods or funds and does
not scrape 1688, Alibaba, or any other platform.

## License

MIT
