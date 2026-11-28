"""Suggest a CN code when an invoice line has none.

Deterministic keyword rules (German/English descriptions + material), no AI and no guessing
beyond the heading level. The user always confirms; the app shows the suggestion as a proposal
and links to the official tariff for checking.
"""

import re

from cbam.annex import check_annex_i

TARIC_URL = "https://ec.europa.eu/taxation_customs/dds2/taric/taric_consultation.jsp?Lang=de"

ALU = r"\balu\b|alumin|en aw"
STEEL = r"stahl|eisen|steel|iron|s235|s355|verzinkt|galvani|inox|edelstahl"

# (pattern on description, material: "alu" | "steel" | None, cn, German label, confidence)
RULES = [
    # outside CBAM although made of steel/aluminium - checked first, so they are not mistaken for CBAM goods
    (r"schrott|\bscrap\b|drehsp[äa]ne|\bturnings\b|abf[äa]lle", "alu", "7602 00", "Abfälle und Schrott aus Aluminium (kein CBAM)", "hoch"),
    (r"schrott|\bscrap\b|drehsp[äa]ne|\bturnings\b|abf[äa]lle", None, "7204", "Abfälle und Schrott aus Eisen oder Stahl (kein CBAM)", "hoch"),
    (r"koch|t[öo]pfe?\b|pfanne|backblech|haushalt|k[üu]chen|cooking|\bpots?\b|\bpans?\b|baking|kitchen|household|tableware",
     "alu", "7615", "Haushaltsartikel aus Aluminium (kein CBAM)", "hoch"),
    (r"koch|t[öo]pfe?\b|pfanne|backblech|haushalt|k[üu]chen|cooking|\bpots?\b|\bpans?\b|baking|kitchen|household|tableware",
     None, "7323", "Haushaltsartikel aus Eisen oder Stahl (kein CBAM)", "hoch"),
    (r"drahtseil|\bseile?\b|\bropes?\b", None, "7312", "Litzen, Seile, Kabel aus Eisen oder Stahl (kein CBAM)", "hoch"),
    (r"temperguss|gusseisen|gussteile|grauguss|cast iron|iron castings|\bcastings?\b", None, "7325",
     "Andere gegossene Waren aus Eisen oder Stahl (kein CBAM)", "mittel"),
    (r"ferrosili|ferro-silic", None, "7202 21", "Ferrosilicium (kein CBAM)", "hoch"),
    (r"ferromangan|ferro-mangan", None, "7202 11", "Ferromangan", "mittel"),
    (r"ferrochrom|ferro-chrom", None, "7202 41", "Ferrochrom", "mittel"),
    (r"ferronickel|ferro-nickel", None, "7202 60", "Ferronickel", "hoch"),
    (r"beschl[äa]g|\bfittings?\b|scharnier|\bhinges?\b", None, "8302", "Beschläge aus unedlen Metallen (kein CBAM)", "mittel"),
    (r"harnstoff|\burea\b", None, "3102 10", "Harnstoff (Düngemittel)", "hoch"),
    (r"phosphor.{0,20}kalium|phosphorus.{0,20}potassium", None, "3105 60 00",
     "Düngemittel mit Phosphor und Kalium (kein CBAM)", "mittel"),
    (r"d[üu]nge|fertili[sz]", None, "3105", "Mischdüngemittel — Zusammensetzung prüfen", "niedrig"),
    (r"betonstahl|bewehrung|\brebar\b|reinforcing", None, "7214 20 00", "Betonstahl (Stäbe, gerippt)", "hoch"),
    (r"rohform|masseln|\bingots?\b|unwrought|barren", "alu", "7601", "Aluminium in Rohform", "hoch"),
    (r"gestanzt|stamped|pressed|brackets?|halterung", None, "7326", "Andere Waren aus Eisen oder Stahl", "mittel"),
    (r"drahtstift|nagel|nägel|\bnails?\b|reißnagel", None, "7317 00", "Nägel, Drahtstifte, Krampen aus Eisen oder Stahl", "hoch"),
    (r"schraube|bolzen|mutter|unterleg|niete?|\bscrews?\b|\bbolts?\b|\bnuts?\b|washer|rivet", "alu", "7616 10 00",
     "Schrauben, Bolzen, Muttern … aus Aluminium", "hoch"),
    (r"schraube|bolzen|mutter|unterleg|niete?|\bscrews?\b|\bbolts?\b|\bnuts?\b|washer|rivet", None, "7318",
     "Schrauben, Bolzen, Muttern … aus Eisen oder Stahl", "hoch"),
    (r"kugelh[aä]hn|ventil|absperr|\bvalves?\b|armatur", None, "8481", "Armaturen, Hähne, Ventile", "mittel"),
    (r"treppe|geländer|podest|tor\b|türen?\b|fenster|konstruktion|gerüst|fassade|facade|structur|staircase|railing", "alu", "7610",
     "Konstruktionen und Konstruktionsteile aus Aluminium", "mittel"),
    (r"treppe|geländer|podest|tor\b|türen?\b|fenster|konstruktion|gerüst|fassade|facade|structur|staircase|railing", None, "7308",
     "Konstruktionen und Konstruktionsteile aus Eisen oder Stahl", "mittel"),
    (r"profil|stange|stab|\bbars?\b|\brods?\b|profiles?|strangpress|extru", "alu", "7604",
     "Stangen (Stäbe) und Profile aus Aluminium", "hoch"),
    (r"\bhe[abm]\b|\bhe[abm][ -]?\d|\bipe\b|\bipe[ -]?\d|\bupn?\b|träger|winkel|t-profil|u-profil|\bbeams?\b|girder|angle", None, "7216",
     "Profile aus Eisen oder nicht legiertem Stahl (Träger, Winkel)", "mittel"),
    (r"rohr|\btubes?\b|\bpipes?\b|hohlprofil", "alu", "7608", "Rohre aus Aluminium", "mittel"),
    (r"rohr|\btubes?\b|\bpipes?\b|hohlprofil", None, "7306", "Andere Rohre und Hohlprofile aus Eisen oder Stahl", "niedrig"),
    (r"folie|\bfoil\b", "alu", "7607", "Folien und dünne Bänder aus Aluminium", "mittel"),
    (r"blech|\bsheets?\b|\bplates?\b|band\b|coil", "alu", "7606", "Bleche und Bänder aus Aluminium (> 0,2 mm)", "mittel"),
    (r"blech|\bsheets?\b|\bplates?\b|coil", None, "7208", "Flachgewalzte Erzeugnisse aus Stahl (warmgewalzt) — Breite/Behandlung prüfen", "niedrig"),
    (r"draht(?!stift)|\bwire\b", "alu", "7605", "Draht aus Aluminium", "mittel"),
    (r"draht(?!stift)|\bwire\b", None, "7217", "Draht aus Eisen oder nicht legiertem Stahl", "niedrig"),
    (r"zement|cement", None, "2523 29 00", "Portlandzement (grau) — Zementart prüfen", "niedrig"),
]


def material(description):
    d = description.lower()
    if re.search(ALU, d):
        return "alu"
    if re.search(STEEL, d):
        return "steel"
    return None


def suggest_cn(description):
    """Return up to 2 suggestions: [{cn, label, confidence, cbam, sector}] (empty if nothing fits)."""
    if not isinstance(description, str) or not description.strip():
        return []
    d, mat = description.lower(), material(description)
    out, seen = [], set()
    for pattern, needs, cn, label, conf in RULES:
        if needs == "alu" and mat != "alu":
            continue
        if needs is None and mat == "alu" and any(r[1] == "alu" and re.search(r[0], d) for r in RULES):
            continue  # an aluminium-specific rule exists for this word
        if re.search(pattern, d) and cn not in seen:
            verdict = check_annex_i(cn)
            out.append({"cn": cn, "label": label, "confidence": conf,
                        "cbam": verdict["cbam"], "sector": verdict["sector"]})
            seen.add(cn)
        if len(out) == 2:
            break
    return out
