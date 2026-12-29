"""Opening the page never spends anything: Gemini and Pinecone are only asked after a click. The second test needs Node and Playwright."""
import re
import shutil
import subprocess

import pytest
from test_live import live  # noqa: F401  (a fixture)

from shoebox.config import ROOT

WALK = r"""
const { chromium } = require('playwright'); const base = process.argv[2];
(async () => {
  const b = await chromium.launch(), p = await b.newPage(); let runs = 0, finds = 0; const is = (what, ok) => { if (!ok) throw new Error(what); };
  p.on('pageerror', e => { console.error(e); process.exit(1); });
  p.on('request', r => { if (/"live":true/.test(r.postData() || '')) runs++; if (/api\/(similar|search)/.test(r.url())) finds++; });
  const rest = async () => { await p.waitForSelector('#box .print'); await p.waitForTimeout(700); };
  for (const h of ['live', 'similar']) { await p.goto(base + '/try/grandma'); await p.goto(base + '/#' + h); await rest(); await p.reload(); await rest(); await p.goto(base + '/try/grandma'); await p.goBack(); await rest(); }
  is('loading asked something', runs === 0 && finds === 0);
  await p.goto(base + '/try/grandma'); await p.goto(base + '/#live'); await rest(); is('no photo ready', await p.isVisible('#scan >> text=Nothing is sent until you press it.'));
  await p.click('#tour-next'); is('next', /Step 2 of 3/.test(await p.innerText('#tour-say'))); await p.click('#tour-back'); await p.waitForTimeout(500); is('the tour ran it', runs === 0);
  for (const [width, height] of [[1366, 768], [390, 844], [320, 700]]) {                       // the first step brings the button itself, and the score's link brings the table
    const q = await b.newPage({ viewport: { width, height } }), seen = s => q.waitForFunction(s => { const e = document.querySelector(s), r = e?.getBoundingClientRect(), bar = document.querySelector('#tour').getBoundingClientRect(); return r && r.top >= (bar.top < 5 ? bar.bottom : 0) - 1 && r.top < innerHeight - 40 && (s !== '#run-live' || r.bottom <= innerHeight && document.activeElement === e); }, s, { timeout: 8000 });
    q.on('request', r => { if (/"live":true/.test(r.postData() || '')) runs++; }); await q.goto(base); await q.waitForSelector('#box .print');
    await q.click('#score a'); await q.waitForTimeout(400); await seen('#accuracy table'); is('the score does not open the table', await q.locator('#accuracy').evaluate(e => e.open));
    await q.click('.judge a[href="#live"]'); await seen('#run-live'); await q.waitForTimeout(700); await seen('#run-live');
    await q.click('#tour-next'); await q.click('#tour-back'); await q.waitForTimeout(500); await seen('#run-live'); await q.goto(base + '/try/grandma'); await q.goto(base + '/#live'); await q.waitForSelector('#box .print'); await q.waitForTimeout(700); await seen('#run-live'); await q.close();
  }
  is('the first step ran it', runs === 0); await p.click('#similar-like'); await p.waitForSelector('.hit'); is('the button did not search', finds === 1 && runs === 0);
  is('the button waits for words', await p.isDisabled('#similar-form button') && /Type or tap a suggestion/.test(await p.innerText('#similar-say'))); await p.fill('#similar-text', 'h'); is('words are enough', await p.isEnabled('#similar-form button')); await p.fill('#similar-text', ' '); is('a space is not', await p.isDisabled('#similar-form button'));
  await p.click('#similar-chips button:text-is("Children at school")'); await p.waitForSelector('#similar-found h3:has-text("Children at school")'); is('a suggestion is one search', finds === 2 && await p.inputValue('#similar-text') === 'Children at school'); finds = 1;
  await p.evaluate(() => { const g = document.querySelector('#go'); g.click(); g.click(); }); await p.waitForSelector('#scan .badge.live'); is('one click is one run, not ' + runs, runs === 1);
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_nothing_starts_by_itself():
    js = (ROOT / "shoebox/static/app.js").read_text(encoding="utf-8"); begin = js.split("const loaded = load();")[1]; assert "ready()" in begin and not re.search(r"runLive|whinery|showAlike|sample\(|alike\(", begin)
    ready = js.split("function ready()")[1].split("\n}")[0]; assert "api(" not in ready and "onclick: runLive" in ready and "run.focus(" in ready and js.count("addEventListener('hashchange'") == 1
    home = (ROOT / "shoebox/static/home.js").read_text(encoding="utf-8"); assert "/api/similar" not in home and "/date" not in home and "setInterval" not in home


def test_opening_and_reloading_ask_nothing_and_a_click_asks_once(live, tmp_path):  # noqa: F811
    if not shutil.which("node") or subprocess.run(["node", "-e", "require('playwright')"], cwd=tmp_path, capture_output=True).returncode: pytest.skip("needs Node and Playwright")
    b, _ = live
    for _ in range(40):
        if b.go("/api/state")["search"]: break
        __import__("time").sleep(.25)
    f = tmp_path / "walk.js"; f.write_text(WALK); r = subprocess.run(["node", str(f), b.base], capture_output=True, text=True, timeout=100); assert r.returncode == 0, r.stderr
