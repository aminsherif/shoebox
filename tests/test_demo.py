"""The public demo, with the real sample files: it has to work with no Gemini and no Box."""
import gzip
import io
import json
import re

import pytest
from PIL import Image
from test_app import kit  # noqa: F401  (a fixture)

from shoebox import config, dating, imaging, metadata, shell

ITEMS = json.loads((config.ROOT / "demo" / "photos.json").read_text(encoding="utf-8"))
IDS = [i["id"] for i in ITEMS]


def test_about_twelve_across_the_years():
    assert 10 <= len(ITEMS) <= 14 and len(set(IDS)) == len(IDS)
    assert len({metadata.taken_at(i["date_from"], i.get("date_to"))[:3] for i in ITEMS}) >= 6


@pytest.mark.parametrize("i", ITEMS, ids=IDS)
def test_each_sample_is_whole(i):
    assert i["credit"] and i["source"].startswith("https://") and i["guess_by"]
    g = i["guess"]; assert 1826 <= g["from"] <= g["to"] and set(g) >= set(dating.rough_guess({"tone": "sepia", "shape": "wide"}, []))
    for d in ("photo", "thumb", "table"): Image.open(config.ROOT / "demo" / d / f"{i['id']}.jpg").verify()


@pytest.mark.parametrize("id", IDS)
def test_edges_are_found_on_the_table(id):
    f = imaging.find_print(imaging.open_image((config.ROOT / "demo/table" / f"{id}.jpg").read_bytes(), 8 << 20, 50_000_000))
    assert f.sure


def test_a_sample_works_when_everything_else_is_down(kit):
    kit.ai.fail = "Gemini's free allowance is used up for now"; kit.box.broken = True; id = ITEMS[0]["id"]
    s = kit.post(kit.guest, f"/api/scan/sample/{id}").json; assert s["sample"] and s["sure"]
    kit.post(kit.guest, f"/api/scan/{s['id']}/crop", corners=s["corners"])
    g = kit.post(kit.guest, f"/api/scan/{s['id']}/date", ai=True).json
    assert (g["from"], g["to"]) == (ITEMS[0]["guess"]["from"], ITEMS[0]["guess"]["to"]) and g["note"] is None and not kit.ai.calls
    p = kit.post(kit.guest, f"/api/scan/{s['id']}/save", date_from="1911", caption="Mine", people=[]).json
    got = kit.guest.get(f"/photo/{p['id']}/download"); assert got.status_code == 200
    assert Image.open(io.BytesIO(got.data)).getexif().get_ifd(0x8769)[36867] == "1911:07:01 12:00:00"
    assert kit.guest.get("/demo/album.pdf").data[:5] == b"%PDF-" and len(kit.guest.get("/api/state").json["demo"]) == len(ITEMS)


def test_the_table_has_the_best_samples():
    picks = [i for i in ITEMS if i.get("pick")]; assert sorted(i["pick"] for i in picks) == [1, 2, 3, 4, 5, 6] and min(picks, key=lambda i: i["pick"])["id"] == "whinery-family"
    assert all(i["guess"].get("steps") or i["guess"]["exact"] for i in picks)                  # each one shows a step, or a date read off the print
    assert all(s["place"] in dating.PLACES and s["place"] in s["did"] for i in ITEMS for s in i["guess"].get("steps", []))


def test_anyone_can_try_grandmas_page_and_nothing_is_kept(kit):
    kit.add(kit.owner, 1, caption="Private"); got = kit.guest.get("/api/try/grandma"); photos = got.json["photos"]
    assert len(photos) == 3 and all(p["question"] and p["date_to"] and p["view"].startswith("/demo/") for p in photos) and got.json["sample"] and b"Private" not in got.data
    page = kit.guest.get("/try/grandma").get_data(as_text=True); assert "This page is a sample, and no Sprite was copied" in page and "{{" not in page      # there before any script runs
    assert page.count("Refused (403)") == 5 and page.count("Allowed (200)") == 3 and page.count("the service itself answered") == 2 and "Not tested yet" not in page and "29 December 2026, 04:16 UTC</time>, a real copy of Shoebox was refused by Box, Gemini, Pinecone, Tigris and Deepgram." in page and "/demo/fork-proof.log" in page and "when the owner ends the link" in page
    kit.k["demo"].root = kit.cfg.data; page = kit.guest.get("/try/grandma").get_data(as_text=True); assert "403" not in page and "200" not in page and page.count("Not tested yet") == 10 and "was refused by" not in page; kit.k["demo"].root = kit.cfg.demo      # no numbers without a proof
    assert b"review.js" in kit.guest.get("/try/grandma").data and kit.guest.get("/static/undo.mp4").mimetype == "video/mp4"
    assert kit.post(kit.guest, "/api/review/fix", photo_id=photos[0]["id"], date_from="1950").status_code == 403 and kit.post(kit.guest, "/api/try/grandma").status_code == 405


def test_every_sample_can_be_tried_and_uses_up_no_scans(kit):
    kit.cfg.guest_scans_per_visitor = 1; kit.cfg.guest_samples_per_visitor = len(IDS) + 1
    for id in [*IDS, IDS[0]]: assert kit.post(kit.guest, f"/api/scan/sample/{id}").status_code == 200
    assert "tomorrow" in kit.post(kit.guest, f"/api/scan/sample/{IDS[0]}").json["error"]                   # still a limit, only a higher one
    assert kit.scan(kit.guest).status_code == 200 and kit.scan(kit.guest).status_code == 429 and not kit.ai.calls
    assert config.Config().guest_samples_per_visitor >= 5 * len(IDS) and (config.Config().guest_ai_per_visitor, config.Config().guest_ai_per_day) == (3, 40)


def test_the_front_page_says_what_shoebox_is(kit):
    page = kit.guest.get("/").get_data(as_text=True); assert "personal AI agent" in page.split("<main")[0] and 'id="try"' in page
    bare = page.split("<noscript><section>")[1].split("</noscript>")[0]; assert "personal AI agent" in bare and "/demo/fork-proof.log" in bare and "needs JavaScript" not in page and all(w in page for w in ("To date", "Family timeline.md", "public shelf"))
    hero = page.split('<header class="lid">')[1].split("</header>")[0]; assert all(w in hero for w in ("Fly.io Sprites", "Box", "Gemini", "Pinecone", "Tigris is only the fallback", "/static/hero.webp", "Saved answer", "Greetings 1940", "See the proof", 'id="go" href="#live"'))
    sub = hero.split('id="sub">')[1].split("</p>")[0]; assert sub.count(". ") + sub.endswith(".") == 2 and "loading" not in hero.split("<details>")[0] and sum((config.HERE / "static" / f).stat().st_size for f in ("hero.webp", "calendar.webp")) < 80_000


def test_the_score_is_near_the_top_and_counts_every_miss(kit):
    page = kit.guest.get("/").text; line = "Saved answers: 9 of 12 right, 2 partly, 1 wrong"; assert f'{line} (<a href="#accuracy">misses shown below</a>).' in page.split("</header>")[0] and line in page.split('id="accuracy"')[1]
    table = page.split('id="accuracy"')[1].split("</table>")[0]; assert [table.count(f">{w}</td>") for w in ("Right", "Partly", "Wrong")] == [9, 2, 1] and "Pie town singing" in table and "1950 to 1960" in table
    readme = (config.ROOT / "README.md").read_text(encoding="utf-8"); assert "Gemini got 9 right, 2 partly and 1 wrong" in readme and "every connector" not in readme + page and "refused by Gemini, Box, Pinecone, Tigris and Deepgram" in readme


def test_the_top_has_two_buttons_and_a_line_counted_from_the_record(kit, tmp_path):
    page = kit.guest.get("/").text; hero = page.split('<header class="lid">')[1].split("</header>")[0]; begin = hero.split('id="begin">')[1].split("</p>")[0]; assert begin.count("<a ") == 2 and "<button" not in begin and "a day" not in hero
    assert '<a href="#proof">Main Sprite: 5 connectors allowed · Grandma’s copy: refused by all 5 (403) · Outbound network: deny all</a>' in hero and "40 live runs a day" in page.split("<main")[1] and "2 for each visitor" in page
    assert not re.search(r"practice cop|practice clip|cached snapshot|saved copy", page, re.I) and page.index('id="scan"') < page.index('id="proof"') < page.index('id="inside"') < page.index('id="undo"') < page.index('id="ripple"')
    real = json.loads((config.ROOT / "demo/fork-proof.json").read_text()); f = tmp_path / "fork-proof.json"; (tmp_path / "fork-proof.log").write_text("  ok    x\n")
    def says(**change): f.write_text(json.dumps({**real, **change})); shell.strip.cache_clear(); return shell.strip(tmp_path)
    assert "refused by 4 of 5 (403)" in says(box={"main": 200, "copy": 200}) and "4 connectors allowed" in says(gemini={"main": 403, "copy": 403}) and "refused by all 4 (403)" in says(box={"main": 200}) and "deny all" not in says(network={"deny_all": False}) and says(passed=False) == ""; shell.strip.cache_clear()


def test_the_proof_and_the_folders_are_in_the_page_from_the_start(kit, tmp_path):
    page = kit.guest.get("/").get_data(as_text=True); proof = page.split('<section id="proof"')[1].split("</section>")[0]; box = page.split('<section id="inside"')[1].split("</section>")[0]
    assert proof.count("Allowed (200)") == 3 and proof.count("Refused (403)") == 5 and "Allowed (the service itself answered 404)<br><span>asked for a file" in proof and "Allowed (the service itself answered 400)<br><span>asked with an empty test" in proof and "Reached" not in proof and "Not tested yet" not in proof and "Refused her copy: Box, Gemini, Pinecone, Tigris and Deepgram." in proof and proof.index("Deepgram") < proof.index("<details>") and "29 December 2026, 04:16 UTC" in proof.split("<table")[0] and "deny-all network policy" in proof and "28 December 2026, 12:41 UTC" in proof and "Recorded on the live Sprites" in proof and "8 checks passed" in proof and "NOT tested" not in proof.split('<details id="earlier"><summary>Earlier runs')[0] and "NOT tested" in proof and "<details><summary>The raw log" in proof and "/try/grandma" in proof
    assert "Opening the" not in proof + box and "Checking Box…" in box and "Saved copy" not in page and "Live from Box" not in page and box.count("<figure>") == 3
    (tmp_path / "safety-proof.log").write_text("  ok    <b>x</b>\n"); f = tmp_path / "safety-proof.json"; shell.proven.cache_clear()
    p = {"at": "2026-12-30T01:02:03Z", "passed": True, **{k: {"main": 200, "copy": 403} for k in ("box", "gemini", "tigris", "pinecone")}}
    f.write_text(json.dumps(p)); n, t = shell.proven(tmp_path); assert n == "1 checks passed" and t.count("Refused (403)") == 4 and t.count("Not tested yet") == 2 and "Refused her copy: Box, Gemini, Pinecone and Tigris." in t and "30 December 2026, 01:02" in t and "&lt;b&gt;" in t and "deny-all" not in t
    shell.proven.cache_clear(); f.write_text(json.dumps({**p, "passed": False})); assert "no saved proof" in shell.proven(tmp_path)[1]; shell.proven.cache_clear()


def test_the_page_is_the_same_for_everybody(kit):
    before = kit.guest.get("/").data; kit.add(kit.owner, 1, caption="Private birthday", people=["Almaz"]); r = kit.owner.get("/"); assert r.data == before == kit.guest.get("/").data and r.headers["Cache-Control"] == "no-store"
    z = kit.guest.get("/", headers={"Accept-Encoding": "gzip"}); assert z.headers["Content-Encoding"] == "gzip" and gzip.decompress(z.data) == before and len(z.data) < 14_000
    assert "dataset.owner" in (config.HERE / "static/theme.js").read_text() and "[data-owner]" in (config.HERE / "static/style.css").read_text()


def test_the_judges_strip_and_link_cards_need_no_script(kit):
    page = kit.guest.get("/").get_data(as_text=True); strip = page.split('<nav class="judge"')[1].split("</nav>")[0]
    assert all(w in strip for w in ("60-second tour", ">1. Date a photo live<", ">2. See Grandma’s copy refused<", ">3. Look in Box, then Undo<", "Practice, on one computer")) and "{{" not in page
    assert 'id="ripple"' in page and 'id="proof"' in page and "/demo/safety-proof.log" in page
    for tag in ("og:title", "og:description", "og:image", "twitter:card", "twitter:image"): assert page.count(f'="{tag}"') == 1
    assert 'content="http://main/static/share.jpg"' in page and Image.open(config.HERE / "static/share.jpg").size == (1200, 630)
    log = kit.guest.get("/demo/safety-proof.log").get_data(as_text=True); assert log.count("\n  ok ") == 17 and "deny *" in log and "network_policy_read_only" in log and "ordinary internet. Fly.io" not in log and "Result: passed" in log


# ---- a live run on a sample --------------------------------------------------------------------------------------

def sample(kit, id="pie-town-singing", c=None):
    c = c or kit.guest; s = kit.post(c, f"/api/scan/sample/{id}").json; kit.post(c, f"/api/scan/{s['id']}/crop", corners=s["corners"]); return s["id"]


def live(kit, id, c=None, **b): return kit.post(c or kit.guest, f"/api/scan/{id}/date", ai=True, live=True, **b).json


def test_a_sample_can_be_run_live_and_shows_its_steps(kit, monkeypatch):
    id = sample(kit); seen = []; ask = kit.ai.ask
    def slow(*a, step, **k): step({"did": "Looked", "why": "", "place": "middle"}); seen.append(kit.guest.get(f"/api/scan/{id}/steps").json["steps"]); return ask(*a, step=step, **k)
    monkeypatch.setattr(kit.ai, "ask", slow)
    kit.guest.post(f"/api/scan/{id}/back", data={"front": (io.BytesIO(b""), "x"), "back": (io.BytesIO((config.ROOT / "demo/photo/long-beach.jpg").read_bytes()), "b.jpg")}, headers={"X-Shoebox": "1"})
    g = live(kit, id); assert g["live"] and (g["from"], g["to"]) == (1976, 1984) and g["note"] is None and g["by"] == "a stand-in for Gemini"
    assert seen == [[{"did": "Looked", "why": "", "place": "middle"}]] and len(g["steps"]) == 2 and kit.guest.get(f"/api/scan/{id}/steps").json["steps"] == []      # while it runs, and gone afterwards
    c, = kit.ai.calls; assert c["back"] is None and c["context"] == {}                                    # the public print alone, whatever else a visitor added
    st = kit.guest.get("/api/state").json["ai"]; assert (st["live"], st["left"]) == (1, 3)                 # it isn't taken from the visitor's own three
    g = kit.post(kit.guest, f"/api/scan/{id}/date", ai=True).json; assert "live" not in g and g["by"] == "Gemini, saved earlier" and len(kit.ai.calls) == 1


def test_live_runs_have_a_small_limit_and_then_the_saved_answer(kit):
    kit.cfg.guest_live_per_day = 3; saved = next(i for i in ITEMS if i["id"] == "pie-town-singing")["guess"]; id = sample(kit)
    assert live(kit, id)["live"] and live(kit, id)["live"]; g = live(kit, id)
    assert "live" not in g and "You have used today's live runs" in g["note"] and "saved earlier" in g["note"] and (g["from"], g["to"], g["steps"] if "steps" in g else None) == (saved["from"], saved["to"], saved.get("steps"))
    a, b = kit.app.test_client(), kit.app.test_client(); assert live(kit, sample(kit, c=a), a)["live"]; g = live(kit, sample(kit, c=b), b)
    assert "Today's live runs on the samples are used up" in g["note"] and g["from"] == saved["from"] and len(kit.ai.calls) == 3 and b.get("/api/state").json["ai"] ["live"] == 0
    assert kit.db.used("ai-day", "") == 0 and config.Config().guest_live_per_day == 40 and config.Config().guest_live_per_visitor == 2                     # and nothing was taken from the visitors' own photos


def test_a_live_run_that_fails_shows_the_saved_answer(kit):
    id = sample(kit); kit.ai.fail = "Gemini did not answer"; g = live(kit, id)
    assert "live" not in g and g["note"] == "Gemini did not answer. This is the answer saved earlier." and g["by"] == "Gemini, saved earlier"
    kit.k["cfg"].guest_ai_per_day = 0; s = kit.scan(kit.guest).json; assert kit.post(kit.guest, f"/api/scan/{s['id']}/date", ai=True, live=True).json["how"] == "rough"      # "live" on someone's own photo is no way around its limit
