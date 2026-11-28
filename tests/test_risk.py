"""CBAM Risk Scanner: fixed rules, transparent score."""

from pathlib import Path

from cbam.extract import extract_pdf
from cbam.risk import scan

FIX = Path(__file__).resolve().parent / "fixtures"
DEMO = Path(__file__).resolve().parent.parent / "demo"


def line(**kw):
    base = {"description": "HEB-Träger 200", "cn": "7216 33 10", "net_mass_kg": 18400.0, "origin": "TR",
            "date": "2026-02-12", "supplier": "Anadolu A.Ş.", "invoice": "EXP-1", "file": "a.pdf", "doc_type": "invoice",
            "buyer": "Gruber GmbH", "supplier_country": "TR", "ship_from": None, "incoterm": "DAP Klagenfurt"}
    return {**base, **kw}


def codes(report, i=0):
    return [f["code"] for f in report["documents"][i]["findings"]]


def test_clean_invoice_scores_low():
    r = scan([line()])
    d = r["documents"][0]
    assert d["level"] == "low" and d["score"] < 25
    assert codes(r) == ["third_country_cbam"]  # information only, 0 points


def test_turkish_seller_german_origin_asks_for_proof_of_origin():
    r = scan([line(origin="DE")])
    assert "exempt_origin_foreign_seller" in codes(r) and "third_country_cbam" not in codes(r)


def test_swiss_trader_with_chinese_steel_is_flagged():
    r = scan([line(origin="CN", supplier_country="CH")])
    assert "cbam_origin_european_seller" in codes(r)


def test_missing_weight_origin_and_code_score_high():
    r = scan([line(net_mass_kg=None, origin=None),
              line(description="Schrauben M10 verzinkt, Stahl", cn=None, net_mass_kg=3000.0)])
    c = codes(r)
    assert {"cbam_no_mass", "cbam_no_origin", "no_cn_cbam_likely"} <= set(c)
    assert r["documents"][0]["level"] == "high" and r["documents"][0]["score"] == 90
    assert r["documents"][0]["quality"]["net_mass_kg"] == "partial" and r["documents"][0]["quality"]["cn"] == "partial"


def test_code_that_contradicts_description():
    # 8302 (fittings, not CBAM) for something described as steel bolts
    assert "code_vs_description" in codes(scan([line(description="Sechskantschrauben M16 Stahl", cn="8302 41 00")]))


def test_ddp_duplicates_and_threshold():
    r = scan([line(incoterm="DDP Graz"), line(file="b.pdf")], total_t=53.0)
    assert "ddp_declarant" in codes(r) or "ddp_declarant" in codes(r, 1)
    assert all("duplicate_invoice" in codes(r, i) for i in range(2))  # same invoice number in two files
    assert r["overall"][0]["code"] == "over_threshold"
    assert scan([line()], total_t=41.0, planned_total_t=53.0)["overall"][0]["code"] == "order_crosses"


def test_real_invoices_end_to_end():
    demo = scan([l for p in sorted(DEMO.glob("*.pdf")) for l in extract_pdf(p)], total_t=41.0, planned_total_t=53.0)
    assert all(d["level"] == "low" for d in demo["documents"])  # complete demo invoices
    swiss = scan(extract_pdf(FIX / "invoice_swiss_trader_mixed_origins.pdf"))["documents"][0]
    assert {f["code"] for f in swiss["findings"]} >= {"cbam_origin_european_seller"}
    assert swiss["quality"]["incoterm"] == "missing"


def test_every_finding_code_has_a_text_in_the_ui():
    import re
    root = Path(__file__).resolve().parent.parent
    risk_src = (root / "cbam" / "risk.py").read_text(encoding="utf-8")
    app_src = (root / "app.py").read_text(encoding="utf-8")
    codes_ = set(re.findall(r'add\("([a-z_]+)"', risk_src)) | set(re.findall(r'"code": "([a-z_]+)"', risk_src))
    assert codes_ and all(f'"{c}": lambda' in app_src for c in codes_), sorted(c for c in codes_ if f'"{c}": lambda' not in app_src)
