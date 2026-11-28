# Jury questions and answers (criteria: Creativity · User interaction · Problem fit)

Short answers, max 2 sentences each. Numbers: `demo/demo_script.md`, sources: `data/market_facts.md`.

## Creativity of the solution

**"Isn't this just ChatGPT with a PDF upload?"**
No. The AI only reads invoices and explains; Annex I, the 50 t threshold, every euro and the risk score are computed by deterministic code with about 200 tests — you can run them in the app (“Wie prüfen wir uns selbst?”).

**"What is new compared to existing CBAM tools?"**
CBAM tools (CBAMBOO, CBAM Desk, PwC €990/month, Dubrink €1,990/year) help you *report* once you are in scope; CBAMBOO's own review tells importers near 50 t to look elsewhere. We help exactly them: PDF invoices in, “this order takes you over 50 t” with € per option, a risk check per invoice before anything is declared, the Austrian AnEH procedure — free.

**"But X already checks the 50 t threshold / origin exemptions."**
True, single features exist (e.g. Apify “CBAM Report Helper” works on prepared shipment data). Nobody we found combines invoice PDFs, a decision before the order, a per-invoice risk check and the Austrian procedure for the small importer — and we say “in public product descriptions”, not “nobody in the world”.

**"What does the risk check find that a report doesn't?"**
Problems *before* the declaration: a steel item without CN code, a weight missing, a Turkish seller with German origin (keep the proof of origin), a Swiss trader with Chinese steel (still CBAM), DDP (who is the declarant?), the same invoice uploaded twice. Each finding has fixed points, the score is their sum — the AI only rewords them.

**"How fast and how reliable is it?"**
Measured 28.11.: our parser read 19 of 19 test invoices (100 %), median 0.02 s per invoice; on the live site the result appears in under 10 s after upload. Six manual look-ups per invoice line (TARIC, Annex I, origin rule, EC table, quarter price, 50 t sum) become zero. We don't claim "x % faster than a human" — nobody has measured the manual time.

**"What if the AI misreads a CN code?"**
The extraction is rule-based (pdfplumber), not guessed; if a code is missing the app proposes one from the description, shows its confidence and the user confirms with one click. Everything after that is tested code.

## Quality of user interaction

**"Who is the user and can he really use it?"**
A workshop owner with no customs knowledge: result in one sentence first ("Careful: 41 of 50 t"), three steps, PDFs instead of codes, plain language, German/English, a risk score per invoice with what to do next.

**"How does he know the number is right?"**
Every line shows its formula (tonnes × EU default value × quarter price) and links to the Commission's table and EUR-Lex.

**"What does he walk away with?"**
Three files: a PDF report with sources, a letter to the supplier asking for real emission data, and the AnEH application checklist.

## Problem fit & practical impact

**"How big is the problem?"**
About 200,000 EU importers of CBAM goods; 182,000 are exempt only as long as they stay under 50 t (European Commission). Above it, without authorisation, the fine is €300–500 per tonne of CO₂ on the whole year.

**"Did you talk to real users?"**
We spoke to a small metalworking shop (Schlosserei) in Villach: they had heard of CBAM but hadn't really looked into it, their project manager is the one who deals with it, and they found the tool useful. One conversation is not a market study, and we know that. So we also tested against reality.
First, real data: invoices from the internet, a real steel invoice from Azerbaijan, and 140 virtual importers whose correct answers we wrote by hand. That found 10 bugs our own demo files had hidden; now 140 of 140 decisions are right.
Second, the problem is in official numbers: 182,000 EU importers are exempt only while they stay under 50 t, and 87 % of Austria's steel and aluminium tonnes come from inside the EU, which is exactly where people miscount. In our test, the shortcut "supplier country = origin" misses the obligation for 10 of 140 companies, €79,000–131,000 penalty each.
Next step: interviews with Carinthian metal shops and customs brokers. The tool is free and online, so they can try it today.
*(Conversation of 27 Nov, retold, not a word-for-word quote, so no quotation marks. Add more conversations the same way, real ones only.)*

**"What is the practical impact for Herr Gruber?"**
One order decides between €0, about €19,000 of certificates or a €72,000–121,000 fine — and he sees it before ordering, not after customs.

**"Isn't option A (deliver in January) just dodging the law?"**
Planning a real delivery date is legal; artificially splitting shipments to stay under 50 t is not, and the app says so.

**"Why Austria?"**
Customs authority, application process and language are national; we built the AnEH checklist from the BMF guide. The rules themselves are EU-wide, so other countries need only a new checklist.

## Limits — say them before the jury does

- First assessment, not legal advice; the AnEH and the customs office decide.
- Default values only (no actual installation emissions); all 74 countries of the EC table plus "Other countries and territories" for the rest (Annex I, Impl. Reg. 2025/2621), iron/steel and aluminium only.
- Scanned PDFs without a text layer are not read yet.
- Q4 2026 certificate price is not published yet: Q3 is used and marked "estimate".

## Presentation-day checklist (Sunday 29.11)

- [ ] 07:30 open the hosted app on the presentation laptop **and** a phone; click "Demo-PDFs einlesen" once (warms the cache)
- [ ] Backup: run locally (`streamlit run app.py`, see README) — works without internet except the AI chat
- [ ] Backup 2: screen recording of the demo flow (Darmen, after deploy) on the laptop desktop
- [ ] Slides: `pitch/CBAM-Helper_Slides.pdf` (Darmen's deck, decided 28.11; source in `pitch/slides/`). The old `CBAM-Helper_Pitch.pptx` is not used on stage
- [ ] Language switch on **English** for the jury, German for the demo data is fine
- [ ] Gemini key set in Streamlit secrets; if the AI fails, the app shows the fixed summary — do not demo the chat as the main feature
- [ ] 09:45 submit: README with run instructions + link
