"""CBAM Helper agent: Gemini answers questions in the chosen language, but every number comes from our tools.

The LLM never decides legal questions or computes figures itself. It calls
check_cn / threshold / cost, which wrap the tested deterministic functions.
Without GEMINI_API_KEY the app still works: `answer()` falls back to a fixed summary.
"""

import json
from datetime import date
import logging
import math
import urllib.error
import urllib.request

from cbam.annex import check_annex_i
from cbam.cost import estimate_cost
from cbam.threshold import threshold_status

# Newest first; if a model is retired (404), rate-limited (429) or overloaded (5xx), the next one is tried.
# See https://ai.google.dev/gemini-api/docs/deprecations
MODELS = ("gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite")
TIMEOUT_S = 15  # per model; the page must not hang for minutes
_ORDER = list(MODELS)  # a model that timed out or failed moves to the back for the rest of the process
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
MAX_STEPS = 5

SYSTEM = (
    "Du bist CBAM Helper, ein Assistent für kleine österreichische Importeure von Stahl und Aluminium. "
    "Antworte auf Deutsch, kurz und klar, für Nicht-Juristen. "
    "Nenne Zahlen NUR aus Tool-Ergebnissen, nie aus dem Gedächtnis, und gib die Quelle an: die Rechtsquelle "
    "(VO (EU) 2023/956 Anhang I, Art. 26; EU-Standardwerte DVO 2025/2621; CBAM-Preis der EU-Kommission), "
    "nie den Namen eines Tools. "
    "Für KN-Codes rufe check_cn auf, für die 50-Tonnen-Schwelle threshold, für Kosten und Strafen cost. "
    "threshold und cost enthalten auch bestätigte, noch nicht gelieferte Bestellungen (planned_t, with_planned_orders): "
    "Fragen zur Zulassung beantworte immer einschließlich dieser Bestellungen. "
    "Beantworte nur Fragen zu CBAM, Zoll und den Importen des Nutzers; bei anderen Themen sag in einem Satz, "
    "dass du nur dabei hilfst. "
    "Wenn ein Tool etwas nicht weiß, sag das. Du gibst keine Rechtsberatung; verweise bei Zweifeln auf "
    "das Amt für den nationalen Emissionszertifikatehandel (AnEH, cbam@bmf.gv.at)."
)

TOOLS = [{"function_declarations": [
    {"name": "check_cn",
     "description": "Prüft, ob ein KN-Code (Zolltarifnummer) unter Anhang I der CBAM-Verordnung fällt.",
     "parameters": {"type": "object", "properties": {"cn": {"type": "string"}}, "required": ["cn"]}},
    {"name": "threshold",
     "description": "Summe der CBAM-Waren im Jahr, Anteil an der 50-t-Schwelle, Status und Prognose; "
                    "dazu bestätigte Bestellungen (planned_t) und ob sie die Schwelle überschreiten."},
    {"name": "cost",
     "description": "Graue Emissionen, Kosten der CBAM-Zertifikate und Strafrahmen ohne Zulassung; "
                    "with_planned_orders: dasselbe einschließlich bestätigter Bestellungen."},
]}]


def run_tool(name, args, ctx):
    """Execute one tool call against the current import lines. ctx: lines, year, prices, values."""
    cbam_lines = [r for r in ctx["lines"] if r.get("cbam")]
    if name == "check_cn":
        try:
            return check_annex_i(args.get("cn", ""))
        except ValueError as e:
            return {"error": str(e)}
    if name == "threshold":
        today = date.today() if int(ctx["year"]) == date.today().year else None  # else the forecast can lie in the past
        out = threshold_status(cbam_lines, ctx["year"], today=today)
        planned_t = sum(l.get("net_mass_kg") or 0 for l in ctx.get("planned") or []) / 1000
        if planned_t:
            after = out["total_t"] + planned_t
            out.update(planned_t=round(planned_t, 3), total_with_planned_t=round(after, 3),
                       planned_crosses_threshold=after > out["threshold_t"] >= out["total_t"])
        return out
    if name == "cost":
        if ctx.get("values") is None or ctx.get("prices") is None:
            return {"error": "Standardwerte oder Zertifikatspreis fehlen."}
        year_lines = [r for r in cbam_lines if str(r.get("date", "")).startswith(str(ctx["year"]))]
        out = estimate_cost(year_lines, ctx["prices"], ctx["values"])
        if ctx.get("planned"):
            after = estimate_cost(year_lines + list(ctx["planned"]), ctx["prices"], ctx["values"])
            out["with_planned_orders"] = {k: after[k] for k in ("total_emissions_t", "certificate_cost_eur", "penalty_range_eur")}
        return out
    return {"error": f"Unbekanntes Tool: {name}"}


def _json_safe(x):
    """NaN/inf are not valid JSON; the API rejects them. Map them to null, other odd types to str."""
    if isinstance(x, dict):
        return {k: _json_safe(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_json_safe(v) for v in x]
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x if x is None or isinstance(x, (str, int, float, bool)) else str(x)


def _post(body, api_key):
    data = json.dumps(_json_safe(body), allow_nan=False).encode()
    order = list(_ORDER)
    for i, model in enumerate(order):
        req = urllib.request.Request(URL.format(model=model), data=data, method="POST",
                                     headers={"Content-Type": "application/json", "x-goog-api-key": api_key})
        last = i == len(order) - 1
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            if e.code not in (404, 429, 500, 503) or last:
                raise
        except (TimeoutError, urllib.error.URLError) as e:  # slow model: try the next, faster one
            if last or not isinstance(getattr(e, "reason", e), TimeoutError):
                raise
        _ORDER.remove(model)  # do not wait for it again on the next step or question
        _ORDER.append(model)


FALLBACK = {
    "Deutsch": ("Im Jahr {year} haben Sie {t:.1f} t CBAM-Waren importiert ({share:.0%} der 50-t-Schwelle). ",
                {"exempt": "Sie sind derzeit befreit.", "near": "Sie liegen nahe an der Schwelle.",
                 "over": "Die Schwelle ist überschritten — Sie brauchen die Zulassung als CBAM-Anmelder."},
                " (KI-Assistent nicht verfügbar: {r}.)",
                {"no_key": "kein GEMINI_API_KEY gesetzt", "api": "Gemini-API nicht erreichbar", "steps": "zu viele Tool-Aufrufe"}),
    "Englisch": ("In {year} you imported {t:.1f} t of CBAM goods ({share:.0%} of the 50 t threshold). ",
                 {"exempt": "You are currently exempt.", "near": "You are close to the threshold.",
                  "over": "The threshold is exceeded — you need authorisation as a CBAM declarant."},
                 " (AI assistant unavailable: {r}.)",
                 {"no_key": "no GEMINI_API_KEY set", "api": "Gemini API not reachable", "steps": "too many tool calls"}),
    "Russisch": ("В {year} году вы ввезли {t:.1f} t товаров CBAM ({share:.0%} от порога 50 t). ",
                 {"exempt": "Сейчас вы освобождены.", "near": "Вы близко к порогу.",
                  "over": "Порог превышен — нужен статус уполномоченного декларанта CBAM."},
                 " (ИИ-помощник недоступен: {r}.)",
                 {"no_key": "не задан GEMINI_API_KEY", "api": "Gemini API недоступен", "steps": "слишком много вызовов инструментов"}),
}


def fallback_answer(ctx, reason="no_key", language="Deutsch", detail=""):
    """Deterministic summary used when no API key is set or the API fails."""
    head, verdicts, tail, reasons = FALLBACK.get(language, FALLBACK["Deutsch"])
    s = run_tool("threshold", {}, ctx)
    orders = ""
    if s.get("planned_t"):
        orders = " " + PLANNED_NOTE.get(language, PLANNED_NOTE["Deutsch"])[bool(s["planned_crosses_threshold"])].format(
            p=s["planned_t"], t=s["total_with_planned_t"])
    return (head.format(year=ctx["year"], t=s["total_t"], share=s["share"]) + verdicts[s["status"]] + orders
            + tail.format(r=reasons[reason] + (f" — {detail}" if detail else "")))


PLANNED_NOTE = {  # (stays under 50 t, crosses 50 t)
    "Deutsch": ("Mit den bestätigten Bestellungen ({p:.1f} t) kommen Sie auf {t:.1f} t und bleiben unter 50 t.",
                "Mit den bestätigten Bestellungen ({p:.1f} t) kommen Sie auf {t:.1f} t — über 50 t: "
                "Zulassung vor der Lieferung beantragen oder die Lieferung ins nächste Jahr legen."),
    "Englisch": ("With the confirmed orders ({p:.1f} t) you reach {t:.1f} t and stay under 50 t.",
                 "With the confirmed orders ({p:.1f} t) you reach {t:.1f} t — over 50 t: apply for authorisation "
                 "before the delivery or move the delivery to next year."),
}


def answer(question, ctx, api_key=None, post=_post, language="Deutsch"):
    """Answer a user question with Gemini tool calling. Returns (text, list of tool calls made)."""
    if not api_key:
        return fallback_answer(ctx, "no_key", language), []
    contents = [{"role": "user", "parts": [{"text": question}]}]
    calls = []
    for _ in range(MAX_STEPS):
        body = {"system_instruction": {"parts": [{"text": SYSTEM.replace("Antworte auf Deutsch", f"Antworte auf {language}")}]}, "contents": contents, "tools": TOOLS}
        try:
            content = post(body, api_key)["candidates"][0]["content"]
        except urllib.error.HTTPError as e:  # bad key, quota, bad request: show the code, log Google's message
            logging.warning("Gemini HTTP %s: %s", e.code, e.read()[:1000].decode("utf-8", "replace"))
            return fallback_answer(ctx, "api", language, f"HTTP {e.code}"), calls
        except Exception as e:  # network or malformed reply: the app must keep working
            logging.warning("Gemini call failed: %r", e)
            return fallback_answer(ctx, "api", language, type(e).__name__), calls
        parts = content.get("parts", [])
        fcalls = [p["functionCall"] for p in parts if "functionCall" in p]
        if not fcalls:
            return "".join(p.get("text", "") for p in parts).strip(), calls
        contents.append(content)  # keep the model turn verbatim (Gemini 2.5 needs its thought signatures)
        responses = []
        for fc in fcalls:
            result = run_tool(fc["name"], fc.get("args", {}), ctx)
            calls.append({"name": fc["name"], "args": fc.get("args", {}), "result": result})
            responses.append({"functionResponse": {"name": fc["name"], "response": {"result": result}}})
        contents.append({"role": "user", "parts": responses})
    return fallback_answer(ctx, "steps", language), calls


# --- Reading documents our parser cannot read (scans, photos, unusual layouts) ---

EXTRACT_PROMPT = """Du liest eine Rechnung oder Auftragsbestätigung für einen österreichischen Importeur.
Gib NUR JSON zurück: {"doc_type": "invoice" | "order", "invoice": Rechnungsnummer oder null,
"date": Rechnungsdatum als YYYY-MM-DD oder null, "supplier": Name des Lieferanten/Verkäufers oder null,
"supplier_country": Sitzland des Verkäufers als ISO-2 oder null, "buyer": Name des Käufers/Empfängers oder null,
"ship_from": Versandland als ISO-2 oder null, "incoterm": Lieferbedingung wie "DAP Wien" oder null,
"lines": [{"description": Warenbeschreibung, "cn": KN-/HS-Code wie gedruckt oder null,
"net_mass_kg": Nettomasse in kg als Zahl oder null, "origin": Ursprungsland als ISO-2-Code oder null}]}.
Regeln: eine Zeile pro Warenposition, keine Summen-, Fracht- oder Steuerzeilen. Tonnen in kg umrechnen,
Pfund (lbs) ebenfalls (1 lb = 0,45359 kg).
Stückzahlen sind KEINE Masse (dann null). Keinen KN-Code erfinden: nur, was im Dokument steht.
Steht das Ursprungsland nur im Kopf des Dokuments, gilt es für alle Positionen."""


def _iso(x):
    x = str(x or "").strip()
    return x.upper() if len(x) == 2 else x


def extract_document(data, name, api_key, post=_post):
    """PDF bytes -> invoice lines in the same schema as cbam.extract, read by Gemini.
    Returns [] if the model finds nothing; raises on API errors (caller reports them)."""
    import base64
    from cbam.extract import normalize_cn_text, normalize_origin, parse_date, parse_mass, parse_number

    body = {"contents": [{"role": "user", "parts": [
                {"inline_data": {"mime_type": "application/pdf", "data": base64.b64encode(data).decode()}},
                {"text": EXTRACT_PROMPT}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}
    reply = post(body, api_key)
    text = "".join(p.get("text", "") for p in reply["candidates"][0]["content"].get("parts", []))
    doc = json.loads(text[text.find("{"): text.rfind("}") + 1])
    date_ = doc.get("date")
    date_ = date_ if date_ and len(str(date_)) == 10 and str(date_)[4] == "-" else parse_date(str(date_ or ""))
    meta = {"date": date_, "supplier": doc.get("supplier"), "invoice": doc.get("invoice") or name,
            "buyer": doc.get("buyer"), "supplier_country": normalize_origin(_iso(doc.get("supplier_country"))),
            "ship_from": normalize_origin(_iso(doc.get("ship_from"))), "incoterm": doc.get("incoterm"),
            "doc_type": "order" if doc.get("doc_type") == "order" else "invoice", "file": name, "read_by": "ai"}
    lines = []
    for l in doc.get("lines") or []:
        mass = l.get("net_mass_kg")
        mass = float(mass) if isinstance(mass, (int, float)) else (parse_mass(mass) or parse_number(mass))
        desc = str(l.get("description") or "").strip()
        if desc:
            lines.append({"description": desc, "cn": normalize_cn_text(l.get("cn")), "net_mass_kg": mass,
                          "origin": normalize_origin(_iso(l.get("origin"))), **meta})
    return lines
