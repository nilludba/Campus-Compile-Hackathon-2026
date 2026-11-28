"""Virtual importers for the CBAM Helper field test.

Writes fictional invoices (PDF in 6 layouts + CSV exports) for ~40 importers buying from suppliers in
30+ countries, and the ground truth for each one into eval/invoices/<company>/truth.json.

The ground truth is written by hand per product (is the CN code in Annex I of Reg. 2023/956?) and per
origin (EU / Annex III or not) - it does NOT call the app's code, so the test is independent of it.
All companies, people and numbers are invented.  Run:  python eval/companies.py
"""

import csv
import json
import random
import shutil
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path(__file__).resolve().parent / "invoices"
SEED = 2026

# CN code -> (description DE, description EN, in Annex I?)  - checked by hand against Annex I Reg. 2023/956
PRODUCTS = {
    "steel": [
        ("7208 51 20", "Grobblech warmgewalzt, S355, 20 mm", "Hot-rolled steel plate S355, 20 mm", True),
        ("7210 49 00", "Bandverzinktes Feinblech, Coils", "Hot-dip galvanised steel sheet, coils", True),
        ("7213 91 10", "Walzdraht 8 mm in Ringen", "Steel wire rod 8 mm in coils", True),
        ("7214 20 00", "Betonstahl B500B, Stäbe 12 mm", "Rebar B500B, 12 mm bars", True),
        ("7216 33 10", "HEB-Träger 200, S235JR", "HEB beams 200, S235JR", True),
        ("7219 33 10", "Edelstahlblech kaltgewalzt 1.4301", "Cold-rolled stainless sheet 304", True),
        ("7304 19 10", "Nahtlose Leitungsrohre", "Seamless line pipe", True),
        ("7306 30 77", "Geschweißte Stahlrohre, verzinkt", "Welded steel tubes, galvanised", True),
        ("7308 90 98", "Stahlkonstruktionsteile, geschweißt", "Welded structural steel parts", True),
        ("7318 15 88", "Sechskantschrauben M16x60, 8.8", "Hex bolts M16x60 grade 8.8", True),
        ("7326 90 98", "Stahl-Montagewinkel, gestanzt", "Pressed steel mounting brackets", True),
        ("7202 11 20", "Ferromangan, > 2 % C", "Ferro-manganese, > 2 % carbon", True),
    ],
    "steel_out": [  # iron/steel products NOT in Annex I
        ("7204 41 10", "Stahlschrott, Drehspäne", "Steel scrap, turnings", False),
        ("7202 21 00", "Ferrosilicium, > 55 % Si", "Ferro-silicon, > 55 % Si", False),
        ("7317 00 80", "Drahtstifte 3,1x80 mm", "Wire nails 3.1x80 mm", False),
        ("7323 93 10", "Kochtöpfe aus Edelstahl", "Stainless steel cooking pots", False),
        ("7312 10 98", "Drahtseile aus Stahl", "Steel wire ropes", False),
        ("7325 99 10", "Gussteile aus Temperguss", "Malleable cast iron parts", False),
    ],
    "alu": [
        ("7601 10 00", "Aluminium in Rohform, Masseln", "Unwrought aluminium ingots", True),
        ("7604 29 90", "Alu-Strangpressprofile EN AW-6060", "Aluminium extrusions EN AW-6060", True),
        ("7606 12 99", "Aluminiumbleche 3 mm, 5754", "Aluminium sheets 3 mm, 5754", True),
        ("7608 20 81", "Aluminiumrohre, gezogen", "Drawn aluminium tubes", True),
        ("7610 90 90", "Alu-Fassadenelemente", "Aluminium facade elements", True),
        ("7616 99 10", "Aluminium-Halteplatten, gestanzt", "Aluminium mounting plates, stamped", True),
    ],
    "alu_out": [
        ("7602 00 90", "Aluminiumschrott", "Aluminium scrap", False),
        ("7615 10 80", "Backbleche aus Aluminium", "Aluminium baking trays", False),
    ],
    "cement": [("2523 29 00", "Portlandzement CEM I 42,5", "Portland cement CEM I 42.5", True)],
    "fert": [("3102 10 10", "Harnstoff, Düngemittel", "Urea fertiliser", True),
             ("3105 60 00", "Düngemittel mit Phosphor und Kalium", "Fertiliser with phosphorus and potassium", False)],
    "other": [
        ("8481 80 85", "Kugelhähne DN25, Messing", "Brass ball valves DN25", False),
        ("8302 10 00", "Scharniere aus Messing", "Brass hinges", False),
        ("3926 90 97", "Kunststoff-Abstandhalter", "Plastic spacers", False),
        ("8544 49 93", "Kupferkabel isoliert", "Insulated copper cable", False),
    ],
}

# origin code -> (name DE, name EN, outside CBAM because EU / Annex III?)
COUNTRIES = {
    "TR": ("Türkei", "Turkey", False), "CN": ("China", "China", False), "IN": ("Indien", "India", False),
    "UA": ("Ukraine", "Ukraine", False), "GB": ("Vereinigtes Königreich", "United Kingdom", False),
    "US": ("Vereinigte Staaten", "United States", False), "KR": ("Südkorea", "South Korea", False),
    "JP": ("Japan", "Japan", False), "VN": ("Vietnam", "Vietnam", False), "BR": ("Brasilien", "Brazil", False),
    "ZA": ("Südafrika", "South Africa", False), "EG": ("Ägypten", "Egypt", False),
    "RS": ("Serbien", "Serbia", False), "BA": ("Bosnien und Herzegowina", "Bosnia and Herzegovina", False),
    "KZ": ("Kasachstan", "Kazakhstan", False), "MX": ("Mexiko", "Mexico", False),
    "TW": ("Taiwan", "Taiwan", False), "TH": ("Thailand", "Thailand", False),
    "ID": ("Indonesien", "Indonesia", False), "AE": ("Vereinigte Arabische Emirate", "United Arab Emirates", False),
    "MA": ("Marokko", "Morocco", False), "XK": ("Kosovo", "Kosovo", False), "MY": ("Malaysia", "Malaysia", False),
    "CA": ("Kanada", "Canada", False), "AZ": ("Aserbaidschan", "Azerbaijan", False),
    # outside CBAM
    "DE": ("Deutschland", "Germany", True), "IT": ("Italien", "Italy", True), "SI": ("Slowenien", "Slovenia", True),
    "CZ": ("Tschechien", "Czech Republic", True), "PL": ("Polen", "Poland", True), "HU": ("Ungarn", "Hungary", True),
    "NL": ("Niederlande", "Netherlands", True), "ES": ("Spanien", "Spain", True), "SK": ("Slowakei", "Slovakia", True),
    "CH": ("Schweiz", "Switzerland", True), "NO": ("Norwegen", "Norway", True), "IS": ("Island", "Iceland", True),
    "LI": ("Liechtenstein", "Liechtenstein", True),
}
THIRD = [c for c, v in COUNTRIES.items() if not v[2]]
OUTSIDE = [c for c, v in COUNTRIES.items() if v[2]]
CITY = {"TR": "Gebze", "CN": "Tianjin", "IN": "Pune", "UA": "Dnipro", "GB": "Sheffield", "US": "Pittsburgh",
        "KR": "Pohang", "JP": "Osaka", "VN": "Hai Phong", "BR": "Belo Horizonte", "ZA": "Vanderbijlpark",
        "EG": "Suez", "RS": "Smederevo", "BA": "Zenica", "KZ": "Temirtau", "MX": "Monterrey", "TW": "Kaohsiung",
        "TH": "Rayong", "ID": "Cilegon", "AE": "Abu Dhabi", "MA": "Casablanca", "XK": "Prishtina", "MY": "Johor",
        "CA": "Hamilton", "AZ": "Sumqayit", "DE": "Duisburg", "IT": "Brescia", "SI": "Jesenice", "CZ": "Ostrava",
        "PL": "Katowice", "HU": "Dunaújváros", "NL": "IJmuiden", "ES": "Bilbao", "SK": "Košice", "CH": "Zürich",
        "NO": "Mo i Rana", "IS": "Reykjavík", "LI": "Vaduz"}

IMPORTERS = [  # (name, city) - all invented
    ("Metallbau Steiner GmbH", "Wolfsberg"), ("Schlosserei Pichler e.U.", "Spittal an der Drau"),
    ("Stahlbau Hofer GmbH", "Wels"), ("Alutec Brunner KG", "Dornbirn"), ("Fenster Huber GmbH", "St. Pölten"),
    ("Baustoffe Leitner GmbH", "Villach"), ("Agrar Wimmer GmbH", "Tulln"), ("Zaunbau Gruber & Söhne OG", "Feldkirchen"),
    ("Edelstahl Moser GmbH", "Salzburg"), ("Kranbau Egger AG", "Leoben"), ("Hallenbau Lang GmbH", "Ried im Innkreis"),
    ("Werkzeug Fuchs GmbH", "Steyr"), ("Treppen Wolf e.U.", "Klagenfurt"), ("Fassaden Schmid GmbH", "Graz"),
    ("Rohrtechnik Berger GmbH", "Linz"), ("Gerüstbau Mayer GmbH", "Wiener Neustadt"),
    ("Anlagenbau Weber GmbH", "Kapfenberg"), ("Solarträger Bauer GmbH", "Eisenstadt"),
    ("Metallhandel Koller GmbH", "Innsbruck"), ("Schrauben Wagner GmbH", "Amstetten"),
    ("Gastro-Ausstatter Haas GmbH", "Wien"), ("Landtechnik Riegler GmbH", "Gmunden"),
    ("Stahlhandel Ortner GmbH", "Bruck an der Mur"), ("Hütten-Bedarf Kern GmbH", "Linz"),
    ("Profil-Center Lechner GmbH", "Bregenz"), ("Bewehrung Aigner GmbH", "Wien"),
    ("Möbelbeschläge Pölzl GmbH", "Hartberg"), ("Seiltechnik Strobl GmbH", "Zell am See"),
    ("Kühltechnik Brandstätter GmbH", "Krems"), ("Containerbau Winkler GmbH", "Enns"),
]

LAYOUTS = ["grid_de", "plain_en", "text_en", "lbs_us", "tonnes_de", "gross_net_de", "csv_de"]
HOLDOUT_LAYOUTS = ["plain_de", "long_en"]  # only in the hold-out set: never seen while fixing bugs


def de_num(x, dec=1):
    return f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def en_num(x, dec=1):
    return f"{x:,.{dec}f}"


def fonts():
    p = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    pdfmetrics.registerFont(TTFont("DejaVu", str(p)))
    pdfmetrics.registerFont(TTFont("DejaVu-Bold", str(p.with_name("DejaVuSans-Bold.ttf"))))
    return "DejaVu", "DejaVu-Bold"


R, B = fonts()
ST = ParagraphStyle("n", fontName=R, fontSize=8.5, leading=11)
HD = ParagraphStyle("h", fontName=B, fontSize=14, leading=18)
TH = ParagraphStyle("th", fontName=B, fontSize=8, leading=10)


def _header(inv, en):
    k = inv["kind_en"] if en else inv["kind_de"]
    lab = (("No.", "Date", "Seller", "Buyer", "Incoterms") if en
           else ("Rechnungs-Nr.", "Datum", "Lieferant", "Empfänger", "Lieferbedingung"))
    return [Paragraph(inv["supplier"], HD), Paragraph(inv["supplier_address"], ST), Spacer(1, 6 * mm),
            Paragraph(f"<font name='{B}'>{k}</font>", ParagraphStyle("k", parent=ST, fontSize=12, leading=15)),
            Spacer(1, 2 * mm),
            Paragraph(f"{lab[0]}: {inv['number']}", ST), Paragraph(f"{lab[1]}: {inv['date_txt']}", ST),
            Paragraph(f"{lab[2]}: {inv['supplier']}", ST), Paragraph(f"{lab[3]}: {inv['buyer']}", ST),
            Paragraph(f"{lab[4]}: {inv['incoterm']}", ST), Spacer(1, 5 * mm)]


def write_pdf(inv, path):
    lay = inv["layout"]
    en = lay in ("plain_en", "text_en", "lbs_us", "long_en")
    doc = SimpleDocTemplate(str(path), pagesize=letter if lay == "lbs_us" else A4, leftMargin=16 * mm,
                            rightMargin=16 * mm, topMargin=14 * mm, bottomMargin=14 * mm)
    story = _header(inv, en)
    L = inv["lines"]
    cname = lambda c: COUNTRIES[c][1 if en else 0]
    if lay == "text_en":
        for i, l in enumerate(L, 1):
            story.append(Paragraph(f"{i}. {l['desc']} - HS code {l['cn'] or 'n/a'} - Country of origin: "
                                   f"{cname(l['origin'])} - Net weight {en_num(l['kg'])} kg - "
                                   f"Amount USD {en_num(l['value'], 2)}", ST))
            story.append(Spacer(1, 2 * mm))
    else:
        if lay == "grid_de":
            head = ["Pos.", "Beschreibung", "KN-Code", "Ursprung", "Menge", "Netto kg", "Betrag EUR"]
            row = lambda i, l: [str(i), Paragraph(l["desc"], ST), l["cn"] or "", cname(l["origin"]), l["qty"],
                                de_num(l["kg"]), de_num(l["value"], 2)]
        elif lay == "plain_de":
            head = ["Pos", "Artikel / Bezeichnung", "Warennummer", "Herkunft", "Stück", "Gewicht netto kg", "Wert EUR"]
            row = lambda i, l: [str(i), Paragraph(l["desc"], ST), l["cn"] or "", cname(l["origin"]), l["qty"],
                                de_num(l["kg"], 2), de_num(l["value"], 2)]
        elif lay == "long_en":
            head = ["#", "Goods description", "Commodity code", "Origin", "Packages", "Net kg", "Gross kg", "Total EUR"]
            row = lambda i, l: [str(i), Paragraph(l["desc"], ST), l["cn"] or "", cname(l["origin"]), l["qty"],
                                en_num(l["kg"], 2), en_num(l["kg"] * 1.04, 2), en_num(l["value"], 2)]
        elif lay == "plain_en":
            head = ["Item", "Description of goods", "HS Code", "Country of Origin", "Qty", "Net Weight (kg)", "Amount USD"]
            row = lambda i, l: [str(i), Paragraph(l["desc"], ST), l["cn"] or "", cname(l["origin"]), l["qty"],
                                en_num(l["kg"]), en_num(l["value"], 2)]
        elif lay == "lbs_us":
            head = ["Line", "Description", "HTS / HS", "Origin", "Pieces", "Weight / Lbs", "Value USD"]
            row = lambda i, l: [str(i), Paragraph(l["desc"], ST), l["cn"] or "", cname(l["origin"]), l["qty"],
                                en_num(l["kg"] / 0.45359237, 0), en_num(l["value"], 2)]
        elif lay == "tonnes_de":
            head = ["Pos.", "Warenbeschreibung", "Zolltarifnummer", "Ursprungsland", "Menge", "Betrag EUR"]
            row = lambda i, l: [str(i), Paragraph(l["desc"], ST), l["cn"] or "", cname(l["origin"]),
                                f"{de_num(l['kg'] / 1000, 3)} t", de_num(l["value"], 2)]
        else:  # gross_net_de
            head = ["Pos.", "Beschreibung", "KN-Code", "Ursprung", "Brutto kg", "Netto kg", "Betrag EUR"]
            row = lambda i, l: [str(i), Paragraph(l["desc"], ST), l["cn"] or "", cname(l["origin"]),
                                de_num(l["kg"] * 1.06), de_num(l["kg"]), de_num(l["value"], 2)]
        rows = [[Paragraph(h, TH) for h in head]] + [row(i, l) for i, l in enumerate(L, 1)]
        t = Table(rows, repeatRows=1)
        style = [("FONTNAME", (0, 0), (-1, -1), R), ("FONTSIZE", (0, 0), (-1, -1), 8), ("VALIGN", (0, 0), (-1, -1), "TOP")]
        if lay in ("grid_de", "gross_net_de", "tonnes_de"):
            style += [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9AA7B4")),
                      ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF4"))]
        else:
            style += [("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.black)]
        t.setStyle(TableStyle(style))
        story.append(t)
    story += [Spacer(1, 8 * mm), Paragraph("Fictional test invoice - CBAM Helper field test, AAU Hackathon 2026." if en
                                           else "Fiktive Testrechnung – CBAM Helper Feldtest, AAU Hackathon 2026.", ST)]
    doc.build(story)


def write_csv(invs, path):
    """ERP export as many Austrian SMEs have it: semicolon, German decimals, German headers."""
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Belegnr", "Datum", "Lieferant", "Artikelbezeichnung", "Zolltarifnr", "Ursprung", "Nettogewicht kg"])
        for inv in invs:
            for l in inv["lines"]:
                w.writerow([inv["number"], inv["date_txt"], inv["supplier"], l["desc"], l["cn"] or "",
                            l["origin"], de_num(l["kg"])])


def truth_line(l, inv):
    in_scope = l["annex"] and not COUNTRIES[l["origin"]][2]
    return {"invoice": inv["number"], "cn": l["cn_true"], "origin": l["origin"], "kg": l["kg"],
            "annex": l["annex"], "cbam": in_scope, "doc": inv["doc"], "year": inv["year"],
            "supplier_country": inv["supplier_country"], "cn_on_invoice": bool(l["cn"])}


class Gen:
    def __init__(self, rnd):
        self.r = rnd
        self.n = 0

    def line(self, group, origin, kg, cn_missing=False):
        cn, de, en, annex = self.r.choice(PRODUCTS[group])
        return {"cn": None if cn_missing else cn, "cn_true": cn, "desc_de": de, "desc_en": en, "annex": annex,
                "origin": origin, "kg": round(kg, 1), "qty": f"{self.r.randint(2, 60)} pcs",
                "value": round(kg * self.r.uniform(0.6, 4.0), 2)}

    def invoice(self, sup_country, lines, month, layout, doc="invoice", year=2026, buyer="", trader=None):
        self.n += 1
        en = layout in ("plain_en", "text_en", "lbs_us", "long_en")
        day = self.r.randint(1, 28)
        seat = trader or sup_country
        name = f"{CITY[seat]} {self.r.choice(['Steel', 'Metal', 'Profile', 'Alloys', 'Trading'])} " \
               f"{self.r.choice(['Ltd.', 'Co., Ltd.', 'Inc.', 'GmbH', 'S.p.A.', 'A.Ş.', 'd.o.o.'])}"
        for l in lines:
            l["desc"] = l["desc_en"] if en else l["desc_de"]
        return {"layout": layout, "doc": doc, "year": year, "number": f"{seat}-{year}-{self.n:04d}",
                "kind_de": "Auftragsbestätigung" if doc == "order" else "Handelsrechnung",
                "kind_en": "Order Confirmation" if doc == "order" else "Commercial Invoice",
                "date_txt": (f"{['January','February','March','April','May','June','July','August','September','October','November','December'][month-1]} {day}, {year}"
                             if layout == "lbs_us" else f"{day:02d}/{month:02d}/{year}" if en else f"{day:02d}.{month:02d}.{year}"),
                "supplier": name, "supplier_country": seat,
                "supplier_address": f"Industrial Zone {self.r.randint(1, 40)}, {CITY[seat]}, {COUNTRIES[seat][1 if en else 0]}",
                "buyer": buyer, "incoterm": self.r.choice(["DAP", "CIF Koper", "FCA", "EXW", "CIF Triest"]),
                "lines": lines}


def build_holdout(seed=7777, n=40):
    """Hold-out set: different seed, sizes and the two layouts never used while fixing the parser."""
    rnd = random.Random(seed)
    g = Gen(rnd)
    companies = []
    for k in range(n):
        n_, c = IMPORTERS[(k * 7) % len(IMPORTERS)]
        b = f"{n_}, {c}, Österreich"
        target = rnd.choice([rnd.uniform(3, 40), rnd.uniform(40, 50), rnd.uniform(50, 65), rnd.uniform(65, 250)])
        invs, rest = [], target * 1000
        for j in range(rnd.randint(1, 6)):
            origin = rnd.choice(THIRD)
            kg = rest if j == 5 else rest * rnd.uniform(.2, .6)
            rest -= kg
            lines = [g.line(rnd.choice(["steel", "steel", "alu", "cement"]), origin, kg)]
            for _ in range(rnd.choice([0, 0, 1, 2, 12])):  # sometimes a long invoice with many small items
                lines.append(g.line(rnd.choice(["other", "steel_out", "alu_out", "steel", "alu"]), origin, rnd.uniform(50, 2500)))
            lay = rnd.choice(LAYOUTS[:-1] + HOLDOUT_LAYOUTS * 3)
            if len(lines) > 6:
                lay = "long_en"
            invs.append(g.invoice(origin, lines, rnd.randint(1, 10), lay, buyer=b,
                                  trader=rnd.choice(OUTSIDE) if rnd.random() < .15 else None))
        for _ in range(rnd.choice([0, 0, 1, 2])):  # EU / Annex III purchases
            eo = rnd.choice(OUTSIDE)
            invs.append(g.invoice(eo, [g.line(rnd.choice(["steel", "alu"]), eo, rnd.uniform(2000, 40000))],
                                  rnd.randint(1, 10), rnd.choice(["plain_de", "grid_de", "long_en"]), buyer=b))
        if rnd.random() < .3:
            o = rnd.choice(THIRD)
            invs.append(g.invoice(o, [g.line(rnd.choice(["steel", "alu"]), o, rnd.uniform(2000, 20000))], 11,
                                  rnd.choice(["grid_de", "plain_de"]), doc="order", buyer=b))
        companies.append({"id": f"{'F' if seed == 31415 else 'H'}{k + 1:02d}", "profile": "Kontrollgruppe (nicht zum Bugfixen benutzt)",
                          "invoices": invs, "traps": ["holdout"], "note": f"Ziel ca. {target:.0f} t"})
    return companies


def build():
    rnd = random.Random(SEED)
    g = Gen(rnd)
    companies = []

    def company(cid, profile, invoices, traps, note):
        companies.append({"id": cid, "profile": profile, "invoices": invoices, "traps": traps, "note": note})

    def buyer(i):
        n, c = IMPORTERS[i % len(IMPORTERS)]
        return f"{n}, {c}, Österreich"

    # --- 1) hand-made trap companies: each one targets one known pitfall -------------------------
    b = buyer(0)
    company("T01_eu_supplier_only", "Bezieht Stahl nur aus Deutschland und Italien", [
        g.invoice("DE", [g.line("steel", "DE", 22000), g.line("steel", "DE", 18000)], 3, "grid_de", buyer=b),
        g.invoice("IT", [g.line("steel", "IT", 25000)], 7, "grid_de", buyer=b)],
        ["eu_origin"], "65 t Stahl, aber alles EU-Ursprung -> kein CBAM")
    b = buyer(1)
    company("T02_cn_via_german_trader", "Chinesischer Stahl über deutschen Händler", [
        g.invoice("CN", [g.line("steel", "CN", 31000)], 4, "grid_de", buyer=b, trader="DE"),
        g.invoice("CN", [g.line("steel", "CN", 26000)], 9, "plain_en", buyer=b, trader="DE")],
        ["trader_seat_eu"], "Händler sitzt in DE, Ursprung CN -> CBAM, 57 t")
    b = buyer(2)
    company("T03_swiss_norway_origin", "Alu aus Norwegen und Schweiz", [
        g.invoice("NO", [g.line("alu", "NO", 30000)], 2, "plain_en", buyer=b),
        g.invoice("CH", [g.line("alu", "CH", 28000)], 6, "grid_de", buyer=b)],
        ["annex_iii"], "58 t Alu, Anhang III -> kein CBAM")
    b = buyer(3)
    company("T04_scrap_and_exclusions", "Schrott, Ferrosilicium, Nägel aus der Ukraine", [
        g.invoice("UA", [{**g.line("steel_out", "UA", 30000)}, g.line("steel_out", "UA", 15000)], 3, "plain_en", buyer=b),
        g.invoice("UA", [g.line("steel", "UA", 9000), g.line("alu_out", "UA", 12000)], 8, "grid_de", buyer=b)],
        ["annex_exclusions"], "nur 9 t echte CBAM-Ware")
    b = buyer(4)
    company("T05_order_crosses", "41 t gebucht, Auftrag über 12 t offen", [
        g.invoice("TR", [g.line("steel", "TR", 20000), g.line("steel", "TR", 6000)], 2, "grid_de", buyer=b),
        g.invoice("CN", [g.line("alu", "CN", 15000)], 6, "plain_en", buyer=b),
        g.invoice("CN", [g.line("alu", "CN", 12000)], 11, "grid_de", doc="order", buyer=b)],
        ["order_crosses"], "Rechnungen 41 t, mit Auftrag 53 t")
    b = buyer(5)
    company("T06_exactly_50", "Genau 50,0 t", [
        g.invoice("IN", [g.line("steel", "IN", 25000)], 3, "grid_de", buyer=b),
        g.invoice("IN", [g.line("steel", "IN", 25000)], 9, "grid_de", buyer=b)],
        ["boundary_50"], "50,0 t = nicht über 50 t -> befreit")
    b = buyer(6)
    company("T07_just_over_50", "50,1 t", [
        g.invoice("IN", [g.line("steel", "IN", 25000)], 3, "grid_de", buyer=b),
        g.invoice("IN", [g.line("steel", "IN", 25100)], 9, "grid_de", buyer=b)],
        ["boundary_50"], "50,1 t -> pflichtig")
    b = buyer(7)
    company("T08_previous_year", "Rechnungen aus 2025 und 2026", [
        g.invoice("TR", [g.line("steel", "TR", 40000)], 11, "grid_de", year=2025, buyer=b),
        g.invoice("TR", [g.line("steel", "TR", 30000)], 4, "grid_de", buyer=b)],
        ["other_year"], "nur 30 t in 2026")
    b = buyer(8)
    company("T09_gross_vs_net", "Rechnung mit Brutto- und Nettogewicht", [
        g.invoice("KR", [g.line("steel", "KR", 24000), g.line("steel", "KR", 23500)], 5, "gross_net_de", buyer=b)],
        ["gross_net"], "Netto 47,5 t (befreit), brutto 50,4 t (wäre pflichtig)")
    b = buyer(9)
    company("T10_lbs_invoice", "US-Lieferant, Gewicht in Pfund", [
        g.invoice("US", [g.line("steel", "US", 18000), g.line("alu", "US", 9000)], 6, "lbs_us", buyer=b)],
        ["lbs"], "27 t, angegeben in lbs")
    b = buyer(10)
    company("T11_tonnes_in_quantity", "Gewicht nur als Menge in t", [
        g.invoice("BA", [g.line("steel", "BA", 33500), g.line("steel", "BA", 21250)], 7, "tonnes_de", buyer=b)],
        ["tonnes"], "54,75 t -> pflichtig")
    b = buyer(11)
    company("T12_missing_cn", "Rechnung ohne Zolltarifnummern", [
        g.invoice("VN", [g.line("steel", "VN", 14000, cn_missing=True), g.line("other", "VN", 800, cn_missing=True)],
                  5, "plain_en", buyer=b)],
        ["missing_cn"], "14 t CBAM-Ware ohne KN-Code")
    b = buyer(12)
    company("T13_text_only", "Rechnung ohne Tabelle (Fließtext)", [
        g.invoice("ZA", [g.line("steel", "ZA", 12000), g.line("alu", "ZA", 7000)], 4, "text_en", buyer=b)],
        ["text_layout"], "19 t")
    b = buyer(13)
    company("T14_cement_fertiliser", "Zement aus Ägypten, Dünger aus Marokko", [
        g.invoice("EG", [g.line("cement", "EG", 38000)], 3, "plain_en", buyer=b),
        g.invoice("MA", [{**g.line("fert", "MA", 9000)}], 6, "plain_en", buyer=b)],
        ["other_sectors"], "Zement + Dünger zählen zur 50-t-Schwelle")
    b = buyer(14)
    company("T15_duplicate_upload", "Dieselbe Rechnung zweimal hochgeladen", [
        g.invoice("CN", [g.line("alu", "CN", 21000)], 5, "grid_de", buyer=b)],
        ["duplicate"], "21 t, Datei doppelt hochgeladen")
    companies[-1]["duplicate_file"] = True
    b = buyer(15)
    company("T16_liechtenstein_trader_indian_origin", "Liechtensteiner Händler, Ware aus Indien", [
        g.invoice("IN", [g.line("steel", "IN", 28000)], 3, "grid_de", buyer=b, trader="LI"),
        g.invoice("IN", [g.line("steel", "IN", 27000)], 10, "grid_de", buyer=b, trader="LI")],
        ["trader_seat_annex_iii"], "Sitz LI, Ursprung IN -> CBAM, 55 t")
    b = buyer(16)
    company("T17_csv_export", "ERP-Export als CSV (Semikolon)", [
        g.invoice("TR", [g.line("steel", "TR", 17000), g.line("steel_out", "TR", 5000)], 2, "csv_de", buyer=b),
        g.invoice("CN", [g.line("alu", "CN", 13000)], 8, "csv_de", buyer=b)],
        ["csv"], "30 t CBAM")
    b = buyer(17)
    company("T18_kosovo_serbia_uk", "Westbalkan und UK (keine EU)", [
        g.invoice("XK", [g.line("steel", "XK", 15000)], 2, "grid_de", buyer=b),
        g.invoice("RS", [g.line("steel", "RS", 20000)], 5, "grid_de", buyer=b),
        g.invoice("GB", [g.line("steel", "GB", 18000)], 9, "plain_en", buyer=b)],
        ["non_eu_europe"], "53 t, alles CBAM")

    # --- 2) random importers: realistic mixes, sizes across the threshold ----------------------
    targets = [8, 15, 22, 30, 36, 42, 46, 48, 49.5, 52, 55, 60, 70, 85, 120, 180, 26, 44, 51, 95, 12, 38]
    for k, target in enumerate(targets):
        b = buyer(18 + k)
        n_inv = rnd.randint(2, 5)
        cbam_kg = target * 1000
        shares = [rnd.random() + .2 for _ in range(n_inv)]
        invs = []
        for j, s in enumerate(shares):
            origin = rnd.choice(THIRD)
            group = rnd.choice(["steel", "steel", "alu"])
            kg = cbam_kg * s / sum(shares)
            lines = [g.line(group, origin, kg)]
            if rnd.random() < .45:  # non-CBAM side items on the same invoice
                lines.append(g.line(rnd.choice(["other", "steel_out", "alu_out"]), origin, rnd.uniform(200, 6000)))
            invs.append(g.invoice(origin, lines, rnd.randint(1, 10), rnd.choice(LAYOUTS[:-1]), buyer=b))
        if rnd.random() < .5:  # EU purchases on top - must not count
            eo = rnd.choice(OUTSIDE)
            invs.append(g.invoice(eo, [g.line(rnd.choice(["steel", "alu"]), eo, rnd.uniform(5000, 30000))],
                                  rnd.randint(1, 10), rnd.choice(["grid_de", "plain_en"]), buyer=b))
        if rnd.random() < .35:  # open order
            o = rnd.choice(THIRD)
            invs.append(g.invoice(o, [g.line("steel", o, rnd.uniform(3000, 15000))], 11, "grid_de", doc="order", buyer=b))
        company(f"R{k + 1:02d}", f"Zufälliger Importeur, Ziel {target} t", invs, ["random_mix"], f"{target} t aus Drittstaaten")
    return companies


def write(companies, out=OUT):
    if out.exists():
        shutil.rmtree(out)
    for c in companies:
        d = out / c["id"]
        d.mkdir(parents=True)
        files, truth_lines = [], []
        csv_invs = [i for i in c["invoices"] if i["layout"] == "csv_de"]
        for i, inv in enumerate(c["invoices"], 1):
            for l in inv["lines"]:
                truth_lines.append(truth_line(l, inv))
            if inv["layout"] == "csv_de":
                continue
            name = f"{i:02d}_{inv['doc']}_{inv['supplier_country']}_{inv['layout']}.pdf"
            write_pdf(inv, d / name)
            files.append(name)
        if csv_invs:
            write_csv(csv_invs, d / "erp_export.csv")
            files.append("erp_export.csv")
        if c.get("duplicate_file"):
            shutil.copy(d / files[0], d / ("copy_of_" + files[0]))
            files.append("copy_of_" + files[0])
        y26 = [t for t in truth_lines if t["year"] == 2026]
        imported_t = sum(t["kg"] for t in y26 if t["cbam"] and t["doc"] == "invoice") / 1000
        planned_t = sum(t["kg"] for t in y26 if t["cbam"] and t["doc"] == "order") / 1000
        truth = {"id": c["id"], "profile": c["profile"], "note": c["note"], "traps": c["traps"], "files": files,
                 "lines": truth_lines, "imported_t": round(imported_t, 3), "planned_t": round(planned_t, 3),
                 "obliged_now": imported_t > 50, "obliged_with_orders": imported_t + planned_t > 50}
        (d / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(companies)} companies written to {out}")


if __name__ == "__main__":
    write(build())
    write(build_holdout(), OUT.parent / "holdout")
    write(build_holdout(seed=31415, n=60), OUT.parent / "final")  # fresh set, run once after all fixes
