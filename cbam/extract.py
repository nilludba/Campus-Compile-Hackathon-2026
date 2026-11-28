"""Invoice PDF / purchase CSV -> invoice lines.

Each line is a dict:
    {"description", "cn", "net_mass_kg", "origin", "date", "supplier", "invoice", "doc_type", "file"}
`invoice` is the invoice number (falls back to the file name if none is printed).
`cn` is None when the document carries no code (the agent then proposes one and the
user confirms). `origin` is ISO-2. `doc_type` is "invoice" or "order" (an order
confirmation is a planned import and must not be counted as already imported).

Text-based PDFs are read with pdfplumber tables. Scanned PDFs yield no lines and
`extract_lines` raises ExtractionError so the agent can fall back to a vision model.
"""

import csv
import re
from datetime import datetime
from pathlib import Path

import pdfplumber


class ExtractionError(ValueError):
    pass


COUNTRIES = {
    "TR": ["türkei", "turkei", "türkiye", "turkiye", "turkey"],
    "CN": ["china", "volksrepublik china", "prc", "people s republic of china"],
    "IN": ["indien", "india"],
    "RS": ["serbien", "serbia"],
    "UA": ["ukraine"],
    "BA": ["bosnien", "bosnien und herzegowina", "bosnia", "bosnia and herzegovina"],
    "KR": ["südkorea", "suedkorea", "republik korea", "korea", "south korea", "republic of korea"],
    "VN": ["vietnam", "viet nam"],
    "US": ["usa", "vereinigte staaten", "united states", "united states of america"],
    "GB": ["vereinigtes königreich", "united kingdom", "großbritannien", "grossbritannien", "england", "uk"],
    "AZ": ["aserbaidschan", "azerbaijan"],
    "KZ": ["kasachstan", "kazakhstan"],
    "GE": ["georgien", "georgia"],
    "AM": ["armenien", "armenia"],
    "UZ": ["usbekistan", "uzbekistan"],
    "RU": ["russland", "russische föderation", "russia", "russian federation"],
    "BY": ["belarus", "weißrussland", "weissrussland"],
    "MD": ["moldau", "moldawien", "moldova"],
    "MK": ["nordmazedonien", "mazedonien", "north macedonia", "macedonia"],
    "AL": ["albanien", "albania"],
    "ME": ["montenegro"],
    "XK": ["kosovo"],
    "CH": ["schweiz", "switzerland"],
    "NO": ["norwegen", "norway"],
    "IS": ["island", "iceland"],
    "LI": ["liechtenstein"],
    "EG": ["ägypten", "aegypten", "egypt"],
    "MA": ["marokko", "morocco"],
    "DZ": ["algerien", "algeria"],
    "TN": ["tunesien", "tunisia"],
    "ZA": ["südafrika", "suedafrika", "south africa"],
    "MZ": ["mosambik", "mozambique"],
    "NG": ["nigeria"],
    "AE": ["vereinigte arabische emirate", "united arab emirates", "vae", "uae"],
    "SA": ["saudi arabien", "saudi-arabien", "saudi arabia"],
    "QA": ["katar", "qatar"],
    "BH": ["bahrain"],
    "OM": ["oman"],
    "IR": ["iran"],
    "IL": ["israel"],
    "JO": ["jordanien", "jordan"],
    "PK": ["pakistan"],
    "BD": ["bangladesch", "bangladesh"],
    "TH": ["thailand"],
    "MY": ["malaysia"],
    "ID": ["indonesien", "indonesia"],
    "PH": ["philippinen", "philippines"],
    "TW": ["taiwan"],
    "JP": ["japan"],
    "HK": ["hongkong", "hong kong"],
    "SG": ["singapur", "singapore"],
    "AU": ["australien", "australia"],
    "NZ": ["neuseeland", "new zealand"],
    "CA": ["kanada", "canada"],
    "MX": ["mexiko", "mexico"],
    "BR": ["brasilien", "brazil"],
    "AR": ["argentinien", "argentina"],
    "CL": ["chile"],
    "PE": ["peru"],
    "CO": ["kolumbien", "colombia"],
    "VE": ["venezuela"],
    # EU: goods of EU origin are not CBAM goods (cbam.annex.origin_exemption)
    "EU": ["eu", "europäische union", "europaeische union", "european union", "made in eu", "eu origin", "eu-ursprung"],
    "AT": ["österreich", "oesterreich", "austria"], "BE": ["belgien", "belgium"], "BG": ["bulgarien", "bulgaria"],
    "HR": ["kroatien", "croatia"], "CY": ["zypern", "cyprus"], "CZ": ["tschechien", "tschechische republik", "czechia", "czech republic"],
    "DK": ["dänemark", "daenemark", "denmark"], "EE": ["estland", "estonia"], "FI": ["finnland", "finland"],
    "FR": ["frankreich", "france"], "DE": ["deutschland", "germany", "bundesrepublik deutschland"],
    "GR": ["griechenland", "greece"], "HU": ["ungarn", "hungary"], "IE": ["irland", "ireland"], "IT": ["italien", "italy"],
    "LV": ["lettland", "latvia"], "LT": ["litauen", "lithuania"], "LU": ["luxemburg", "luxembourg"], "MT": ["malta"],
    "NL": ["niederlande", "netherlands", "holland"], "PL": ["polen", "poland"], "PT": ["portugal"],
    "RO": ["rumänien", "rumaenien", "romania"], "SK": ["slowakei", "slovakia"], "SI": ["slowenien", "slovenia"],
    "ES": ["spanien", "spain"], "SE": ["schweden", "sweden"], "MC": ["monaco"],
    # Annex III territories (cbam.annex.ANNEX_III); listed before their countries would match
    "XB": ["büsingen", "buesingen", "büsingen am hochrhein"], "XH": ["helgoland", "heligoland"],
    "XV": ["livigno"], "XC": ["ceuta"], "XL": ["melilla"],
}

# header keyword -> field
HEADER_KEYS = [
    ("description", ["beschreibung", "warenbeschreibung", "description", "goods", "warenbezeichnung", "artikel",
                     "bezeichnung", "produkt", "product", "item description", "ware", "leistung", "contents"]),
    ("cn", ["kn-code", "kn code", "kn", "hs", "hs-code", "hs code", "cn code", "cn-code", "cn", "zolltarif", "taric",
            "warennummer", "tarifnummer", "statistische warennummer", "commodity code", "customs code"]),
    ("origin", ["ursprung", "origin", "herkunft", "ursprungsland", "country of origin", "coo", "land"]),
    ("net_mass_kg", ["netto kg", "nettogewicht", "net weight", "netto", "net kg", "net mass", "nettomasse", "eigenmasse",
                     "gewicht", "weight", "masse", "kg", "tonnage"]),
    ("qty", ["menge", "quantity", "qty", "anzahl", "liefermenge", "amount"]),
]

# Fallback for invoices whose table has no ruling lines: columns from text positions
TEXT_TABLES = [
    {"vertical_strategy": "text", "horizontal_strategy": "text", "snap_tolerance": 4, "join_tolerance": 4,
     "intersection_tolerance": 4, "text_x_tolerance": 2},
    {"vertical_strategy": "text", "horizontal_strategy": "text", "snap_tolerance": 4, "join_tolerance": 4,
     "intersection_tolerance": 4, "text_x_tolerance": 2, "min_words_vertical": 2, "min_words_horizontal": 1},
]


def parse_number(s, decimal_comma=False):
    """'10.200,0' -> 10200.0 ; '10,200.5' -> 10200.5 ; '380' -> 380.0 ; '' -> None.
    '33,500' is ambiguous: thousands in English, 33.5 in German - decimal_comma=True (the
    document writes its other numbers the German way) reads it as 33.5."""
    s = re.sub(r"[^\d,.\-]", "", str(s or ""))
    if not s:
        return None
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):          # German: 1.234,5
            s = s.replace(".", "").replace(",", ".")
        else:                                     # English: 1,234.5
            s = s.replace(",", "")
    elif "," in s:
        head, _, tail = s.rpartition(",")
        s = s.replace(",", "") if len(tail) == 3 and head and not decimal_comma else s.replace(",", ".")
    elif s.count(".") > 1 or (s.count(".") == 1 and len(s.split(".")[1]) == 3 and s.split(".")[0]):
        s = s.replace(".", "")                    # 1.234 / 1.234.567 as thousands separators
    try:
        return float(s)
    except ValueError:                            # "-", "1.2.3" etc.: no usable number
        return None


UNIT_RE = re.compile(r"(\d[\d.,\s]*\d|\d)\s*(kg|kgs|kilogramm|kilogram|t|to|tonnen|tonne|tons|mt|lbs|lb|pounds?)\b", re.I)
LB_KG = 0.45359237


def _unit_factor(unit):
    u = unit.lower()
    return 1.0 if u.startswith("k") else LB_KG if u.startswith(("lb", "pound")) else 1000.0


def parse_mass(cell, weight_column=False, column_factor=1.0, decimal_comma=False):
    """Mass in kg from a cell: '60.000 kg' -> 60000, '12,5 t' -> 12500, '50 lbs' -> 22.7.
    A plain number counts only in a weight column (unit from its header, kg if none);
    '46 Stk' never counts."""
    m = UNIT_RE.search(str(cell or ""))
    if m:
        v = parse_number(m.group(1).replace(" ", ""), decimal_comma)
        if v is not None:
            return round(v * _unit_factor(m.group(2)), 3)
    if weight_column and not re.search(r"[a-zA-Z]{2,}", str(cell or "").replace("kg", "")):
        v = parse_number(cell, decimal_comma)
        return None if v is None else round(v * column_factor, 3)
    return None


def normalize_origin(s):
    s = (s or "").strip()
    m = re.search(r"\(([A-Z]{2})\)", s)
    if m:
        return m.group(1)
    if re.fullmatch(r"[A-Za-z]{2}", s):  # a cell holding only the code: "TR", "cn"
        return {"UK": "GB", "EL": "GR"}.get(s.upper(), s.upper())
    words = " " + re.sub(r"[^\wäöüß]+", " ", s.lower()).strip() + " "
    order = sorted(COUNTRIES, key=lambda iso: not iso.startswith("X"))  # territories before countries
    for iso in order:
        names = COUNTRIES[iso]
        if any(f" {re.sub(r'[^\wäöüß]+', ' ', n)} " in words for n in names):
            return iso
    return None


def normalize_cn_text(s):
    digits = re.sub(r"\D", "", str(s or ""))
    if len(digits) < 4:
        return None
    groups = [digits[:4]] + [digits[i:i + 2] for i in range(4, min(len(digits), 10), 2)]
    return " ".join(groups)


MONTHS = {m: i + 1 for i, names in enumerate([
    ("januar", "jänner", "jaenner", "january", "jan"), ("februar", "february", "feb"), ("märz", "maerz", "march", "mar", "mär"),
    ("april", "apr"), ("mai", "may"), ("juni", "june", "jun"), ("juli", "july", "jul"), ("august", "aug"),
    ("september", "sept", "sep"), ("oktober", "october", "okt", "oct"), ("november", "nov"),
    ("dezember", "december", "dez", "dec")]) for m in names}
DATE_WORDS = re.compile(r"(\d{1,2})\.?\s+([A-Za-zäÄ]+)\.?\s+(\d{4})|([A-Za-zäÄ]+)\.?\s+(\d{1,2}),?\s+(\d{4})")


def parse_date(s):
    s = (s or "").strip()
    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    m = DATE_WORDS.search(s)  # "5. März 2026", "January 1, 2006", "Jan 5 2026"
    if m:
        d, mon, y = (m.group(1), m.group(2), m.group(3)) if m.group(1) else (m.group(5), m.group(4), m.group(6))
        if mon.lower() in MONTHS:
            try:
                return datetime(int(y), MONTHS[mon.lower()], int(d)).date().isoformat()
            except ValueError:
                pass
    return None


def _header_fields(text):
    date = number = supplier = None
    # (?<![\w-]) and \b keep "Lieferdatum", "UID-Nr.", "Lieferanten-Nr." from matching
    m = re.search(r"(?<![\w-])(?:Rechnungsdatum|Invoice date|Datum|Date)\b[^:\n]*:\s*([\d./-]{8,10})", text, re.I)
    if m:
        date = parse_date(m.group(1))
    if not date:  # "January 1, 2006", "5. März 2026" anywhere near the top
        for raw in text.splitlines()[:25]:
            date = parse_date(raw) if DATE_WORDS.search(raw) else None
            if date:
                break
    m = (re.search(r"(?:Rechnungsnummer|Rechnungs-Nr\.?|Invoice No\.?)\s*[:#]\s*(\S+)", text, re.I)
         or re.search(r"(?<![\w-])(?:Nr\.|No\.)(?:\s*/\s*(?:Nr\.|No\.))?\s*:\s*(\S+)", text, re.I))
    if m:
        number = m.group(1)
    m = re.search(r"(?<![\w-])(?:Lieferant|Seller|Supplier|Verkäufer)\b[^:\n]*:\s*(.+)", text, re.I)
    if m:
        supplier = m.group(1).strip()
    else:
        title = re.compile(r"^\s*(date|datum|commercial invoice|invoice|rechnung|handelsrechnung|packing list|proforma)", re.I)
        supplier = next((l.strip() for l in text.splitlines() if re.search(r"[A-Za-z]{3}", l)
                         and not DATE_WORDS.search(l) and not title.match(l)), None)
    if supplier:  # first line often also holds the document title: "Kaspia Metall MMC RECHNUNG"
        supplier = re.sub(r"\s+(HANDELSRECHNUNG|RECHNUNG|COMMERCIAL INVOICE|INVOICE|PROFORMA.*|AUFTRAGSBESTÄTIGUNG)\s*$",
                          "", supplier, flags=re.I).strip() or supplier
    doc_type = "order" if re.search(r"Auftragsbestätigung|Order Confirmation|Proforma", text, re.I) else "invoice"
    return date, number, supplier, doc_type


BUYER_LABEL = re.compile(r"(?<![\w-])(Empfänger|Käufer|Kunde|Rechnungsempfänger|Warenempfänger|Buyer|Bill to|Sold to|"
                         r"Consignee|Customer|Importer|Importeur)\b", re.I)
INCOTERM_RE = re.compile(r"\b(EXW|FCA|FAS|FOB|CFR|CIF|CPT|CIP|DAP|DPU|DDP)\b(?:\s*[–-]?\s*([A-ZÄÖÜ][\wäöüßÄÖÜ./-]*(?: [A-ZÄÖÜ][\wäöüßÄÖÜ./-]*)?))?")
SHIP_FROM_RE = re.compile(r"(?<![\w-])(?:Versandland|Versand ab|Abgangsland|Ausfuhrland|Country of dispatch|Dispatch country|"
                          r"Shipped from|Ship from|Country of export)\b\s*[:]?\s*([^\n]{2,40})", re.I)


def _parties(text, supplier=None):
    """Header facts for the risk check: buyer, seller country, country of dispatch, Incoterm.
    Each may be None; the risk check reports what is missing instead of guessing."""
    lines = [l.strip() for l in text.splitlines()]
    buyer = None
    for i, l in enumerate(lines):
        m = BUYER_LABEL.search(l)
        if not m:
            continue
        rest = l[m.end():]
        if ":" in rest[:25]:
            buyer = rest.split(":", 1)[1].strip(" ,")
        elif i + 1 < len(lines) and len(rest.strip()) < 30:  # heading like "RECHNUNGSEMPFÄNGER", name on the next line
            buyer = lines[i + 1]
        if buyer:
            half = buyer.split(" ")
            n = len(half) // 2  # two-column layout: "SteelfreeStahl GmbH SteelfreeStahl GmbH"
            if len(half) % 2 == 0 and half[:n] == half[n:]:
                buyer = " ".join(half[:n])
            buyer = buyer.split(",")[0].strip() or None
            break
    stop = next((i for i, l in enumerate(lines) if BUYER_LABEL.search(l)), min(len(lines), 10))
    seller_country = next((c for c in (normalize_origin(l) for l in lines[:stop] if not re.fullmatch(r"[A-Za-z]{2}", l))
                           if c), None)
    m = SHIP_FROM_RE.search(text)
    ship_from = None
    if m:
        words = m.group(1).split()
        for k in range(min(4, len(words)), 0, -1):  # "Aserbaidschan Incoterms FCA" -> longest prefix that is a country
            ship_from = normalize_origin(" ".join(words[:k]))
            if ship_from:
                break
    head = re.search(r"(?:Incoterms?|Lieferbedingung(?:en)?|Delivery terms|Terms of delivery)[^\n]*", text, re.I)
    m = INCOTERM_RE.search(head.group(0)) if head else None
    m = m or INCOTERM_RE.search(text)
    incoterm = " ".join(x for x in m.groups() if x) if m else None
    return {"buyer": buyer, "supplier_country": seller_country, "ship_from": ship_from, "incoterm": incoterm}


def _doc_origin(text):
    """'Ursprungsland Aserbaidschan', 'Country of origin: China', 'Warenursprung: TR' -> ISO-2."""
    m = re.search(r"\bof\s+((?:[A-Z][\w'-]*\s){0,3}[A-Z][\w'-]*)\s+origin\b", text)  # "... of United States origin"
    if m and normalize_origin(m.group(1)):
        return normalize_origin(m.group(1))
    for m in re.finditer(r"(?:Ursprungsland|Warenursprung|Ursprung|Country of origin|Origin)\s*[:]?\s*([^\n,;.]{2,40})", text, re.I):
        words = m.group(1).split()
        # "Origin: TR ..." -> first word if it is a capital ISO code; never "... origin to be displayed"
        iso = None if re.fullmatch(r"[a-z]{2}", m.group(1).strip()) else normalize_origin(m.group(1))
        if not iso and words and re.fullmatch(r"[A-Z]{2}", words[0]):
            iso = words[0]
        if iso:
            return iso
    return None


def _decimal_comma(text):
    """True if the document writes numbers the German way (1.234,56) more often than the English way."""
    de = len(re.findall(r"\d\.\d{3},\d|\b\d+,\d{1,2}\b(?![.,]\d)", text))
    en = len(re.findall(r"\d,\d{3}\.\d|\b\d+\.\d{1,2}\b(?![.,]\d)", text))
    return de > en


def _doc_mass(text):
    m = re.search(r"(?:Nettogewicht|Net weight|Nettomasse|Gesamtgewicht netto)\s*[:]?\s*([\d.,\s]+\s*(?:kg|t)\b)", text, re.I)
    return parse_mass(m.group(1)) if m else None


def _map_header(row):
    cells = [re.sub(r"\s+", " ", (c or "").replace("\n", " ")).strip().lower() for c in row]
    mapping = {}
    for field, keys in HEADER_KEYS:  # keys in priority order: "Goods description" beats "Item"
        for k in keys:
            hit = next((i for i, c in enumerate(cells) if i not in mapping.values()
                        and (c.startswith(k) or f" {k}" in f" {c}" or (len(k) > 5 and k in c))), None)
            if hit is not None:
                mapping[field] = hit
                break
    return mapping if "description" in mapping and ({"net_mass_kg", "qty"} & mapping.keys()) else None


def _header_unit_factor(cell):
    """'Weight / Lbs' -> lb, 'Netto (t)' / 'Weight MT' -> t, else kg."""
    c = " " + re.sub(r"[^a-z]+", " ", (cell or "").lower()) + " "
    if " lb " in c or " lbs " in c or " pounds " in c:
        return LB_KG
    if any(f" {u} " in c for u in ("t", "to", "mt", "tonnen", "tonnes", "tons")):
        return 1000.0
    return 1.0


def _split_row(row, mapping):
    """Tables without lines between rows: pdfplumber returns one row whose cells hold all
    positions, one per text line. Split it when the CN column holds several codes."""
    cn_cell = (row[mapping["cn"]] or "") if "cn" in mapping and mapping["cn"] < len(row) else ""
    k = sum(1 for part in cn_cell.split("\n") if len(re.sub(r"\D", "", part)) >= 4)
    if k < 2:
        return [row]
    cols = [(c or "").split("\n") for c in row]
    out = [[parts[j] if len(parts) == k else "" for parts in cols] for j in range(k)]
    if "description" in mapping:  # wrapped descriptions: keep the code, ask the user to check the text
        for j, r in enumerate(out):
            r[mapping["description"]] = r[mapping["description"]] or f"Position {j + 1} (Text bitte prüfen)"
    return out


def _continuation(cells, mapping):
    """A row that only continues the position above ('Bosnien und' / 'Herzegowina', '2523 29' / '00',
    wrapped description): no weight, no CN code of its own and no position number in the first column."""
    cell = lambda f: cells[mapping[f]] if f in mapping and mapping[f] < len(cells) else ""
    weight = cell("net_mass_kg") or cell("qty")
    if re.search(r"\d", weight) or len(re.sub(r"\D", "", cell("cn"))) >= 4:
        return False
    first = cells[0] if cells else ""
    filled = sum(1 for c in cells if c)
    # a footer line spreads over most columns; wrapped text sits in one to three of them
    return not re.fullmatch(r"\d{1,3}[.)]?", first) and 0 < filled <= 3


def _lines_from_table(table, meta, decimal_comma=False):
    lines, mapping, factor = [], None, 1.0
    pending, header, header_open = [], None, False
    for row in table:
        cells = [(c or "").strip() for c in row]
        if mapping is None:
            mapping = _map_header(row)
            if mapping:
                header, header_open = cells, True
                if "net_mass_kg" in mapping:
                    factor = _header_unit_factor(row[mapping["net_mass_kg"]])
            continue
        if not any(cells):
            continue
        if header_open and not re.search(r"\d", "".join(cells).replace("(kg)", "")):
            # header continued on the next text line ("Country of" / "Origin", "Net Weight" / "(kg)")
            header = [f"{h} {c}".strip() for h, c in zip(header, cells)]
            mapping = _map_header(header) or mapping
            if "net_mass_kg" in mapping:
                factor = _header_unit_factor(header[mapping["net_mass_kg"]])
            continue
        header_open = False
        if pending and _continuation(cells, mapping):  # text of the position above wrapped onto its own row
            prev = list(pending[-1]) + [""] * max(0, len(cells) - len(pending[-1]))
            pending[-1] = [f"{(a or '').strip()} {b}".strip() if b else a for a, b in zip(prev, cells + [""] * len(prev))]
            continue
        pending += _split_row(row, mapping)
    for row in pending:
        get = lambda f: (row[mapping[f]] or "").strip() if f in mapping and mapping[f] < len(row) else ""
        desc = re.sub(r"\s+", " ", get("description"))
        mass = (parse_mass(get("net_mass_kg"), weight_column=True, column_factor=factor, decimal_comma=decimal_comma)
                if "net_mass_kg" in mapping else None)
        if mass is None and "qty" in mapping:
            mass = parse_mass(get("qty"), decimal_comma=decimal_comma)
        if not desc or re.match(r"(zwischen)?(summe|total|gesamt|subtotal)", desc, re.I):
            continue
        if mass is None and not normalize_cn_text(get("cn")):
            continue
        cn, origin = normalize_cn_text(get("cn")), normalize_origin(get("origin"))
        if not cn or len(cn.replace(" ", "")) < 8 or not origin:
            # text-position tables split "2523 29 00" or "United Arab Emirates" over several columns
            rest = " ".join((c or "").replace("\n", " ") for i, c in enumerate(row) if i != mapping.get("description"))
            m = CN_RE.search(rest)
            found = re.sub(r"\D", "", m.group(1)) if m else ""
            if len(found) >= 8 and (not cn or len(found) > len(cn.replace(" ", ""))):  # 8 digits: never a year
                cn = normalize_cn_text(m.group(1))
            origin = origin or normalize_origin(rest)
        lines.append({"description": desc, "cn": cn, "net_mass_kg": mass, "origin": origin, **meta})
    return lines


def extract_pdf(path, name=None):
    """`path` may be a file path or a binary file-like object (then pass `name`)."""
    name = name or Path(getattr(path, "name", str(path))).name
    with pdfplumber.open(path) as pdf:
        text = "\n".join(p.extract_text() or "" for p in pdf.pages)
        if not text.strip():
            raise ExtractionError(f"{name}: no text layer (scanned PDF?) - use vision fallback")
        date, number, supplier, doc_type = _header_fields(text)
        meta = {"date": date, "supplier": supplier, "invoice": number or name,
                "doc_type": doc_type, "file": name, **_parties(text, supplier)}
        dc = _decimal_comma(text)
        lines = []
        for page in pdf.pages:
            for table in page.extract_tables():
                lines += _lines_from_table(table, meta, dc)
        if not lines:  # no ruled table: columns from text positions - keep the reading with most complete rows
            candidates = []
            for settings in TEXT_TABLES:
                found = [l for page in pdf.pages for table in _below_header(page).extract_tables(settings)
                         for l in _lines_from_table(table, meta, dc)]
                candidates.append((sum(1 for l in found if l["cn"] and l["net_mass_kg"]), len(found), found))
            lines = max(candidates, key=lambda c: c[:2])[2]
        if not lines:  # no table at all: one line of text per position (CN code + mass with unit)
            lines = _lines_from_text(text, meta)
    origin, doc_mass = _doc_origin(text), _doc_mass(text)
    for l in lines:
        l["origin"] = l["origin"] or origin
    if len(lines) == 1 and lines[0]["net_mass_kg"] is None:
        lines[0]["net_mass_kg"] = doc_mass
    if not lines:
        raise ExtractionError(f"{name}: no line-item table found")
    return lines


HEADER_WORDS = {"description", "beschreibung", "warenbeschreibung", "warenbezeichnung", "bezeichnung", "artikel",
                "goods", "item", "pos", "pos.", "origin", "ursprung", "herkunft", "weight", "gewicht", "net", "netto",
                "kg", "hs", "code", "warennummer", "kn-code", "zolltarifnummer", "qty", "menge", "quantity", "stück"}


def _below_header(page):
    """Crop the page to start at the line-item header (the first text line with 3+ column words):
    the letterhead above it confuses the text-position table finder."""
    rows = {}
    for w in page.extract_words():
        rows.setdefault(round(w["top"] / 3), []).append(w)
    for key in sorted(rows):
        ws = rows[key]
        if sum(w["text"].lower().strip(":/()") in HEADER_WORDS for w in ws) >= 3:
            return page.crop((0, max(0, min(w["top"] for w in ws) - 2), page.width, page.height))
    return page


CN_RE = re.compile(r"(?<![\d.,])(\d{4}\s?\d{2}(?:\s?\d{2})?(?:\s?\d{2})?)(?![\d.,])")


def _lines_from_text(text, meta):
    """Last resort for PDFs without any detectable table: a text line with a CN code
    and a mass with unit ('... 7208 39 00 ... 60.000 kg ...') is one position."""
    lines = []
    raws = text.splitlines()
    for i, raw in enumerate(raws):
        if CN_RE.search(raw) and not UNIT_RE.search(raw):  # position wrapped: mass on the next line(s)
            for nxt in raws[i + 1:i + 3]:
                if CN_RE.search(nxt):
                    break
                raw = f"{raw} {nxt}"
                if UNIT_RE.search(nxt):
                    break
        cn_m, mass_m = CN_RE.search(raw), UNIT_RE.search(raw)
        if not cn_m or not mass_m or mass_m.start() < cn_m.start():
            continue
        desc = re.sub(r"^\s*\d{1,3}[.)]?\s+", "", raw[:cn_m.start()]).strip(" -|:")
        if not desc or re.match(r"(zwischen)?(summe|total|gesamt)", desc, re.I):
            continue
        lines.append({"description": desc, "cn": normalize_cn_text(cn_m.group(1)),
                      "net_mass_kg": parse_mass(mass_m.group(0)),
                      "origin": normalize_origin(raw[cn_m.end():mass_m.start()]), **meta})
    return lines


CSV_ALIASES = {  # compared without spaces, case and punctuation: "Netto (kg)" == "nettokg"
    "description": ["description", "beschreibung", "warenbezeichnung", "warenbeschreibung", "artikelbezeichnung",
                    "bezeichnung", "artikel", "item", "itemdescription", "goods", "product", "produkt", "text"],
    "cn": ["cn", "kn", "kncode", "hs", "hscode", "cncode", "zolltarifnr", "zolltarifnummer", "zolltarif",
           "warennummer", "tarifnummer", "taric", "commoditycode", "customscode"],
    "net_mass_kg": ["netmasskg", "nettokg", "nettogewicht", "nettogewichtkg", "netweightkg", "netweight",
                    "gewichtnettokg", "gewichtnetto", "nettomasse", "nettomassekg", "eigenmasse", "netmass"],
    "origin": ["origin", "ursprung", "ursprungsland", "herkunft", "herkunftsland", "countryoforigin", "coo"],
    "date": ["date", "datum", "invoicedate", "belegdatum", "rechnungsdatum", "lieferdatum"],
    "supplier": ["supplier", "lieferant", "seller", "verkäufer", "kreditor", "vendor"],
    "invoice": ["invoice", "rechnung", "invoiceno", "invoicenumber", "rechnungsnummer", "rechnungsnr", "belegnr",
                "belegnummer", "beleg"],
}


def _csv_key(c):
    return re.sub(r"[^a-z0-9äöü]", "", (c or "").strip().lower())


def extract_csv(path, name=None):
    """`path` may be a file path or a binary file-like object (then pass `name`)."""
    if hasattr(path, "read"):
        raw = path.read()
        raw = raw.decode("utf-8-sig") if isinstance(raw, bytes) else raw
    else:
        raw = Path(path).read_text(encoding="utf-8-sig")
    name = name or Path(getattr(path, "name", str(path))).name
    dialect = csv.Sniffer().sniff(raw.splitlines()[0], delimiters=",;\t")
    reader = csv.DictReader(raw.splitlines(), dialect=dialect)
    cols = {_csv_key(c): c for c in reader.fieldnames}
    pick = {f: next((cols[a] for a in al if a in cols), None) for f, al in CSV_ALIASES.items()}
    dc = dialect.delimiter == ";" or _decimal_comma(raw)  # ';' CSV = German Excel export, 17,5 = 17.5
    if not pick["description"] or not pick["net_mass_kg"]:
        raise ExtractionError(f"{name}: needs at least description and net mass columns")
    lines = []
    for r in reader:
        g = lambda f: (r.get(pick[f]) or "").strip() if pick[f] else ""
        mass = parse_number(g("net_mass_kg"), dc)
        if mass is None:
            continue
        lines.append({
            "description": g("description"),
            "cn": normalize_cn_text(g("cn")),
            "net_mass_kg": mass,
            "origin": normalize_origin(g("origin")),
            "date": parse_date(g("date")) if g("date") else None,
            "supplier": g("supplier") or None,
            "invoice": g("invoice") or name,
            "doc_type": "invoice",
            "file": name,
        })
    return lines


def extract_lines(path, name=None):
    """PDF or CSV (path or uploaded file object) -> list of invoice lines."""
    name = name or getattr(path, "name", str(path))
    suffix = Path(name).suffix.lower()
    if suffix == ".pdf":
        return extract_pdf(path, Path(name).name)
    if suffix in (".csv", ".txt"):
        return extract_csv(path, Path(name).name)
    raise ExtractionError(f"unsupported file type: {suffix}")


def read_documents(files):
    """Read several uploaded documents.

    `files` is a list of (path_or_file_object, name). Returns (imported, planned, errors):
    invoice lines, order-confirmation lines (planned imports, not yet imported) and
    error messages for documents that could not be read.
    """
    imported, planned, errors = [], [], []
    for f, name in files:
        try:
            for line in extract_lines(f, name=name):
                (planned if line.get("doc_type") == "order" else imported).append(line)
        except ExtractionError as e:
            errors.append(str(e))
        except Exception as e:  # broken or encrypted file: report, do not crash the UI
            errors.append(f"{name}: Datei nicht lesbar ({type(e).__name__})")
    return imported, planned, errors
