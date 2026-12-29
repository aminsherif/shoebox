"""The practice batch on the front page: four public samples, no request at all, and honest words. The second test needs Node and Playwright."""
import html
import json
import re
import shutil
import subprocess

import pytest
from test_app import kit  # noqa: F401  (a fixture)
from test_live import live  # noqa: F401  (a fixture)

from shoebox import folder, shell
from shoebox.config import ROOT


def test_it_is_in_the_page_from_the_start(kit):  # noqa: F811
    page = kit.guest.get("/").text; undo = page.split('<section id="undo"')[1].split("</section>")[0]; data = json.loads(undo.split('id="batch-data">')[1].split("</script>")[0])
    real = {p["id"]: p for p in json.loads((ROOT / "demo/photos.json").read_text(encoding="utf-8"))}
    for p in data: g = real[p["raw"][:-4]]["guess"]; assert (p["from"], p["to"]) == (g["from"], g["to"]) and p["ask"] == (not g["exact"] and g["to"] - g["from"] > folder.WIDE)      # the saved answers, sorted as the real folder sorts them
    assert [p["ask"] for p in data] == [False, False, False, True] and data[3]["question"] and shell.WIDE == folder.WIDE
    assert "Practice copy" in undo and "no AI runs" in undo and "nothing in the real Box changes" in html.unescape(undo) and undo.index("Recorded on the live Sprite") < undo.index("<video") and "<details><summary>See the owner" in undo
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
    is('tour', /Step 2 of 6/.test(await p.innerText('#tour-say'))); await until('Date'); is('it started by itself', await p.getAttribute('#batch', 'data-stage') === '0'); await go.focus(); await p.keyboard.press('Enter'); await until('Approve'); const clock = await p.innerText('#batch-clock');
    is('drafts', /1940/.test(await rows.nth(0).innerText()) && /May 1973/.test(await rows.nth(1).innerText()) && /Set aside for Grandma/.test(await rows.nth(3).innerText()) && /No dated copies/.test(await p.innerText('#batch-done')) && /^\d\d:\d\d:\d\d$/.test(clock)); is('focus', await go.evaluate(e => e === document.activeElement));
    await rows.nth(2).locator('button').click(); const year = rows.nth(2).locator('input'); for (const bad of ['1', '1700', '2999', '1950 to 1940']) { await year.fill(bad); await year.press('Enter'); is(bad, /Write a year/.test(await rows.nth(2).innerText())); }
    await year.fill('1951 to 1953'); await year.press('Enter'); is('corrected', /1951 to 1953[^]*You set this date/.test(await rows.nth(2).innerText())); await p.click('text=Play Grandma’s answer'); is('hers', /1940[^]*practice answer/.test(await rows.nth(3).innerText()));
    await go.click(); await until('Undo'); const done = await p.innerText('#batch-done'); is('filed ' + done, /1940s[^]*1950s[^]*1970s/.test(done) && await p.locator('#batch-done img').count() === 4 && await p.locator('.drawer.all img').count() === 4 && /still here, unchanged/.test(await p.innerText('#batch-stay')));
    await p.click('#batch-index summary'); is('index', await p.locator('#batch-index li').count() === 4 && /Needs Grandma.md lists the 1 /.test(await p.innerText('#batch-index')));
    await go.click(); await until('Start'); is('rewound', await p.innerText('#batch-clock') === clock && /0 dated, 4 waiting/.test(await p.innerText('#batch-count')) && await rows.locator('text=No date yet').count() === 4 && await p.locator('#batch-done img').count() === 4 && /Box doesn’t rewind/.test(await p.innerText('#batch-say')));
    await go.click(); await until('Date'); is('again', await p.locator('#batch-done img').count() === 0 && !/You set/.test(await p.innerText('#batch-rows'))); is('asked ' + asked, asked.length === 0); await p.close(); return Date.now() - at;
  };
  const [calm, full] = await Promise.all([walk('reduce'), walk('no-preference')]); is(`calm ${calm} full ${full}`, calm < full); await b.close();
})().catch(e => { console.error(e); process.exit(1); });
"""


def test_a_visitor_dates_corrects_files_and_undoes(live, tmp_path):  # noqa: F811
    if not shutil.which("node") or subprocess.run(["node", "-e", "require('playwright')"], cwd=tmp_path, capture_output=True).returncode: pytest.skip("needs Node and Playwright")
    f = tmp_path / "walk.js"; f.write_text(WALK); r = subprocess.run(["node", str(f), live[0].base], capture_output=True, text=True, timeout=100); assert r.returncode == 0, r.stderr
