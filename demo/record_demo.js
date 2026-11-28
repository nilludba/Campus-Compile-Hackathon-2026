// Demo video of the current app: home -> example -> 41/53 t -> CN suggestion -> all tabs -> chat -> self-tests
// Run: streamlit run app.py --server.port 8599, then node demo/record_demo.js <out_dir>
const {chromium} = require('playwright');
(async () => {
  const out = process.argv[2];
  const b = await chromium.launch();
  const ctx = await b.newContext({viewport: {width: 1280, height: 720}, recordVideo: {dir: out, size: {width: 1280, height: 720}}});
  const p = await ctx.newPage();
  const T0 = Date.now();
  const mark = (s) => console.log(`${((Date.now() - T0) / 1000).toFixed(1)} ${s}`);
  const smooth = async (px) => { const n = Math.abs(px) / 40; for (let i = 0; i < n; i++) { await p.mouse.wheel(0, px > 0 ? 40 : -40); await p.waitForTimeout(22); } };
  const glide = async (loc) => { await loc.scrollIntoViewIfNeeded(); const bb = await loc.boundingBox(); await p.mouse.move(bb.x + bb.width / 2, bb.y + bb.height / 2, {steps: 25}); await p.waitForTimeout(450); };
  const to = async (loc, off = 90) => { const bb = await loc.boundingBox(); await p.mouse.move(640, 420); await smooth(bb.y - off); await p.waitForTimeout(400); };
  const click = async (loc) => { await glide(loc); await loc.click(); };

  await p.goto('http://localhost:8599/?lang=de');
  const demo = p.getByRole('button', {name: /Beispiel ansehen/});
  await demo.waitFor({timeout: 60000});
  await p.waitForTimeout(2500); mark('HOME');
  await smooth(380); await p.waitForTimeout(3000);   // 50 t / €300-500 / 1 minute
  await smooth(-380); await p.waitForTimeout(600);
  await click(demo); mark('DEMO');
  await p.getByText('Was jetzt?').first().waitFor({timeout: 60000});
  await p.waitForTimeout(6000); mark('RESULT');       // auto-scroll to the answer: 41 of 50 t, order -> 53 t
  await smooth(300); await p.waitForTimeout(4000);

  // explainer at the top of the tool page
  const law = p.getByText('CBAM in 30 Sekunden').first();
  if (await law.count()) { await to(law, 80); await p.waitForTimeout(4500); mark('LAW'); }

  // nails without CN code: accept the suggestion
  const acc = p.getByRole('button', {name: 'Übernehmen'}).first();
  if (await acc.count()) { await to(acc, 300); await p.waitForTimeout(2500); await click(acc); await p.waitForTimeout(2500); mark('CN'); }

  // step 3 tabs
  const tabs = ['Nächste Schritte', 'Risiko-Check', 'Waren', 'Kosten', 'Was wäre wenn'];
  await to(p.getByRole('tab', {name: tabs[0]}), 160); await p.waitForTimeout(3500); mark('STEP3');
  for (const t of tabs.slice(1)) {
    const tab = p.getByRole('tab', {name: t});
    await click(tab); await p.waitForTimeout(1200); await smooth(260); await p.waitForTimeout(3800);
    await smooth(-260); await p.waitForTimeout(300); mark(t);
  }

  // ask a question
  const fab = p.getByRole('button', {name: /Frage stellen/});
  await click(fab); await p.waitForTimeout(1500);
  const box = p.getByRole('dialog').getByRole('textbox').first();
  await box.click(); await p.keyboard.type('Muss ich wegen der Bestellung eine Zulassung beantragen?', {delay: 35});
  await p.keyboard.press('Enter'); await p.waitForTimeout(7000); mark('CHAT');
  await p.keyboard.press('Escape'); await p.waitForTimeout(1000);

  // self-tests in the footer
  const self = p.getByText('Wie prüfen wir uns selbst?').last();
  await self.scrollIntoViewIfNeeded(); await smooth(200); await click(self); await p.waitForTimeout(1200);
  await click(p.getByRole('button', {name: 'Tests ausführen'}));
  await p.getByText(/passed/).first().waitFor({timeout: 180000});
  await smooth(200); await p.waitForTimeout(4000); mark('TESTS');
  await ctx.close(); await b.close();
})();
