"""Turn the field-test results into the numbers and charts for the pitch.

Reads eval/results_*.json (after fixes), eval/results_before_*.json (code before the field test) and
the ground truth; writes eval/metrics.json and PNG charts to eval/charts/.  Run:  python eval/metrics.py
"""

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

E = Path(__file__).resolve().parent
sys.path.insert(0, str(E.parent))
from cbam.cost import estimate_cost, load_default_values, load_prices  # noqa: E402

PRICES, VALUES = load_prices(), load_default_values()
SETS = {"invoices": "Round 1 (bug hunt)", "holdout": "Round 2 (control)", "final": "Round 3 (fresh, unseen)"}
BLUE, GREY, RED, INK, MUTED = "#3E6AE1", "#B8BDC7", "#C7372F", "#171A20", "#5C5E62"
LIMIT = 50.0


def load(name):
    return json.loads((E / name).read_text(encoding="utf-8"))


def truth(set_name, cid):
    return json.loads((E / set_name / cid / "truth.json").read_text(encoding="utf-8"))


def money(set_name, cid):
    """Certificates and penalty range for the true CBAM lines (mid-year date for the quarter price)."""
    t = truth(set_name, cid)
    lines = [{"cbam": True, "cn": l["cn"], "origin": l["origin"], "net_mass_kg": l["kg"], "date": "2026-06-15"}
             for l in t["lines"] if l["cbam"] and l["year"] == 2026]
    c = estimate_cost(lines, PRICES, VALUES)
    return c["certificate_cost_eur"], c["penalty_range_eur"]


def analyse():
    out = {"sets": {}}
    pooled = {"n": 0, "site_ok": 0, "before_ok": 0, "base_ok": {}, "missed": {}, "false_alarm": {},
              "penalty_low": {}, "penalty_high": {}, "needless_cert": {}}
    for s, label in SETS.items():
        after, before = load(f"results_{s}.json"), load(f"results_before_{s}.json")
        rows = after["companies"]
        bmap = {r["id"]: r for r in before["companies"]}
        n = len(rows)
        countries = {l["origin"] for r in rows for l in truth(s, r["id"])["lines"]}
        layouts = {f.rsplit("_", 2)[-1].replace(".pdf", "") for r in rows for f in truth(s, r["id"])["files"]}
        d = {"label": label, "companies": n, "files": sum(r["files"] for r in rows),
             "lines": after["summary"]["truth_lines"], "origin_countries": len(countries), "layouts": sorted(layouts),
             "obliged": sum(r["truth_obliged"] for r in rows),
             "site_decision_ok": sum(r["decision_ok"] for r in rows) / n,
             "before_decision_ok": sum(bmap[r["id"]]["decision_ok"] for r in rows) / n,
             "site_tonnes_ok": after["summary"]["tonnes_ok"], "before_tonnes_ok": before["summary"]["tonnes_ok"],
             "line_fields": {k: after["summary"][k] for k in ("lines_found", "cn_ok", "kg_ok", "origin_ok")},
             "before_line_fields": {k: before["summary"][k] for k in ("lines_found", "cn_ok", "kg_ok", "origin_ok")},
             "median_s": after["summary"]["median_seconds_per_company"], "max_s": after["summary"]["max_seconds_per_company"],
             "baselines": {}}
        for b in rows[0]["baseline_t"]:
            missed = [r for r in rows if r["truth_obliged"] and r["baseline_t"][b] <= LIMIT]
            alarm = [r for r in rows if not r["truth_obliged"] and r["baseline_t"][b] > LIMIT]
            pen = [money(s, r["id"])[1] for r in missed]
            cert = [money(s, r["id"])[0] for r in alarm]
            d["baselines"][b] = {"decision_ok": sum(r["baseline_decision_ok"][b] for r in rows) / n,
                                 "missed_obligation": len(missed), "false_alarm": len(alarm),
                                 "penalty_exposure_eur": [sum(p[0] for p in pen), sum(p[1] for p in pen)],
                                 "missed_ids": [r["id"] for r in missed], "false_alarm_ids": [r["id"] for r in alarm]}
            for k, v in (("missed", len(missed)), ("false_alarm", len(alarm)),
                         ("penalty_low", sum(p[0] for p in pen)), ("penalty_high", sum(p[1] for p in pen)),
                         ("needless_cert", sum(cert))):
                pooled[k][b] = pooled[k].get(b, 0) + v
            pooled["base_ok"][b] = pooled["base_ok"].get(b, 0) + sum(r["baseline_decision_ok"][b] for r in rows)
        site_missed = [r for r in rows if r["truth_obliged"] and not r["site_obliged"]]
        d["site_missed_obligation"], d["site_false_alarm"] = len(site_missed), sum(
            1 for r in rows if not r["truth_obliged"] and r["site_obliged"])
        pooled["n"] += n
        pooled["site_ok"] += sum(r["decision_ok"] for r in rows)
        pooled["before_ok"] += sum(bmap[r["id"]]["decision_ok"] for r in rows)
        out["sets"][s] = d
    out["pooled"] = pooled
    out["eurostat"] = eurostat()
    return out


def eurostat():
    d = load("data/eurostat_at_2026.json")
    ext = sum(sum(v[:8]) for v in d["extra_eu"].values()) / 10
    intra = sum(sum(v) for v in d["intra_eu"].values()) / 10
    eu = sum(sum(v) for v in d["eu27_extra_eu"].values()) / 10
    return {"period": "2026-01..2026-08", "at_extra_eu_t": ext, "at_intra_eu_t": intra,
            "intra_share": intra / (intra + ext), "at_share_of_eu_extra": ext / eu,
            "est_at_cbam_importers": ext / eu * 200_000, "est_at_exempt": ext / eu * 182_000}


def style(ax, title, sub=None):
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GREY)
    ax.tick_params(colors=MUTED, length=0, labelsize=11)
    ax.set_title(title, loc="left", fontsize=17, fontweight="bold", color=INK, pad=28)
    if sub:
        ax.text(0, 1.02, sub, transform=ax.transAxes, fontsize=10.5, color=MUTED)


def bars(path, labels, values, colors, title, sub, fmt, note, xmax=None):
    fig, ax = plt.subplots(figsize=(10, 4.6), dpi=200)
    y = range(len(labels))[::-1]
    ax.barh(list(y), values, color=colors, height=.58)
    for yi, v in zip(y, values):
        ax.text(v + (xmax or max(values)) * .012, yi, fmt(v), va="center", fontsize=13, color=INK, fontweight="bold")
    ax.set_yticks(list(y), labels)
    ax.set_xticks([])
    ax.set_xlim(0, (xmax or max(values)) * 1.15)
    style(ax, title, sub)
    fig.text(.01, .01, note, fontsize=8.5, color=MUTED)
    fig.tight_layout(rect=(0, .04, 1, 1))
    fig.savefig(path)
    plt.close(fig)


def charts(m):
    c = E / "charts"
    c.mkdir(exist_ok=True)
    f = m["sets"]["final"]
    B = f["baselines"]
    pct = lambda v: f"{v:.0%}"
    bars(c / "1_decision_accuracy.png",
         ["Count every metal invoice", "Supplier seat instead of origin", "Invoices only, open orders ignored",
          "CBAM Helper"],
         [B["all_metal_invoices"]["decision_ok"], B["supplier_seat_as_origin"]["decision_ok"],
          B["invoices_only"]["decision_ok"], f["site_decision_ok"]],
         [GREY, GREY, GREY, BLUE], "Right answer to: do we need the authorisation?",
         f"{f['companies']} virtual importers, {f['lines']} invoice lines, round 3 (never seen before)",
         pct, "Shortcuts computed on perfectly read data (in their favour). Source: eval/run_eval.py, eval/results_final.json",
         xmax=1)
    labels, before, after = [], [], []
    for s in SETS:
        d = m["sets"][s]
        labels.append(d["label"])
        before.append(d["before_decision_ok"])
        after.append(d["site_decision_ok"])
    fig, ax = plt.subplots(figsize=(10, 4.6), dpi=200)
    x = range(len(labels))
    ax.bar([i - .19 for i in x], before, .36, color=GREY, label="before the field test")
    ax.bar([i + .19 for i in x], after, .36, color=BLUE, label="after the fixes")
    for i, (b, a) in enumerate(zip(before, after)):
        ax.text(i - .19, b + .02, pct(b), ha="center", fontsize=12, color=INK)
        ax.text(i + .19, a + .02, pct(a), ha="center", fontsize=12, color=INK, fontweight="bold")
    ax.set_xticks(list(x), labels)
    ax.set_yticks([])
    ax.set_ylim(0, 1.32)
    ax.legend(frameon=False, loc="upper right", ncol=2, fontsize=10)
    style(ax, "Field test: 10 bugs found and fixed", "Share of companies with the right decision")
    fig.text(.01, .01, "Round 3 was generated after the fixes of rounds 1-2; its first run was already 100 % right. Source: eval/results_*.json", fontsize=8.5, color=MUTED)
    fig.tight_layout(rect=(0, .04, 1, 1))
    fig.savefig(c / "2_before_after.png")
    plt.close(fig)
    e = m["eurostat"]
    fig, ax = plt.subplots(figsize=(10, 3.2), dpi=200)
    ax.barh([0], [e["intra_share"]], color=GREY, height=.5)
    ax.barh([0], [1 - e["intra_share"]], left=[e["intra_share"]], color=BLUE, height=.5)
    ax.text(e["intra_share"] / 2, 0, f"{e['intra_share']:.0%} from inside the EU: no CBAM", ha="center", va="center", fontsize=13, color=INK)
    ax.text(e["intra_share"] + (1 - e["intra_share"]) / 2, 0, f"{1 - e['intra_share']:.0%}", ha="center", va="center",
            fontsize=13, color="white", fontweight="bold")
    ax.set_xlim(0, 1)
    ax.set_yticks([])
    ax.set_xticks([])
    style(ax, "Austria's iron, steel and aluminium imports 2026", "Net tonnes Jan–Aug 2026, HS 72/73/76; only the blue part can be CBAM")
    fig.text(.01, .02, "Source: Eurostat Comext DS-045409 (updated 13.11.2026). HS 72/73/76 also holds non-CBAM goods (e.g. scrap).",
             fontsize=8.5, color=MUTED)
    fig.tight_layout(rect=(0, .06, 1, 1))
    fig.savefig(c / "3_austria_intra_extra.png")
    plt.close(fig)
    p = m["pooled"]
    names = {"all_metal_invoices": "Count every metal invoice", "supplier_seat_as_origin": "Supplier seat instead of origin",
             "invoices_only": "Open orders ignored"}
    bars(c / "4_missed_obligations.png", list(names.values()) + ["CBAM Helper"],
         [p["missed"][k] + p["false_alarm"][k] for k in names] + [sum(m["sets"][s]["site_missed_obligation"] +
                                                                    m["sets"][s]["site_false_alarm"] for s in SETS)],
         [GREY, GREY, GREY, BLUE], "Wrong decisions across 140 companies",
         "missed obligation (penalty risk) + false alarm (authorisation and certificates for nothing)",
         lambda v: f"{v:.0f}", "All three rounds. Source: eval/metrics.json")


if __name__ == "__main__":
    m = analyse()
    (E / "metrics.json").write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
    charts(m)
    f = m["sets"]["final"]
    print(json.dumps({s: {k: v for k, v in d.items() if k not in ("baselines",)} for s, d in m["sets"].items()},
                     ensure_ascii=False, indent=1))
    print(json.dumps(m["pooled"], indent=1))
    print(json.dumps(m["eurostat"], indent=1))
