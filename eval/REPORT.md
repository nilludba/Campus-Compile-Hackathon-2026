# CBAM Helper — field test with 140 virtual importers

*28 Nov 2026. Everything here can be re-run: `python eval/companies.py && python eval/run_eval.py final && python eval/metrics.py`.*

## Key numbers for the pitch

| What | Number | How we know |
|---|---|---|
| Right answer to "do we need the CBAM authorisation this year?" | **60 of 60** fresh, unseen importers (1,001 invoice lines) | Round 3, generated after the fixes, first run |
| Same question, all three rounds | **140 of 140** importers | after the fixes |
| Before the field test | **62 %** right (round 3), 64 % over all 140 | same importers, code of 28 Nov 14:00 |
| Bugs found and fixed by the test | **10** | commits 7ee3d9d, 25ded87, 3be42fd + 9 regression tests |
| Invoice lines read correctly (CN code, net weight, origin) | **100 %** of 1,809 | after the fixes |
| Time from upload to answer on the site | **about 2 s** per company (1.8–2.4 s, 6 companies) | local run in the browser |
| Wrong decisions of typical shortcuts | **54** across 140 companies, CBAM Helper **0** | see below |
| Penalty risk when the supplier's seat is taken as origin | 10 of 140 companies miss their obligation: **€79,000–131,000** penalty each, on average | penalty €300–500 per t CO₂ on the whole year, Art. 26(2a) |
| Austria's steel and aluminium imports that come from inside the EU | **87 %** of net tonnes, Jan–Aug 2026 | Eurostat Comext |
| EU importers exempt below 50 t | **182,000 (≈ 91 %)** | European Commission, 20 Oct 2025 |

## What was tested

- **140 virtual Austrian importers**, 601 documents, 1,809 invoice lines, goods from **38 countries** (all invented).
- **9 document layouts**: German table with grid; English table without lines (header over two lines); free text; US invoice in lbs; weight only as "33,500 t"; gross and net weight; ERP CSV export with `;`; German table without lines; long English invoices with up to 13 positions.
- **Known pitfalls**, one test company each: EU origin; Chinese steel through a German trader; Swiss/Norwegian origin (Annex III); scrap and other excluded codes; open order that crosses 50 t; exactly 50.0 t and 50.1 t; invoices from 2025; gross vs net weight; lbs; missing CN codes; cement and fertiliser; the same file uploaded twice; Liechtenstein trader with Indian goods; Kosovo, Serbia, UK.
- **Ground truth** is written by hand per product (is the CN code in Annex I?) and per country (EU / Annex III?). It does not use the app's code.
- **Three rounds.** Round 1 found the bugs. Round 2 was a control set with two layouts never seen before; it found 3 more. Round 3 (60 companies, other seed) was generated after both rounds of fixes; its first run gave 60/60 right decisions. One small tonnage bug found there (a page footer read into the last position, 2 companies, decision unchanged) was fixed as well.

## Bugs found and fixed

1. Tables without ruling lines whose column header spans two lines were not read at all.
2. Descriptions wrapped onto extra rows were cut off.
3. Text-only invoices: a position wrapped over two lines was lost.
4. German "33,500 t" was read as 33,500 tonnes instead of 33.5 t (1,000 times too much).
5. ERP CSV exports with German column names (Belegnr, Zolltarifnr, Nettogewicht kg) were rejected.
6. CN hints: wire ropes and baking trays were suggested as CBAM goods; scrap, ferro-silicon and fertiliser had no hint.
7. Header "Goods / description" on two lines was not found; the wrong table reading was kept.
8. CN codes split over several text columns ("2523 | 29 | 00") were lost.
9. Country names wrapped or split over columns ("Bosnien und / Herzegowina") were lost.
10. A page footer was merged into the last position and its year read as a CN code.

## CBAM Helper vs typical shortcuts

The shortcuts get the **true** data (perfectly read), which is in their favour. Each one fails in one specific, predictable situation; how often depends on the mix of companies, so the counts show the pattern, not a market rate.

| Approach | Right decisions (140) | Missed obligation (penalty risk) | False alarm (authorisation, certificates for nothing) |
|---|---|---|---|
| "Count every steel/aluminium invoice" | 103 (74 %) | 0 | 37 |
| "Supplier seat = origin" (EU trader ⇒ no CBAM) | 130 (93 %) | 10 | 0 |
| "Only booked invoices, open orders not checked" | 133 (95 %) | 7 | 0 |
| **CBAM Helper** | **140 (100 %)** | **0** | **0** |

Penalty risk of the missed cases: supplier-seat shortcut €786k–1.31m in total (10 companies), open-orders shortcut €375k–625k (7 companies), computed with the app's EU default values and quarterly prices.

## Market numbers (sources below)

- 182,000 importers, about 91 % of all, are exempt below 50 t, yet they cover under 1 % of embedded emissions (0.87 % for Apr 2025–Mar 2026). Exempt does not mean safe: whoever crosses 50 t without authorisation pays €300–500 per t CO₂ on the whole year.
- Austria, Jan–Aug 2026: 662,000 t of iron, steel and aluminium (HS 72/73/76) from outside the EU, 4.39 million t from inside. **87 % of the tonnes are intra-EU** and never CBAM. Counting supplier invoices is therefore the most common way to get the number wrong.
- Austria imports 1.5 % of the EU's extra-EU steel and aluminium tonnes. **Estimate:** if importers are spread like tonnes, about 3,000 Austrian CBAM importers, about 2,700 of them under 50 t. No official Austrian count is published (BMF, WKO, AnEH checked). Say "estimate".
- 174,025 Austrian companies imported goods in 2024. So CBAM concerns roughly 2 % of Austrian importers, but all of them need to know their number.
- 80 % of companies used EU default values in the transition period (BusinessEurope survey, 180 replies). CBAM Helper works with exactly these values.

## What this test does not show (say it before the jury does)

- The invoices are generated, not real customer invoices. Real PDFs (scans, photos) can still fail; the app then sends them to the AI reader and marks them "please check".
- **Speed versus a person is not measured yet.** We measured the app (about 2 s). For a real "x times faster" number, do the stopwatch test below with one person and 15 minutes.
- The share of wrong decisions of the shortcuts depends on how often each pitfall occurs in the test mix.
- Default values only; real supplier emissions are not modelled.

## Stopwatch test: 15 minutes for a real speed number

1. Take `eval/invoices/T05_order_crosses` (3 PDFs: 2 invoices, 1 order confirmation).
2. Person A, without the app: decide whether the company needs the authorisation in 2026, and what the certificates would cost. Allowed: EUR-Lex Annex I, the Commission's default-value Excel, the quarterly price page. Start the stopwatch at "go" and stop it at the answer.
3. Person B uploads the same files to the site and reads the answer.
4. Note both times and whether both answers are right (truth: 41 t, with the order 53 t → authorisation needed before the order).
5. Report it as "In our test, one person needed X min; the site needed 2 s." That is a measured number.

## Sources

- European Commission, *Officially published: Simplifications for CBAM*, 20 Oct 2025 — https://taxation-customs.ec.europa.eu/news/officially-published-simplifications-carbon-border-adjustment-mechanism-cbam-2025-10-20_en
- ICAP, *EU adopts simplifications of CBAM rules* — https://icapcarbonaction.com/en/news/eu-adopts-simplifications-cbam-rules-ahead-compliance-phase-starting-2026
- Climease, *CBAM 50-tonne threshold* (0.87 % of emissions exempt, Apr 2025–Mar 2026), 11 Nov 2026 — https://climease.com/en/cbam-50-tonne-threshold/
- CBAM penalties, Art. 26(2a) — https://cbamguide.com/compliance/de-minimis/
- Eurostat Comext DS-045409, Austria and EU27 imports HS 72/73/76, Jan–Sep 2026 (updated 13 Nov 2026); raw data in `eval/data/eurostat_at_2026.json`
- Statistik Austria, *Außenhandel nach Unternehmensmerkmalen (TEC)*, 2024 — https://www.statistik.at/statistiken/internationaler-handel/internationaler-warenhandel/aussenhandel-nach-unternehmensmerkmalen-tec
- BusinessEurope, *CBAM implementation survey* (2024) — https://www.businesseurope.eu/wp-content/uploads/2025/02/2024-05_cbam_implementation_-_businesseurope_survey_results_and_recommendations-0c7-1.pdf

## Files

- `eval/companies.py` — generates the importers and their ground truth (seeds 2026, 7777, 31415)
- `eval/run_eval.py` — runs every company through the site's steps; `results_<set>.json`
- `eval/results_before_<set>.json` — same run with the code before the field test
- `eval/metrics.py` → `eval/metrics.json`, charts in `eval/charts/`
