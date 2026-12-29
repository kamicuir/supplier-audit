"""English Markdown audit report + Chinese supplier question list."""
from __future__ import annotations

from .model import Supplier
from .rules import Flag, Verdict, risk_grade, risk_score

STANDARD_QUESTIONS_CN = [
    "请提供营业执照副本（加盖公章），核对公司全称、统一社会信用代码、成立日期与经营范围。",
    "收款对公账户户名是否与营业执照公司全称完全一致？",
    "能否安排视频验厂：从厂门口招牌开始，连续拍摄产线、仓库与办公区？",
    "请提供近 12 个月的出货记录或提单样本（可隐去客户信息）。",
    "样品费与运费如何计算？样品与大货一致性如何保证？",
    "质检流程是什么？出货前能否接受第三方验货（如 SGS/TÜV）？",
    "交期从收到订金起算多少天？延期如何处理？",
    "产品出现质量问题时，退换或赔偿政策是什么？",
]


def question_list(flags: list[Flag]) -> list[str]:
    """Flag-specific questions first, then the standard set, de-duplicated."""
    seen: list[str] = []
    for flag in flags:
        if flag.question_cn and flag.question_cn not in seen:
            seen.append(flag.question_cn)
    for q in STANDARD_QUESTIONS_CN:
        if q not in seen:
            seen.append(q)
    return seen


def render_report(s: Supplier, verdict: Verdict, flags: list[Flag]) -> str:
    score = risk_score(flags)
    grade = risk_grade(score)
    lines: list[str] = []
    lines.append(f"# Supplier Audit — {s.company_name}")
    lines.append("")
    if s.illustrative:
        lines.append("> **Illustrative example data** — fictional company, for demonstrating the report format.")
        lines.append("")
    if s.name_cn:
        lines.append(f"- Chinese legal name: {s.name_cn}")
    lines.append(f"- Claimed type: {s.claimed_type or 'not stated'}")
    lines.append(f"- **Assessment: {verdict.kind.replace('_', ' ')}** (confidence: {verdict.confidence})")
    lines.append(f"- **Red-flag score: {score}/100 — {grade} risk** (higher = more red flags)")
    lines.append(f"- Data completeness: {s.completeness():.0%} of key fields recorded")
    lines.append("")

    lines.append("## Factory vs trading company")
    lines.append("")
    if verdict.factory_signals:
        lines.append("Factory signals:")
        lines += [f"- {sig}" for sig in verdict.factory_signals]
    if verdict.trading_signals:
        lines.append("")
        lines.append("Trading-company signals:")
        lines += [f"- {sig}" for sig in verdict.trading_signals]
    if not verdict.factory_signals and not verdict.trading_signals:
        lines.append("Not enough recorded data to judge. Fill in registry scope, headcount and address type first.")
    lines.append("")

    lines.append("## Red flags")
    lines.append("")
    if not flags:
        lines.append("No red flags triggered on the recorded data. That is not a guarantee — verify documents before paying.")
    else:
        lines.append("| Severity | Flag | Why it matters | Evidence |")
        lines.append("|---|---|---|---|")
        for f in flags:
            lines.append(f"| {f.severity} | {f.title} | {f.reason} | {f.evidence} |")
    lines.append("")

    lines.append("## Questions to send the supplier （中文）")
    lines.append("")
    lines.append("Copy-paste ready; answers (or evasions) are themselves audit evidence.")
    lines.append("")
    for i, q in enumerate(question_list(flags), 1):
        lines.append(f"{i}. {q}")
    lines.append("")

    lines.append("## Disclaimer")
    lines.append("")
    lines.append(
        "This report is an automated screening of the data recorded in the input file. "
        "It is not legal advice, not a credit report, and not a substitute for document "
        "verification, factory inspection, or escrow-protected payment. The tool does not "
        "handle goods or funds and does not scrape any marketplace."
    )
    lines.append("")
    return "\n".join(lines)
