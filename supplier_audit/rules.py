"""Explainable red-flag rules.

Every rule states its判定逻辑 in plain language (`reason`) and the concrete
evidence from the input record, so a buyer can defend the conclusion to a
partner or re-check it against source documents. Rules only fire on data
that is present; missing data is reported separately as a completeness gap
instead of being silently treated as "fine".
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .model import Supplier

# Chinese registry vocabulary that distinguishes making things from reselling.
MANUFACTURING_TERMS = ["生产", "制造", "加工", "研发", "组装"]
TRADING_TERMS = ["贸易", "进出口", "销售", "批发", "商贸", "电子商务"]
FREE_EMAIL_DOMAINS = {"qq.com", "163.com", "126.com", "gmail.com", "hotmail.com", "outlook.com", "yahoo.com"}
RISKY_PAYMENT_TERMS = ["100% upfront", "full prepayment", "western union", "personal account", "全款预付", "个人账户", "微信转账", "支付宝个人"]


@dataclass
class Flag:
    rule_id: str
    severity: str  # critical | high | medium | low | info
    points: int
    title: str
    reason: str
    evidence: str
    question_cn: str | None = None


@dataclass
class Verdict:
    kind: str  # factory_likely | trading_likely | mixed | unknown
    confidence: str  # high | medium | low
    factory_signals: list[str] = field(default_factory=list)
    trading_signals: list[str] = field(default_factory=list)


def _scope_terms(scope: str | None, terms: list[str]) -> list[str]:
    if not scope:
        return []
    return [t for t in terms if t in scope]


def classify(supplier: Supplier) -> Verdict:
    """Factory-vs-trading judgement from converging weak signals.

    No single field proves anything in Chinese supplier research; the
    verdict therefore lists every signal so the reader can weigh them.
    """
    s = supplier
    factory: list[str] = []
    trading: list[str] = []

    mfg = _scope_terms(s.business_scope, MANUFACTURING_TERMS)
    trd = _scope_terms(s.business_scope, TRADING_TERMS)
    if mfg:
        factory.append(f"business scope includes manufacturing terms: {', '.join(mfg)}")
    if trd and not mfg:
        trading.append(f"business scope is trading-only terms: {', '.join(trd)}")
    if s.name_cn and any(t in s.name_cn for t in ("贸易", "商贸", "进出口")):
        trading.append("Chinese company name contains 贸易/商贸/进出口 (trading)")
    if s.name_cn and any(t in s.name_cn for t in ("实业", "制造", "科技")):
        factory.append("Chinese company name contains 实业/制造/科技 (industrial/manufacturing)")
    if s.employees is not None:
        if s.employees >= 100:
            factory.append(f"{s.employees} employees is factory-scale headcount")
        elif s.employees <= 20:
            trading.append(f"only {s.employees} employees — typical trading-office size")
    if s.factory_area_sqm:
        if s.factory_area_sqm >= 3000:
            factory.append(f"factory area {s.factory_area_sqm:,.0f} m²")
        elif s.factory_area_sqm < 500:
            trading.append(f"claimed factory area only {s.factory_area_sqm:,.0f} m²")
    if s.production_equipment:
        factory.append(f"production equipment listed: {', '.join(s.production_equipment[:4])}")
    if s.address_type in ("industrial_park", "factory"):
        factory.append(f"address type: {s.address_type}")
    elif s.address_type in ("office", "residential"):
        trading.append(f"address type: {s.address_type} (no plant at this address)")
    if len(s.product_lines) >= 8:
        trading.append(f"{len(s.product_lines)} product lines — factories rarely span this many categories")
    elif 1 <= len(s.product_lines) <= 3:
        factory.append(f"focused range: {len(s.product_lines)} product line(s)")
    if s.oem_odm:
        factory.append("offers OEM/ODM (needs own production or very tight factory control)")

    if not factory and not trading:
        return Verdict("unknown", "low", factory, trading)
    margin = len(factory) - len(trading)
    if margin >= 2:
        kind = "factory_likely"
    elif margin <= -2:
        kind = "trading_likely"
    else:
        kind = "mixed"
    total = len(factory) + len(trading)
    confidence = "high" if total >= 5 and abs(margin) >= 3 else "medium" if total >= 3 else "low"
    return Verdict(kind, confidence, factory, trading)


def run_rules(s: Supplier) -> list[Flag]:
    flags: list[Flag] = []
    year = date.today().year
    claimed_factory = s.claimed_type in ("factory", "manufacturer")

    # --- Registration & capital -------------------------------------------
    cap = s.registered_capital_cny
    if cap is not None and cap < 100_000:
        flags.append(Flag("capital_tiny", "high", 13, "Very low registered capital",
                          "Registered capital under ¥100k means almost no assets stand behind warranty or refund claims.",
                          f"registered capital ¥{cap:,.0f}",
                          "请问贵司注册资本与实缴资本分别是多少？能否提供营业执照副本核对？"))
    elif cap is not None and cap < 1_000_000:
        flags.append(Flag("capital_low", "medium", 5, "Low registered capital",
                          "Registered capital under ¥1M is thin for a manufacturer taking export orders.",
                          f"registered capital ¥{cap:,.0f}",
                          "请问贵司注册资本与实缴资本分别是多少？"))
    if cap and s.paid_in_capital_cny is not None and s.paid_in_capital_cny < cap * 0.1:
        flags.append(Flag("capital_unpaid", "medium", 5, "Paid-in capital far below registered",
                          "China allows subscribed-but-unpaid capital; <10% paid in means the headline number is mostly paper.",
                          f"paid-in ¥{s.paid_in_capital_cny:,.0f} vs registered ¥{cap:,.0f}",
                          "请提供实缴资本证明或最近一期验资/审计报告。"))

    age = s.company_age
    if age is not None and age < 0:
        flags.append(Flag("future_established", "critical", 19, "Establishment year in the future",
                          "Registry data cannot post-date today; the record is wrong or fabricated.",
                          f"established {s.established_year}, current year {year}",
                          "请提供营业执照，核对成立日期。"))
    elif age is not None and age < 1:
        flags.append(Flag("company_new", "high", 10, "Company under 1 year old",
                          "Brand-new entities are the classic vehicle for deposit fraud and have no delivery track record.",
                          f"established {s.established_year}",
                          "贵司成立时间较短，请提供过往出货记录或客户参考。"))
    elif age is not None and age < 3:
        flags.append(Flag("company_young", "medium", 4, "Company under 3 years old",
                          "Short history means limited evidence of surviving a full order cycle.",
                          f"established {s.established_year} ({age} years)",
                          "请提供近两年的出货或合作客户案例。"))

    # --- Claimed type vs registry evidence --------------------------------
    mfg = _scope_terms(s.business_scope, MANUFACTURING_TERMS)
    trd = _scope_terms(s.business_scope, TRADING_TERMS)
    if claimed_factory and s.business_scope and not mfg:
        flags.append(Flag("scope_no_manufacturing", "high", 11, "Claims factory, scope has no manufacturing",
                          "A real manufacturer's registered scope almost always lists 生产/制造/加工; trading-only scope contradicts the claim.",
                          f"scope terms found: {', '.join(trd) or 'none'}",
                          "贵司经营范围未见生产制造字样，请说明实际生产主体是哪家公司？"))
    if claimed_factory and s.name_cn and any(t in s.name_cn for t in ("贸易", "商贸", "进出口")):
        flags.append(Flag("name_trading", "medium", 5, "Claims factory, name says trading",
                          "贸易/商贸/进出口 in the legal name signals a trading company, whatever the storefront says.",
                          f"Chinese name: {s.name_cn}",
                          "请确认贵司是工厂还是贸易公司？生产工厂的公司全称是什么？"))
    if claimed_factory and s.employees is not None and s.employees < 10:
        flags.append(Flag("factory_tiny_staff", "high", 10, "Claims factory with <10 employees",
                          "Fewer than 10 staff cannot run a production line, QC and export paperwork at once.",
                          f"employees: {s.employees}",
                          "请问工厂员工总数及社保缴纳人数是多少？能否视频看产线？"))
    if claimed_factory and s.address_type in ("office", "residential"):
        flags.append(Flag("factory_office_address", "medium", 5, "Factory claim, office/residential address",
                          "The registered address is not an industrial site; production, if any, happens elsewhere and undisclosed.",
                          f"address type: {s.address_type}",
                          "请提供工厂实际地址，与营业执照地址是否一致？"))
    if claimed_factory and not s.production_equipment:
        flags.append(Flag("factory_no_equipment", "low", 2, "No production equipment recorded",
                          "Factories can usually name their key machines; absence may just be missing data, so this is low severity.",
                          "production_equipment is empty",
                          "请列出主要生产设备清单（型号、数量、购置年份）。"))
    if claimed_factory and s.moq is not None and s.moq < 50:
        flags.append(Flag("factory_tiny_moq", "medium", 4, "Factory claim with retail-level MOQ",
                          "MOQ under 50 units behaves like a reseller clearing stock, not a production run.",
                          f"MOQ: {s.moq}",
                          "贵司最小起订量为何这么低？是现货库存还是按单生产？"))

    # --- Consistency --------------------------------------------------------
    if s.platform_years is not None and age is not None and s.platform_years > age + 1:
        flags.append(Flag("platform_older_than_company", "high", 10, "Platform tenure exceeds company age",
                          "A storefront older than the legal entity usually means a bought/transferred shop or a different company behind it.",
                          f"platform {s.platform_years} yrs vs company age {age} yrs",
                          "店铺年限与公司成立时间对不上，请说明店铺与贵司的关系。"))
    if s.employees and s.factory_area_sqm:
        per_person = s.factory_area_sqm / s.employees
        if per_person > 200:
            flags.append(Flag("area_staff_mismatch", "medium", 4, "Factory area implausible for headcount",
                              ">200 m² per employee suggests the area figure is inflated or borrowed.",
                              f"{s.factory_area_sqm:,.0f} m² / {s.employees} staff = {per_person:,.0f} m²/person",
                              "请提供厂房租赁合同或产权证明核对面积。"))
    if len(s.product_lines) >= 8:
        flags.append(Flag("too_many_categories", "medium", 5, "Very broad product range",
                          "8+ unrelated categories is a catalogue-aggregator pattern; quality control across all of them is unlikely.",
                          f"{len(s.product_lines)} product lines",
                          "哪些产品是贵司自产，哪些是外采？请逐项标注。"))
    if s.business_scope and len(s.business_scope) > 400:
        flags.append(Flag("scope_kitchen_sink", "low", 2, "Kitchen-sink business scope",
                          "Extremely long registered scope often marks a shell or general-purpose trader.",
                          f"scope length {len(s.business_scope)} chars", None))

    # --- Certifications -----------------------------------------------------
    for cert in s.certifications:
        if cert.expiry_year is not None and cert.expiry_year < year:
            flags.append(Flag("cert_expired", "high", 8, f"Expired certification: {cert.name}",
                              "An expired certificate provides no current compliance cover.",
                              f"{cert.name} expired {cert.expiry_year}",
                              f"贵司{cert.name}证书已过期，请提供最新有效证书。"))
        elif not cert.number or not cert.issuer:
            flags.append(Flag("cert_unverifiable", "medium", 5, f"Unverifiable certification: {cert.name}",
                              "Without certificate number and issuing body, the claim cannot be checked in any registry.",
                              f"{cert.name}: issuer={cert.issuer or '—'}, number={cert.number or '—'}",
                              f"请提供{cert.name}证书编号与发证机构，以便核验。"))

    # --- Contact & payment --------------------------------------------------
    if s.contact_email and "@" in s.contact_email:
        domain = s.contact_email.rsplit("@", 1)[-1].lower()
        if domain in FREE_EMAIL_DOMAINS:
            flags.append(Flag("free_email", "medium", 5, "Free-mail contact address",
                              "Serious exporters use a company domain; free mailboxes are disposable and untraceable.",
                              s.contact_email,
                              "请提供公司域名邮箱及官网，以便核对主体一致性。"))
    if not s.website:
        flags.append(Flag("no_website", "low", 2, "No company website recorded",
                          "Absence is common for small factories but removes one cross-check channel.",
                          "website is empty", None))
    if s.payment_terms:
        lowered = s.payment_terms.lower()
        hits = [t for t in RISKY_PAYMENT_TERMS if t in lowered]
        if hits:
            flags.append(Flag("risky_payment", "critical", 16, "High-risk payment terms",
                              "Full prepayment / personal-account / wire-service demands remove every buyer protection.",
                              f"payment terms mention: {', '.join(hits)}",
                              "付款是否可走对公账户并分阶段（订金+验货后尾款）？请提供对公账户信息。"))
    if s.address_type == "residential":
        flags.append(Flag("residential_address", "medium", 5, "Residential registered address",
                          "A home address as the legal seat fits a one-person operation, not an exporter of record.",
                          s.address or "address type: residential",
                          "请说明实际办公与生产地址。"))

    # --- Data gaps ------------------------------------------------------------
    completeness = s.completeness()
    if completeness < 0.6:
        flags.append(Flag("data_sparse", "info", 0, "Sparse input data",
                          "Under 60% of key fields recorded; the score understates risk until registry data is filled in.",
                          f"completeness {completeness:.0%}", None))

    order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
    return sorted(flags, key=lambda f: (order[f.severity], -f.points))


def risk_score(flags: list[Flag]) -> int:
    return min(100, sum(f.points for f in flags))


def risk_grade(score: int) -> str:
    if score >= 60:
        return "Critical"
    if score >= 35:
        return "High"
    if score >= 15:
        return "Moderate"
    return "Low"
