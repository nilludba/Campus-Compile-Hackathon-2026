"""Field test: run every virtual importer (eval/companies.py) through the same steps as the site
and compare with the hand-written ground truth. Also scores three "manual" shortcuts a non-expert
typically uses, on the same companies, read perfectly (the baselines get the true data - favourable
to them).

Writes eval/results.json and prints a summary.  Run:  python eval/run_eval.py
No AI is used: this measures the deterministic part (parser + rules), which is what decides.
"""

import hashlib
import io
import json
import re
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from cbam.annex import check_annex_i, origin_exemption  # noqa: E402
from cbam.cost import estimate_cost, load_default_values, load_prices  # noqa: E402
from cbam.extract import read_documents  # noqa: E402
from cbam.risk import scan  # noqa: E402
from cbam.suggest import suggest_cn  # noqa: E402
from cbam.threshold import threshold_status  # noqa: E402

INV = Path(__file__).resolve().parent / (sys.argv[1] if len(sys.argv) > 1 else "invoices")
TODAY = date(2026, 11, 28)
LIMIT = 50.0
PRICES, VALUES = load_prices(), load_default_values()
METAL = ("72", "73", "76")


def digits(cn):
    return re.sub(r"\D", "", str(cn or ""))


def run_site(folder):
    """Same order of steps as app.py: dedupe files -> parse -> drop rows without weight/date ->
    Annex I + origin -> threshold for the latest year -> planned orders -> cost -> risk scan."""
    blobs, seen, dupes = [], set(), 0
    for name in json.loads((folder / "truth.json").read_text())["files"]:
        data = (folder / name).read_bytes()
        h = hashlib.sha1(data).hexdigest()
        if h in seen:
            dupes += 1
            continue
        seen.add(h)
        blobs.append((data, name))
    t0 = time.perf_counter()
    imported, planned, errors = read_documents([(io.BytesIO(d), n) for d, n in blobs])
    complete = [l for l in imported if l.get("net_mass_kg") is not None and l.get("date")]
    records = []
    for l in complete:
        try:
            v = check_annex_i(l["cn"])
        except (ValueError, TypeError):
            v = {"cbam": None, "sector": None}
        if v["cbam"] and origin_exemption(l.get("origin")):
            v = {**v, "cbam": False}
        records.append({**l, "cbam": v["cbam"], "sector": v["sector"]})
    years = sorted({str(r["date"])[:4] for r in records}, reverse=True)
    year = years[0] if years else "2026"
    status = threshold_status([r for r in records if r["cbam"]], int(year), today=TODAY)

    def is_cbam(l):
        try:
            return check_annex_i(l["cn"])["cbam"] and not origin_exemption(l.get("origin"))
        except (ValueError, TypeError):
            return False

    planned_c = [l for l in planned if str(l.get("date", "")).startswith(year) and is_cbam(l)]
    planned_t = sum(l.get("net_mass_kg") or 0 for l in planned_c) / 1000
    year_cbam = [r for r in records if r["cbam"] and str(r["date"]).startswith(year)]
    cost = estimate_cost(year_cbam, PRICES, VALUES)
    risk = scan(imported + planned, total_t=status["total_t"], planned_total_t=status["total_t"] + planned_t)
    no_cn_hint = [l for l in imported if not l.get("cn") and (s := suggest_cn(l.get("description") or ""))
                  and s[0].get("cbam")]
    secs = time.perf_counter() - t0
    return {"year": year, "status": status, "planned_t": planned_t, "records": records, "planned": planned,
            "errors": errors, "dupes_removed": dupes, "cost": cost, "risk": risk, "seconds": secs,
            "dropped_incomplete": len(imported) - len(complete), "no_cn_cbam_hints": len(no_cn_hint)}


def match_lines(truth, got):
    """Pair truth lines with parsed lines of the same invoice (CN first, then weight)."""
    pairs, used = [], set()
    for t in truth:
        cand = [(i, g) for i, g in enumerate(got) if i not in used and str(g.get("invoice")) == t["invoice"]]
        best = None
        for i, g in cand:
            same_cn = digits(g.get("cn"))[:8] == digits(t["cn"])[:8] if g.get("cn") else False
            kg = g.get("net_mass_kg") or 0
            close = abs(kg - t["kg"]) <= max(1.0, t["kg"] * .01)
            score = 2 * same_cn + close
            if best is None or score > best[0]:
                best = (score, i, g)
        if best and best[0] > 0:
            used.add(best[1])
            pairs.append((t, best[2]))
        else:
            pairs.append((t, None))
    return pairs


def baselines(truth):
    """Shortcuts a non-expert takes. Each returns tonnes it would count for this year, incl. orders."""
    y = [l for l in truth["lines"] if l["year"] == 2026]
    return {
        # 1) "I import steel and aluminium, so I count every metal invoice from a supplier abroad"
        "all_metal_invoices": sum(l["kg"] for l in y if l["cn"][:2] in METAL or l["cn"][:4] in ("2523", "3102", "3105")) / 1000,
        # 2) CBAM list checked, but the supplier's seat taken as origin (EU trader = no CBAM)
        "supplier_seat_as_origin": sum(l["kg"] for l in y if l["annex"]
                                       and not _outside(l["supplier_country"])) / 1000,
        # 3) correct rules, but only booked invoices - the open order is not looked at before ordering
        "invoices_only": sum(l["kg"] for l in y if l["cbam"] and l["doc"] == "invoice") / 1000,
    }


def _outside(c):
    return origin_exemption(c) is not None


def evaluate():
    rows = []
    for folder in sorted(p for p in INV.iterdir() if p.is_dir()):
        truth = json.loads((folder / "truth.json").read_text(encoding="utf-8"))
        site = run_site(folder)
        got = site["records"] + [{**l, "cbam": None} for l in site["planned"]]
        pairs = match_lines(truth["lines"], [l for l in site["records"]] + site["planned"])
        line_checks = []
        for t, g in pairs:
            if g is None:
                line_checks.append({"invoice": t["invoice"], "cn": t["cn"], "found": False})
                continue
            line_checks.append({
                "invoice": t["invoice"], "cn": t["cn"], "found": True,
                "cn_ok": (digits(g.get("cn"))[:8] == digits(t["cn"])[:8]) if t["cn_on_invoice"] else None,
                "kg_ok": abs((g.get("net_mass_kg") or -1) - t["kg"]) <= max(1.0, t["kg"] * .01),
                "origin_ok": str(g.get("origin") or "").upper() == t["origin"],
                "cbam_ok": (bool(g.get("cbam")) == t["cbam"]) if t["doc"] == "invoice" and t["cn_on_invoice"] else None,
                "got_kg": g.get("net_mass_kg"), "got_origin": g.get("origin"), "got_cn": g.get("cn"),
            })
        total = site["status"]["total_t"]
        tool_obliged = total > LIMIT or (total + site["planned_t"]) > LIMIT
        base = baselines(truth)
        rows.append({
            "id": truth["id"], "profile": truth["profile"], "traps": truth["traps"], "note": truth["note"],
            "truth_t": truth["imported_t"], "truth_planned_t": truth["planned_t"],
            "truth_obliged": truth["obliged_with_orders"],
            "site_t": total, "site_planned_t": round(site["planned_t"], 3), "site_obliged": tool_obliged,
            "site_status": site["status"]["status"], "site_year": site["year"],
            "tonnes_ok": abs(total - truth["imported_t"]) <= 0.05 + truth["imported_t"] * .002,
            "decision_ok": tool_obliged == truth["obliged_with_orders"],
            "baseline_t": base,
            "baseline_decision_ok": {k: ((v > LIMIT) == truth["obliged_with_orders"]) for k, v in base.items()},
            "seconds": round(site["seconds"], 3), "files": len(truth["files"]), "errors": site["errors"],
            "dupes_removed": site["dupes_removed"], "dropped_incomplete": site["dropped_incomplete"],
            "no_cn_cbam_hints": site["no_cn_cbam_hints"],
            "risk_max": max((d["score"] for d in site["risk"]["documents"]), default=0),
            "risk_overall": [f["code"] for f in site["risk"]["overall"]],
            "certificates_eur": site["cost"]["certificate_cost_eur"],
            "lines": line_checks,
        })
    return rows


def summary(rows):
    n = len(rows)
    lines = [l for r in rows for l in r["lines"]]
    found = [l for l in lines if l["found"]]
    rate = lambda xs, k: (sum(1 for x in xs if x.get(k)) / max(1, sum(1 for x in xs if x.get(k) is not None)))
    s = {
        "companies": n, "invoices_and_files": sum(r["files"] for r in rows), "truth_lines": len(lines),
        "lines_found": len(found) / len(lines), "cn_ok": rate(found, "cn_ok"), "kg_ok": rate(found, "kg_ok"),
        "origin_ok": rate(found, "origin_ok"), "cbam_ok": rate(found, "cbam_ok"),
        "tonnes_ok": sum(r["tonnes_ok"] for r in rows) / n,
        "site_decision_ok": sum(r["decision_ok"] for r in rows) / n,
        "baseline_decision_ok": {k: sum(r["baseline_decision_ok"][k] for r in rows) / n for k in rows[0]["baseline_t"]},
        "median_seconds_per_company": sorted(r["seconds"] for r in rows)[n // 2],
        "max_seconds_per_company": max(r["seconds"] for r in rows),
        "obliged_companies": sum(r["truth_obliged"] for r in rows),
    }
    return s


if __name__ == "__main__":
    rows = evaluate()
    s = summary(rows)
    out = Path(__file__).resolve().parent / f"results_{INV.name}.json"
    out.write_text(json.dumps({"run": TODAY.isoformat(), "summary": s, "companies": rows}, ensure_ascii=False,
                              indent=1, default=str), encoding="utf-8")
    print(json.dumps(s, indent=1))
    for r in rows:
        flag = "OK " if r["decision_ok"] and r["tonnes_ok"] else "BAD"
        print(f"{flag} {r['id']:<40} truth {r['truth_t']:>7.2f}+{r['truth_planned_t']:<6.2f} site "
              f"{r['site_t']:>7.2f}+{r['site_planned_t']:<6.2f} {r['site_status']:<7} {r['seconds']:.2f}s "
              f"err={len(r['errors'])} drop={r['dropped_incomplete']}")
