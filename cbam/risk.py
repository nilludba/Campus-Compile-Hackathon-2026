"""CBAM Risk Scanner: plausibility and data-quality check per invoice, before anything is declared.

Deterministic rules only - every finding has a fixed weight, the score is their sum (max 100), so a
user (or the jury) can see exactly why an invoice is "hoch". The UI turns the codes into text.

What is checked follows the CBAM rules the rest of the app uses: Annex I goods (cbam.annex), origin
counts and not the seller's seat (Art. 2 and Annex III Reg. 2023/956), the 50 t threshold (Art. 2a),
whoever lodges the customs declaration is the one who needs the authorisation (Art. 5).
"""

from collections import defaultdict

from cbam.annex import EU_MEMBER_STATES, check_annex_i, origin_exemption

WEIGHT = {"high": 30, "medium": 15, "low": 5, "info": 0}
LEVELS = [(25, "low"), (60, "medium"), (101, "high")]  # score < 25 niedrig, < 60 mittel, else hoch
QUALITY_FIELDS = ["supplier", "buyer", "supplier_country", "origin", "ship_from", "cn", "net_mass_kg", "incoterm", "date"]
EUROPE = EU_MEMBER_STATES | {"EU", "MC", "CH", "NO", "IS", "LI"}


def _verdict(cn):
    try:
        return check_annex_i(cn)["cbam"] if cn else None
    except (ValueError, TypeError):
        return None


def _suggests_cbam(description):
    try:
        from cbam.suggest import suggest_cn
        s = suggest_cn(description or "")
    except Exception:  # suggestions are a hint only
        return False
    return bool(s and s[0].get("cbam") and s[0].get("confidence") in ("high", "hoch", "medium", "mittel"))


def _present(v):
    return v is not None and str(v).strip() not in ("", "nan", "None")


def _quality(lines):
    """Per field: 'ok' (all lines), 'partial' (some), 'missing' (none)."""
    out = {}
    for f in QUALITY_FIELDS:
        n = sum(_present(l.get(f)) for l in lines)
        out[f] = "ok" if n == len(lines) else "partial" if n else "missing"
    return out


def _doc_findings(lines):
    f = []
    add = lambda code, sev, **kw: f.append({"code": code, "severity": sev, "points": WEIGHT[sev], **kw})
    first = lines[0]
    seller = first.get("supplier_country")
    ship = first.get("ship_from")
    inco = str(first.get("incoterm") or "")
    annex = [l for l in lines if _verdict(l.get("cn"))]
    no_cn = [l for l in lines if not _present(l.get("cn"))]
    hidden = [l for l in no_cn if _suggests_cbam(l.get("description"))]
    if hidden:
        add("no_cn_cbam_likely", "high", n=len(hidden), item=hidden[0].get("description"))
    elif no_cn:
        add("no_cn", "medium", n=len(no_cn))
    odd = [l for l in lines if _present(l.get("cn")) and _verdict(l.get("cn")) is False and _suggests_cbam(l.get("description"))]
    if odd:
        add("code_vs_description", "medium", item=odd[0].get("description"), cn=odd[0].get("cn"))
    no_mass = [l for l in annex if not _present(l.get("net_mass_kg"))]
    if no_mass:
        add("cbam_no_mass", "high", n=len(no_mass), item=no_mass[0].get("description"))
    no_origin = [l for l in annex if not _present(l.get("origin"))]
    if no_origin:
        add("cbam_no_origin", "high", n=len(no_origin), item=no_origin[0].get("description"))
    origins = {l.get("origin") for l in annex if _present(l.get("origin"))}
    if seller:
        for o in sorted(origins):
            if o == seller:
                continue
            item = next(l.get("description") for l in annex if l.get("origin") == o)
            if origin_exemption(o) and seller not in EUROPE:  # e.g. Turkish seller, origin Germany
                add("exempt_origin_foreign_seller", "medium", seller=seller, origin=o, item=item)
            elif not origin_exemption(o) and seller in EUROPE:  # e.g. Swiss trader, Chinese steel
                add("cbam_origin_european_seller", "medium", seller=seller, origin=o, item=item)
            else:
                add("seller_origin_differs", "low", seller=seller, origin=o, item=item)
    if ship and origins and ship not in origins and ship != seller:
        add("ship_from_differs", "low", ship=ship, origin=", ".join(sorted(origins)))
    if inco.upper().startswith("DDP") and annex:
        add("ddp_declarant", "medium", incoterm=inco)
    if not inco and annex:
        add("no_incoterm", "low")
    if not _present(first.get("date")):
        add("no_date", "low")
    if not _present(first.get("buyer")):
        add("no_buyer", "low")
    if not _present(first.get("supplier")):
        add("no_supplier", "low")
    real = [l for l in annex if not origin_exemption(l.get("origin"))]
    real_t = round(sum(l.get("net_mass_kg") or 0 for l in real) / 1000, 1)
    if real_t > 0 and seller and seller not in EUROPE:
        add("third_country_cbam", "info", seller=seller, t=real_t)
    if annex and not real and origins:
        add("all_exempt", "info")
    return f


def scan(lines, total_t=None, planned_total_t=None, threshold_t=50.0):
    """lines: invoice lines incl. header fields (see cbam.extract). Returns
    {"documents": [{"file", "invoice", "supplier", "score", "level", "findings", "quality", "lines"}],
     "overall": [findings that concern the whole year]} - documents sorted by score, worst first."""
    docs = defaultdict(list)
    for l in lines:
        docs[l.get("file") or l.get("invoice") or "?"].append(l)
    invoice_files = defaultdict(set)
    for key, ls in docs.items():
        if _present(ls[0].get("invoice")) and ls[0].get("invoice") != key:
            invoice_files[str(ls[0]["invoice"]).strip()].add(key)
    out = []
    for key, ls in docs.items():
        findings = _doc_findings(ls)
        inv = str(ls[0].get("invoice") or "").strip()
        if inv and len(invoice_files.get(inv, ())) > 1:  # same invoice uploaded twice -> tonnes counted twice
            findings.append({"code": "duplicate_invoice", "severity": "medium", "points": WEIGHT["medium"], "invoice": inv})
        score = min(100, sum(x["points"] for x in findings))
        level = next(name for limit, name in LEVELS if score < limit)
        out.append({"file": key, "invoice": inv or key, "supplier": ls[0].get("supplier"),
                    "doc_type": ls[0].get("doc_type") or "invoice", "score": score, "level": level,
                    "findings": sorted(findings, key=lambda x: -x["points"]), "quality": _quality(ls), "lines": len(ls)})
    overall = []
    if total_t is not None and total_t > threshold_t:
        overall.append({"code": "over_threshold", "severity": "high", "points": WEIGHT["high"], "t": round(total_t, 1)})
    elif planned_total_t is not None and total_t is not None and planned_total_t > threshold_t >= total_t:
        overall.append({"code": "order_crosses", "severity": "high", "points": WEIGHT["high"], "t": round(planned_total_t, 1)})
    return {"documents": sorted(out, key=lambda d: -d["score"]), "overall": overall}
