// วัดว่าเกมไหนมีเนื้อหาล้นจอ (ต้องเลื่อน) ที่ 360x640 และ 390x844
const { chromium } = require('playwright');
const GAMES = [
  ['Animals', 'Word Runner 3D', true], ['Vehicles', 'Word Racer 3D', true], ['Sports', 'Penalty Kick 3D', true], ['Home', 'Find It', true], ['Actions', 'Who Is Doing', true],
  ['Animals', 'Quiz'], ['Animals', 'Listen'], ['Animals', 'Memory'], ['Animals', 'Spelling'], ['Animals', 'Habitat Hunt'], ['Animals', 'Sentence'], ['Animals', 'Speak'],
  ['Animals', 'Whack-a-Mole', true], ['Animals', 'Balloon Pop', true], ['Animals', 'Word Ninja', true], ['Animals', 'Bingo', true], ['Fruits', 'Feed the Pet'], ['Fruits', 'Speed', true],
  ['Colors', 'Picture Match'], ['Vegetables', 'Spelling'], ['Technology', 'Spelling'], ['Vegetables', 'Speak'], ['Technology', 'Sentence'], ['Toys', 'Memory'], ['Vegetables', 'Speed', true], ['Vegetables', 'Feed the Pet'], ['Colors', 'Color Mix'], ['Body', 'Body Doctor'], ['Weather', 'Dress Up'], ['Numbers', 'Count Quest'],
];
(async () => {
  const b = await chromium.launch({ args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
  for (const [w, h] of (process.argv[2] ? [[+process.argv[2], +process.argv[3]]] : [[360, 640], [390, 844]])) {
    const p = await b.newPage({ viewport: { width: w, height: h } }); p.setDefaultTimeout(7000);
    await p.addInitScript(() => {
      try { localStorage.setItem('smart-vocabplay:onboarded', '1'); localStorage.setItem('smart-vocabplay:gate', '0'); } catch (e) {}
      HTMLMediaElement.prototype.play = function () { setTimeout(() => this.dispatchEvent(new Event('ended')), 50); return Promise.resolve(); };
      speechSynthesis.speak = u => setTimeout(() => u.onend && u.onend(), 50);
    });
    const out = [];
    for (const [cat, label, start] of GAMES) {
      try {
        await p.goto('http://localhost:4173/Smart-VocabPlay-/'); await p.click('text=แตะเพื่อเริ่มเลย'); await p.waitForTimeout(300); await p.click('text=มิว').catch(() => {});
        await p.click('nav >> text=เรียน'); await p.waitForTimeout(300);
        await p.locator('button', { hasText: cat }).filter({ hasText: ' คำ' }).last().click(); await p.waitForTimeout(400);
        await p.locator('button', { hasText: label }).first().click(); await p.waitForTimeout(start ? 4500 : 1500);
        if (start) { await p.locator('button', { hasText: 'เริ่ม' }).last().click().catch(() => {}); await p.waitForTimeout(3500); }
        const r = await p.evaluate(() => {
          const vis = e => { const q = e.getBoundingClientRect(); return q.width > 8 && q.height > 8; };
          const els = [...document.querySelectorAll('button, img, canvas')].filter(vis);
          const maxBottom = Math.max(0, ...els.map(e => e.getBoundingClientRect().bottom));
          return { over: Math.round(maxBottom - innerHeight), scroll: document.documentElement.scrollHeight - innerHeight };
        });
        await p.screenshot({ path: '/tmp/claude-0/s/573561411871/scratchpad/ov/' + w + '-' + label.replace(/[^a-z]/gi, '') + '.png', fullPage: true }); if (r.over > 4) out.push(`${label}: ล้น ${r.over}px`);
      } catch (e) { out.push(`${label}: ERR ${String(e).slice(0, 80)}`); }
    }
    console.log(`${w}x${h}: ` + (out.length ? out.join(' · ') : 'ไม่มีเกมล้นจอ'));
    await p.close();
  }
  await b.close();
})();
