"""The practice batch on the front page: four public samples, no request at all, and honest words. The second test needs Node and Playwright."""
import html
import json
import re
import shutil
import subprocess

import pytest
from conftest import fake_print, on_table
from test_app import kit  # noqa: F401  (a fixture)
from test_live import live  # noqa: F401  (a fixture)

from shoebox import folder, shell
from shoebox.config import ROOT
from shoebox.imaging import to_jpeg


def test_it_is_in_the_page_from_the_start(kit):  # noqa: F811
    page = kit.guest.get("/").text; undo = page.split('<section id="undo"')[1].split("</section>")[0]; data = json.loads(undo.split('id="batch-data">')[1].split("</script>")[0])
    real = {p["id"]: p for p in json.loads((ROOT / "demo/photos.json").read_text(encoding="utf-8"))}
    for p in data: g = real[p["raw"][:-4]]["guess"]; assert (p["from"], p["to"]) == (g["from"], g["to"]) and p["ask"] == (not g["exact"] and g["to"] - g["from"] > folder.WIDE)      # the saved answers, sorted as the real folder sorts them
    assert [p["ask"] for p in data] == [False, False, False, True] and data[3]["question"] and shell.WIDE == folder.WIDE
    assert ">Practice a Box batch, then undo it</h2>" in undo and "In your browser: nothing changes on the Sprite or in Box" in undo and "no AI runs" in undo and "nothing in the real Box changes" in html.unescape(undo) and undo.index("Recorded on the live Sprite") < undo.index("<video") and undo.index("<summary>Watch an Undo (practice, with stand-ins)") < undo.index("<b>Practice: recorded") < undo.index("See the real restore") < undo.index("<video") and undo.index("batch-go") < undo.index("Recorded on the live Sprite")
    line = "This is the practice version. On 29 December 2026, the live Sprite dated and filed three photos from a Box folder, and one Undo took the catalog back to how it was."; assert line in undo.split("</h2>")[1].split("batch-go")[0] and line in page.split('<a href="#inside" data-say="')[1].split('">')[0]
    assert '<a href="/demo/live-batch-undo.log">' in undo.split("</h2>")[1].split("batch-go")[0]
    js = (ROOT / "shoebox/static/batch.js").read_text(encoding="utf-8"); assert not re.search(r"fetch|\bapi\(|/api|localStorage|sessionStorage|setInterval|XMLHttp|sendBeacon", js) and "prefers-reduced-motion" in js


def test_the_shelf_says_the_honest_date(kit):  # noqa: F811
    page = kit.guest.get("/").text; box = page.split('<section id="inside"')[1].split("</section>")[0]
    assert "Date taken: about 1940" in box and "Date taken: October 1940" in box and not re.search(r"Date taken: \d{4}-\d", page) and "sort by" in box
    js = (ROOT / "shoebox/static/home.js").read_text(encoding="utf-8"); assert "p.date" not in js


WALK = r"""
const { chromium } = require('playwright'); const base = process.argv[2];
(async () => {
  const b = await chromium.launch(), is = (what, ok) => { if (!ok) throw new Error(what); };
  const walk = async reducedMotion => {
    const p = await b.newPage({ reducedMotion, viewport: { width: 390, height: 844 } }), asked = []; p.on('pageerror', e => { console.error(e); process.exit(1); }); await p.goto(base + '/#undo'); await p.waitForSelector('#box .print');
    p.on('request', r => { if (r.method() !== 'GET' || /\/api\/(?!inside$)/.test(r.url())) asked.push(r.url()); });      // /api/inside is the shelf above asking Box while the page opens
    const go = p.locator('#batch-go'), rows = p.locator('#batch-rows li'), at = Date.now();
    const until = t => p.waitForFunction(t => { const b = document.querySelector('#batch-go'); return !b.disabled && b.textContent.startsWith(t); }, t);
    await until('Date'); is('it started by itself', await p.getAttribute('#batch', 'data-stage') === '0'); await go.focus(); await p.keyboard.press('Enter'); await until('Approve'); const clock = await p.innerText('#batch-clock');
    is('counted', /0 waiting, 4 drafted, 0 filed/.test(await p.innerText('#batch-count')));
    is('drafts', /1940/.test(await rows.nth(0).innerText()) && /May 1973/.test(await rows.nth(1).innerText()) && /Set aside for Grandma/.test(await rows.nth(3).innerText()) && /No dated copies/.test(await p.innerText('#batch-done')) && /^\d\d:\d\d:\d\d$/.test(clock)); is('focus', await go.evaluate(e => e === document.activeElement));
    await rows.nth(2).locator('button').click(); const year = rows.nth(2).locator('input'); for (const bad of ['1', '1700', '2999', '1950 to 1940']) { await year.fill(bad); await year.press('Enter'); is(bad, /Write a year/.test(await rows.nth(2).innerText())); }
    await year.fill('1951 to 1953'); await year.press('Enter'); is('corrected', /1951 to 1953[^]*You set this date/.test(await rows.nth(2).innerText())); await p.click('text=Play Grandma’s answer'); is('hers', /1940[^]*practice answer/.test(await rows.nth(3).innerText()));
    await rows.nth(1).locator('button').click(); const typed = rows.nth(1).locator('input'); await typed.fill('12'); await go.click(); is('a wrong year was filed', await p.innerText('#batch-go') === 'Approve all 4' && await go.isEnabled() && await typed.evaluate(e => e === document.activeElement) && /Write a year/.test(await rows.nth(1).innerText()) && /Nothing was filed/.test(await p.innerText('#batch-say')));
    await typed.fill('1968');                              // never pressed “Use it”
    await go.click(); await until('Undo'); is('what was typed was lost', /1968/.test(await rows.nth(1).innerText()) && /0 waiting, 0 drafted, 4 filed/.test(await p.innerText('#batch-count'))); const done = await p.innerText('#batch-done'); is('filed ' + done, /1940s[^]*1950s[^]*1960s/.test(done) && await p.locator('#batch-done img').count() === 4 && await p.locator('.drawer.all img').count() === 4 && /still here, unchanged/.test(await p.innerText('#batch-stay')));
    await p.click('#batch-index summary'); is('index', await p.locator('#batch-index li').count() === 4 && /Needs Grandma.md lists the 1 /.test(await p.innerText('#batch-index')));
    await go.click(); await until('Start'); is('rewound', await p.innerText('#batch-clock') === clock && /4 waiting, 0 drafted, 0 filed/.test(await p.innerText('#batch-count')) && await rows.locator('text=No date yet').count() === 4 && await p.locator('#batch-done img').count() === 4 && /Undo history/.test(await p.innerText('#batch-after')) && /doesn’t rewind/.test(await p.innerText('#batch-after')) && await p.isVisible('#batch-after a[href="#inside"]'));
    await go.click(); await until('Date'); is('again', await p.locator('#batch-done img').count() === 0 && !/You set/.test(await p.innerText('#batch-rows'))); is('asked ' + asked, asked.length === 0); await p.close(); return Date.now() - at;
  };
  const [calm, full] = await Promise.all([walk('reduce'), walk('no-preference')]); is(`calm ${calm} full ${full}`, calm < full); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_a_visitor_dates_corrects_files_and_undoes(live, tmp_path):  # noqa: F811
    if not shutil.which("node") or subprocess.run(["node", "-e", "require('playwright')"], cwd=tmp_path, capture_output=True).returncode: pytest.skip("needs Node and Playwright")
    f = tmp_path / "walk.js"; f.write_text(WALK); r = subprocess.run(["node", str(f), live[0].base], capture_output=True, text=True, timeout=100); assert r.returncode == 0, r.stderr


ANSWER = r"""
const { chromium } = require('playwright'); const base = process.argv[2];
(async () => {
  const b = await chromium.launch(), is = (what, ok) => { if (!ok) throw new Error(what); }, p = await b.newPage({ viewport: { width: 390, height: 844 } }), thumbs = []; let runs = 0; p.on('pageerror', e => { console.error(e); process.exit(1); });
  p.on('request', r => { if (/demo\/thumb/.test(r.url())) thumbs.push(r.url()); if (/"live":true/.test(r.postData() || '')) runs++; });
  const down = r => r.fulfill({ status: 502, body: 'x' }), scan = p.locator('#scan'), top = () => p.waitForFunction(() => { const r = document.querySelector('#scan .found')?.getBoundingClientRect(); return r && r.top >= 0 && r.bottom < innerHeight; });
  await p.goto(base); await p.waitForSelector('#box .print'); await p.waitForTimeout(600); is('photos far below were loaded: ' + thumbs.length, new Set(thumbs).size < 12);
  await p.route('**/api/scan/sample/**', down); await p.click('#try'); await scan.locator('text=That sample didn’t open').waitFor(); await p.unroute('**/api/scan/sample/**');
  await p.route('**/date', down); await scan.locator('button:text-is("Try again")').click(); await scan.locator('[role=alert]').waitFor(); await p.unroute('**/date'); await scan.locator('button:text-is("Try again")').click(); await top();
  const said = await p.innerText('.result'); is(said, /Shoebox found\s+1940\s+The print says “GREETINGS.. 1940”/.test(said) && await p.locator('.result img.clue-up').count() === 1 && await p.locator('#scan .stamp').count() === 0); is('the instructions are still there', !await scan.locator('text=nothing is sent anywhere').isVisible() && await scan.locator('text=Where Gemini looked').isVisible());
  await scan.locator('summary').filter({ hasText: 'Ask again' }).click(); await p.route('**/date', down); await scan.locator('button:text-is("Run it live")').click(); await scan.locator('text=Run it live again').waitFor(); await p.waitForTimeout(2500); is('a live run tried again by itself: ' + runs, runs === 1);
  await p.unroute('**/date'); await scan.locator('text=Run it live again').click(); await scan.locator('.badge.live').waitFor(); await top(); is('one more click is one more run', runs === 2);
  await p.goto(base + '/try/grandma'); const one = p.locator('article.ask').first(); await one.waitFor(); const at = async s => (await one.locator(s).first().boundingBox()).y; is('the photo is too far down', await at('img') < 500 && await at('h2') < await at('.fields') && await at('.fields') < await at('.record'));
  is('extra fields are open', !await one.locator('text=Anything else you remember').isVisible() && !await p.locator('#safety table').isVisible()); const year = one.locator('input').first(), upTo = one.locator('input').nth(1), send = one.locator('button.main'), change = () => one.locator('.change').first().innerText(), wrong = one.locator('.bad'), before = await year.inputValue() + ' to ' + await upTo.inputValue();
  await one.locator('summary').click(); await one.locator('textarea').first().fill('By the lake'); await send.click(); is('a caption moved the date', await one.locator('.change').count() === 1 && /By the lake/.test(await change()));
  await year.fill('1966'); await send.click(); await one.locator('text=Nothing changes until the owner accepts it.').waitFor(); is('one year: ' + await change(), await change() === before + ' 1966');
  await one.locator('select').selectOption('08'); await send.click(); is('month: ' + await change(), await change() === before + ' 1966-08');
  await upTo.fill('1968'); await year.fill('1967'); await send.click(); is('her own range: ' + await change(), await change() === before + ' 1967 to 1968');
  for (const [a, b] of [['1980', '1975'], ['19', ''], ['', ''], ['2999', ''], ['1966', '20']]) { await upTo.fill(b); await year.fill(a); await send.click(); is(`${a}-${b} was thanked`, await wrong.isVisible() && !/Thank you/.test(await one.innerText())); }
  await upTo.fill(''); await year.fill('1966'); is('the error stays', !await wrong.isVisible()); await one.locator('select').selectOption('02'); await one.locator('input').nth(2).fill('31'); await send.click(); is('31 February', /day doesn’t exist/.test(await wrong.innerText()));
  const q = await b.newPage(); let asked = 0; await q.clock.install(); await q.route('**/api/try/grandma', r => ++asked < 9 ? down(r) : r.continue()); await q.goto(base + '/try/grandma'); await q.locator('text=Trying again by itself').waitFor();
  for (let i = 0; i < 60; i++) { await q.clock.runFor(1000); await new Promise(r => setTimeout(r, 25)); } const again = q.locator('button:text-is("Try again")'); await again.waitFor(); is('tries ' + asked, asked === 7); is('an empty space', (await q.locator('#photos').boundingBox()).height < 300);
  await again.click(); for (let i = 0; i < 8; i++) { await q.clock.runFor(1000); await new Promise(r => setTimeout(r, 25)); } await q.locator('article.ask').first().waitFor(); is('after the button ' + asked, asked === 9);
  await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


OWNER = r"""
const { chromium } = require('playwright'); const base = process.argv[2];
(async () => {
  const b = await chromium.launch(), is = (what, ok) => { if (!ok) throw new Error(what); }, c = await b.newContext(), p = await c.newPage(); p.on('pageerror', e => { console.error(e); process.exit(1); });
  await c.request.post(base + '/api/login', { data: { passcode: 'shoebox' }, headers: { 'X-Shoebox': '1' } }); await p.goto(base); const f = p.locator('#folder'), rows = f.locator('.fix'), yes = f.locator('button:has-text("Accept all")');
  await f.locator('input[type=checkbox]').check(); await f.locator('button:text-is("Date the whole folder")').click(); await yes.waitFor(); const edit = n => rows.nth(n).locator('text=Change the date').click(), year = n => rows.nth(n).locator('.fields input');
  await edit(0); await year(0).nth(0).fill('1981'); is('the old end stayed', await year(0).nth(1).inputValue() === ''); await edit(1); await year(1).nth(0).fill('1982'); await year(1).nth(1).fill(''); await rows.nth(1).locator('text=Use this date').click(); await f.locator('text=You set this date').waitFor();
  is('the other editor was lost', await f.locator('.fix.open').count() === 1 && await f.locator('.fix.open input').first().inputValue() === '1981');
  await f.locator('.fix.open input').first().fill('19'); await yes.click(); await f.locator('text=Nothing was filed.').waitFor(); is('it filed anyway', await yes.isVisible());
  await f.locator('.fix.open input').first().fill('1981'); await yes.click(); await f.locator('text=Dated and saved (2)').waitFor(); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def walk(tmp_path, js, base):
    if not shutil.which("node") or subprocess.run(["node", "-e", "require('playwright')"], cwd=tmp_path, capture_output=True).returncode: pytest.skip("needs Node and Playwright")
    f = tmp_path / "walk.js"; f.write_text(js); r = subprocess.run(["node", str(f), base], capture_output=True, text=True, timeout=100); assert r.returncode == 0, r.stderr


def test_the_answer_comes_first_and_a_failure_has_a_button(live, tmp_path): walk(tmp_path, ANSWER, live[0].base)  # noqa: F811


@pytest.mark.parametrize("live", [{"SHOEBOX_LOCAL_ARCHIVE": "box"}], indirect=True)
def test_the_owner_never_loses_a_date_typed_in_the_list(live, tmp_path):  # noqa: F811
    b, _ = live; b.go("/api/to-date", {}); d = tmp_path / "data-box/Shoebox/To date"; d.mkdir(parents=True, exist_ok=True)
    for n in (1, 2): (d / f"{n}.jpg").write_bytes(to_jpeg(on_table(fake_print(seed=n))[0]))
    walk(tmp_path, OWNER, b.base); assert {p["date_from"] for p in b.go("/api/state")["family"]} == {"1981", "1982"}


def test_the_tour_step_on_grandmas_page_is_the_same_as_in_the_strip(kit):  # noqa: F811
    strip = kit.guest.get("/").text.split('<nav class="judge"')[1].split("</nav>")[0]; n = re.search(r"#proof\".*?>(\d)\. ", strip)[1]; page = kit.guest.get("/try/grandma").text
    assert f"Step {n} of {strip.count('data-say=')}" in page and page.index('id="photos"') < page.index('id="safety"') and "What her copy can" in page
