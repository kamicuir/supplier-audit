"""Input model for supplier-audit.

The input is a structured JSON record that a human fills in from public
sources (1688 / Alibaba / Made-in-China storefronts, business-registry
lookups, supplier-provided documents). This tool never scrapes anything;
it only reasons over what you recorded.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# Fields that materially affect an audit. Used for the completeness score.
KEY_FIELDS = [
    "company_name",
    "registered_capital_cny",
    "established_year",
    "business_scope",
    "address",
    "platform_years",
    "employees",
    "certifications",
    "product_lines",
    "claimed_type",
]


@dataclass
class Certification:
    name: str
    issuer: str | None = None
    number: str | None = None
    expiry_year: int | None = None


@dataclass
class Supplier:
    company_name: str
    name_cn: str | None = None
    claimed_type: str | None = None  # "factory" | "trading" | "manufacturer"
    registered_capital_cny: float | None = None
    paid_in_capital_cny: float | None = None
    established_year: int | None = None
    business_scope: str | None = None
    address: str | None = None
    address_type: str | None = None  # industrial_park|factory|office|residential|unknown
    platform: str | None = None
    platform_years: float | None = None
    employees: int | None = None
    factory_area_sqm: float | None = None
    certifications: list[Certification] = field(default_factory=list)
    product_lines: list[str] = field(default_factory=list)
    production_equipment: list[str] = field(default_factory=list)
    contact_email: str | None = None
    website: str | None = None
    payment_terms: str | None = None
    moq: int | None = None
    oem_odm: bool | None = None
    qc_process: bool | None = None
    illustrative: bool = False
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def company_age(self) -> int | None:
        from datetime import date

        if self.established_year is None:
            return None
        return date.today().year - self.established_year

    def completeness(self) -> float:
        """Share of KEY_FIELDS that are present (0..1)."""
        present = 0
        for name in KEY_FIELDS:
            value = self.raw.get(name)
            if value not in (None, "", [], {}):
                present += 1
        return present / len(KEY_FIELDS)


def parse_supplier(data: dict[str, Any]) -> Supplier:
    if not isinstance(data, dict):
        raise ValueError("input must be a JSON object")
    name = data.get("company_name")
    if not name or not isinstance(name, str):
        raise ValueError("field 'company_name' (string) is required")

    scope = data.get("business_scope")
    if isinstance(scope, list):
        scope = "；".join(str(s) for s in scope)

    certs = []
    for c in data.get("certifications") or []:
        if isinstance(c, str):
            certs.append(Certification(name=c))
        elif isinstance(c, dict) and c.get("name"):
            certs.append(
                Certification(
                    name=str(c["name"]),
                    issuer=c.get("issuer"),
                    number=c.get("number"),
                    expiry_year=c.get("expiry_year"),
                )
            )

    def num(key: str) -> float | None:
        v = data.get(key)
        return float(v) if isinstance(v, (int, float)) else None

    return Supplier(
        company_name=name,
        name_cn=data.get("name_cn"),
        claimed_type=(str(data["claimed_type"]).lower() if data.get("claimed_type") else None),
        registered_capital_cny=num("registered_capital_cny"),
        paid_in_capital_cny=num("paid_in_capital_cny"),
        established_year=int(data["established_year"]) if isinstance(data.get("established_year"), int) else None,
        business_scope=scope,
        address=data.get("address"),
        address_type=(str(data["address_type"]).lower() if data.get("address_type") else None),
        platform=data.get("platform"),
        platform_years=num("platform_years"),
        employees=int(data["employees"]) if isinstance(data.get("employees"), int) else None,
        factory_area_sqm=num("factory_area_sqm"),
        certifications=certs,
        product_lines=[str(p) for p in data.get("product_lines") or []],
        production_equipment=[str(p) for p in data.get("production_equipment") or []],
        contact_email=data.get("contact_email"),
        website=data.get("website"),
        payment_terms=data.get("payment_terms"),
        moq=int(data["moq"]) if isinstance(data.get("moq"), int) else None,
        oem_odm=data.get("oem_odm") if isinstance(data.get("oem_odm"), bool) else None,
        qc_process=data.get("qc_process") if isinstance(data.get("qc_process"), bool) else None,
        illustrative=bool(data.get("illustrative")),
        raw=data,
    )
