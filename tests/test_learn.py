"""One correction from Grandma, typed or said, and the dates it suggests for similar photos. Each waits for the owner's yes."""
import json
import shutil
import subprocess

import pytest
from test_app import H, kit  # noqa: F401
from test_live import live  # noqa: F401
from test_voice import her  # noqa: F401

from shoebox import rules

YARD = "Children playing in the yard"


def ready(kit):  # noqa: F811
    s = kit.k["similar"]; s.settle(); s.update(); s.seen = (0, False); return s
def fixes(kit, own=True): return [f for f in kit.owner.get("/api/state").json["fixes"] if (f["review_id"] == "again") == own]  # noqa: F811
def years(kit, id): return tuple(kit.db.one("select date_from, date_to from photos where id=?", id).values())  # noqa: F811
def decide(kit, f, accept=True, who=None, **b): return kit.post(who or kit.owner, "/api/review/decide", ids=[f["id"]], accept=accept, **b)  # noqa: F811


@pytest.fixture
def two(her, kit):  # noqa: F811
    """Her photo, dated 1950 to 1970, and one that only its description ties to it: another session, no name and hardly a word in common."""
    kit.post(kit.owner, f"/api/photo/{her.photo['id']}/edit", date_from="1950", date_to="1970", caption="The kids with a horse", people=[]); kit.post(kit.owner, "/api/session/end")
    other = kit.add(kit.owner, 2, "1950", "1975", caption="A pony ride")["id"]; kit.post(kit.owner, "/api/session/end"); far = kit.add(kit.owner, 3, "1950", "1975", caption="Elsewhere")["id"]
    s = ready(kit); s.client.search = lambda space, text, n: s.client.log.append((space, text)) or [(i, .9) for i in (her.photo["id"], other, far)]
    her.link(); her.other, her.far, her.sim = other, far, s
    her.answer = lambda data=None, **k: her.say(data, **{"date_from": "1950", "date_to": "1970", "caption": "The kids with a horse", "people": [], **k}); return her


def test_a_typed_correction_suggests_and_changes_nothing(two, kit):  # noqa: F811
    two.answer(date_from="1960", date_to=None); f = two.pull()["fixes"][0]; assert "says" not in f and fixes(kit) == []
    r = decide(kit, f).json; assert r == {"done": 1, "suggested": 1, "note": None} and years(kit, two.photo["id"]) == ("1960", None)
    s, = fixes(kit); assert (s["photo_id"], s["date_from"], s["date_to"]) == (two.other, "1955", "1965") and "Pinecone found their descriptions close" in s["note"] and "horse" in s["note"]      # and "Elsewhere" isn't there, though Pinecone gave it too
    space, text = two.sim.client.log[-1]; assert space == "family" and "19" not in text                          # the search doesn't lean on the date it is about
    assert years(kit, two.other) == ("1950", "1975") and kit.ai.calls == []
    assert decide(kit, s, who=kit.guest).status_code == 403 and years(kit, two.other) == ("1950", "1975")


def test_a_spoken_correction_waits_for_the_owner_to_check_the_year(two, kit):  # noqa: F811
    two.ear.hear = lambda data, kind, lang: "I was born in 1935, and this was the summer of 1960."
    from test_voice import WEBM
    two.answer(WEBM); f = two.pull()["fixes"][0]; assert f["says"] == {"from": "1960", "to": ""} and f["changed"] == []
    for bad in ({"from": "soon"}, {"from": "1970", "to": "1960"}): assert decide(kit, f, dates={str(f["id"]): bad}).status_code == 400
    assert years(kit, two.photo["id"]) == ("1950", "1970") and len(fixes(kit, False)) == 1
    r = decide(kit, f, dates={str(f["id"]): f["says"]}).json; assert r["suggested"] == 1 and years(kit, two.photo["id"]) == ("1960", None)
    s, = fixes(kit); assert s["photo_id"] == two.other and years(kit, two.other) == ("1950", "1975")


def test_words_without_an_agreed_year_change_no_date(two, kit):  # noqa: F811
    from test_voice import WEBM
    two.ear.hear = lambda data, kind, lang: "1952"
    two.answer(WEBM, lang="am"); f = two.pull()["fixes"][0]; assert f["says"] == {"from": "", "to": ""}               # it may be in the Ethiopian calendar
    assert decide(kit, f, dates={str(f["id"]): f["says"]}).json["suggested"] == 0 and years(kit, two.photo["id"]) == ("1950", "1970")


def test_yes_refiles_it_and_undo_takes_it_all_back(two, kit):  # noqa: F811
    two.answer(date_from="1960", date_to=None); decide(kit, two.pull()["fixes"][0]); s, = fixes(kit); before = kit.files(); kit.post(kit.owner, "/api/session/end")
    kit.db.update("photos", two.other, date_from="1950"); old = kit.db.one("select decade, finished_name from photos where id=?", two.other)
    assert decide(kit, s).json == {"done": 1, "suggested": 0, "note": None} and years(kit, two.other) == ("1955", "1965")
    p = kit.db.one("select * from photos where id=?", two.other); new, = set(kit.files()) - set(before); assert new == f"Finished/{p['decade']}/{p['finished_name']}" and set(before) < set(kit.files())      # a new copy, and the old one stays
    assert kit.owner.get(f"/api/photo/{two.other}/history").status_code in (200, 404) and kit.db.one("select why from history where photo_id=? order by id desc", two.other)["why"] == "Looked at again"
    t = kit.rewind()["ticket"]; assert years(kit, two.other) == ("1950", "1975") and kit.db.one("select decade, finished_name from photos where id=?", two.other) == old and [f["id"] for f in fixes(kit)] == [s["id"]]
    sim = ready(kit); sim.client.log.clear(); assert kit.post(kit.owner, "/api/undo/finish", ticket=t).status_code == 200; sim.settle()
    assert any(x[0] == "add" and x[1] == "family" and two.other in x[2] for x in sim.client.log) and new in kit.files()      # Pinecone hears the old description again, and Box keeps its copy


def test_no_leaves_everything_and_it_does_not_come_back(two, kit):  # noqa: F811
    two.answer(date_from="1960", date_to=None); decide(kit, two.pull()["fixes"][0]); s, = fixes(kit); row = kit.db.one("select * from photos where id=?", two.other); files = kit.files()
    assert decide(kit, s, accept=False).json["done"] == 1 and kit.db.one("select * from photos where id=?", two.other) == row and kit.files() == files and fixes(kit) == []


def test_suggestions_are_accepted_one_at_a_time(two, kit):  # noqa: F811
    two.answer(date_from="1960", date_to=None); decide(kit, two.pull()["fixes"][0]); s, = fixes(kit)
    kit.db.insert("fixes", photo_id=two.far, who="G", date_from="1951", caption="Elsewhere", people="[]", at="2026", review_id="r"); typed, = fixes(kit, False)
    assert kit.post(kit.owner, "/api/review/decide", ids=[s["id"], typed["id"]], accept=True).json["done"] == 1 and years(kit, two.other) == ("1950", "1975") and years(kit, two.far) == ("1951", None)


def test_the_family_years_win_and_a_wrong_answer_teaches_nothing(two, kit):  # noqa: F811
    kit.post(kit.owner, f"/api/photo/{two.other}/edit", date_from="1950", date_to="1975", caption="A pony ride", people=["Sara"]); kit.post(kit.owner, "/api/facts", kind="birth", who="Sara", year="1958")
    two.answer(date_from="1960", date_to=None); decide(kit, [f for f in two.pull()["fixes"] if f["review_id"] not in ("again", "timeline")][0]); s, = fixes(kit); assert (s["date_from"], s["date_to"]) == ("1958", "1965") and "born in 1958" in s["note"]
    decide(kit, s, accept=False); kit.post(kit.owner, "/api/facts", kind="birth", who="Abel", year="1968"); two.answer(date_from="1955", date_to=None, people=["Abel"])
    r = decide(kit, [f for f in two.pull()["fixes"] if f["review_id"] not in ("again", "timeline")][0]).json; assert r["suggested"] == 0 and "suggested nothing from it" in r["note"]


def test_without_pinecone_the_plain_rule_still_works(two, kit):  # noqa: F811
    from shoebox.gateway import ServiceError
    def down(*a): raise ServiceError("no answer", 503)
    two.sim.client.search = down; two.answer(date_from="1960", date_to=None); r = decide(kit, two.pull()["fixes"][0]).json; assert r["done"] == 1 and r["suggested"] == 0 and "Pinecone didn't answer" in r["note"]


def test_grandmas_copy_can_not_do_any_of_it(two, kit):  # noqa: F811
    two.answer(date_from="1960", date_to=None); c = two.box["app"].shoebox; before = c["db"].all("select * from photos")
    for path in ("/api/review/decide", "/api/learn", "/api/search"): assert two.c.post(path, json={"ids": [1], "accept": True, "id": "proctor-family", "said": "1940", "text": "horse"}, headers=two.T).status_code == 404
    old = c["db"].one("select * from photos where id=?", two.photo["id"]); c["db"].update("photos", old["id"], date_from="1960", date_to=None); asked = []
    c["similar"].client.search = lambda *a: asked.append(a) or []
    assert c["similar"].near(old["id"]) == {} and c["archive"].look_again([old]) == {"suggested": 0, "note": None} and asked == [] and fixes(kit) == []
    c["db"].update("photos", old["id"], date_from=old["date_from"], date_to=old["date_to"]); assert c["db"].all("select * from photos") == before


def test_only_a_clear_year_is_read():
    for said, want in {"It was 1935.": (1935, 1935), "Between 1930 and 1934": (1930, 1934), "in the 1930s": (1930, 1939), "around 1962": (1960, 1964), "It wasn’t 1950, it was 1962": (1962, 1962),
                       "before 1940": None, "I was born in 1935": None, "1930 or was it 1935, no, 1950": None, "": None, "2999": None, "a long time ago": None}.items(): assert rules.spoken(said) == want, said


# ---- the practice for everybody ----------------------------------------------------------------------------------

def test_the_practice_uses_only_the_samples_and_keeps_nothing(kit):  # noqa: F811

    kit.add(kit.owner, 1, "1930", "1945", caption="Secret family with their horse", people=["Almaz"]); s = ready(kit); s.client.log.clear()

    mine = kit.db.one("select id from photos")["id"]

    def search(space, text, n):

        s.client.log.append(("search", space, text))

        return [(i, .9) for i in (mine, "proctor-family", "lee-county-wagon", "logging-camp")]

    s.client.search = search

    rows = lambda: [kit.db.all(f"select * from {t}") for t in ("photos", "fixes", "history", "corrections")]; was, log, files = rows(), len(kit.box.log), kit.files()

    r = kit.post(kit.guest, "/api/learn", id="proctor-family", said="It was 1940.").json

    assert [(p["id"], p["before"], p["after"]) for p in r["photos"]] == [("lee-county-wagon", "1930 to 1940", "1935 to 1940"), ("logging-camp", "1920 to 1939", "1935 to 1939")]

    assert r["pinecone"] is True and "Secret" not in json.dumps(r) and mine not in json.dumps(r) and "score" not in json.dumps(r) and [p["holds"] for p in r["photos"]] == [True, False]

    assert len(s.client.log) == 1 and s.client.log[0][1] == "samples" and "It was 1940" not in s.client.log[0][2]

    kit.post(kit.owner, "/api/learn", id="proctor-family", said="1940"); assert s.client.log[-1][1] == "samples"

    assert "born in 1939" in kit.post(kit.guest, "/api/learn", id="proctor-family", said="1930").json["clash"]

    before = len(s.client.log)

    for b in ({"id": mine, "said": "1940"}, {"id": "proctor-family", "said": "long ago"}, {"id": "proctor-family"}, {"said": "1940"}, {"id": ["x"], "said": "1940"}): assert kit.post(kit.guest, "/api/learn", **b).status_code == 400

    assert len(s.client.log) == before

    assert kit.guest.post("/api/learn", json={"id": "proctor-family", "said": "1940"}).status_code == 403

    from shoebox.gateway import ServiceError

    def down(*a): raise ServiceError("no answer", 503)

    s.client.search = down

    f = kit.post(kit.guest, "/api/learn", id="lee-county-wagon", said="That was the summer of 1935.").json

    assert f["pinecone"] is False and f["photos"][0]["after"] == "1939 to 1940" and "born in 1939" in f["photos"][0]["why"]

    assert rows() == was and len(kit.box.log) == log and kit.files() == files and kit.ai.calls == []

    page = kit.guest.get("/").text; part = page.split('id="learn"')[1].split("</section>")[0]; assert "Practice: nothing is saved" in part and "Pinecone searches only the public samples" in part and "No recording is made" in part





def test_pinecone_can_suggest_a_photo_of_another_kind_of_print(two, kit):  # noqa: F811

    kit.db.update("photos", two.other, look=json.dumps({"tone": "black and white", "shape": "square"}))

    p = kit.db.one("select look from photos where id=?", two.photo["id"])

    kit.db.update("photos", two.photo["id"], look=json.dumps({"tone": "black and white", "shape": "standard"}))

    two.answer(date_from="1960", date_to=None); r = decide(kit, [f for f in two.pull()["fixes"] if f["review_id"] != "again"][0]).json

    assert r["suggested"] == 1

    s, = fixes(kit); assert s["photo_id"] == two.other and s["note"].startswith("A similar photo") and "Pinecone" in s["note"]

    assert years(kit, two.other) == ("1950", "1975")





WALK = """const { chromium } = require('playwright'); (async () => { const [, , base] = process.argv, b = await chromium.launch(), is = (n, ok) => { if (!ok) throw new Error(n); };
for (const width of [1366, 390, 320]) { const p = await b.newPage({ viewport: { width, height: 800 } }), sent = [], bad = []; p.on('pageerror', e => bad.push(e.message)); await p.goto(base); await p.waitForSelector('#box .print');
  p.on('request', r => { if (r.method() === 'POST') sent.push(new URL(r.url()).pathname); }); await p.click('#learn-go'); await p.waitForSelector('#learn-out .ripple'); const rows = p.locator('#learn-out .ripple');
  is('two', await rows.count() === 2); is('the real date is told too early', !/real date/.test(await p.innerText('#learn-out'))); await rows.nth(0).locator('text=Approve').last().click(); await rows.nth(1).locator('button:text-is("Dismiss")').click();
  is('approved', /Approved/i.test(await rows.nth(0).innerText()) && /Fits the real date/.test(await rows.nth(0).innerText())); is('dismissed', /1920 to 1939/.test(await rows.nth(1).innerText())); is('tally', /1 approved, 1 dismissed. Only on this page/.test(await p.innerText('#learn-out')));
  await rows.nth(0).locator('button:text-is("Undo")').click(); is('undone', /0 approved, 1 dismissed/.test(await p.innerText('#learn-out'))); is('sent ' + sent, sent.join() === '/api/learn');
  await p.fill('#learn-said', 'long ago'); await p.click('#learn-go'); await p.waitForSelector('text=can’t read one clear year'); await p.selectOption('#learn-photo', 'lee-county-wagon'); await p.click('#learn-go'); await p.waitForSelector('text=1939 to 1940');
  is('too wide', await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)); is(bad.join(), !bad.length); await p.close(); }
await b.close(); })().catch(e => { console.error(e.message); process.exit(1); });"""


@pytest.mark.skipif(not shutil.which("node"), reason="needs node and Playwright")
def test_the_practice_in_a_browser(live, tmp_path):  # noqa: F811
    f = tmp_path / "learn.js"; f.write_text(WALK); r = subprocess.run(["node", str(f), live[0].base], capture_output=True, text=True, timeout=90); assert r.returncode == 0, r.stderr


def test_years_deepgram_writes_as_words_are_read():
    cases = {
        "This photo was taken in the summer of nineteen forty outside our house in the garden.": (1940, 1940),
        "It was nineteen thirty-five.": (1935, 1935),
        "nineteen oh five": (1905, 1905),
        "nineteen hundred": (1900, 1900),
        "eighteen ninety-six": (1896, 1896),
        "around twenty twenty": (2018, 2022),
        "two thousand and five": (2005, 2005),
        "in the nineteen thirties": (1930, 1939),
        "between nineteen forty and nineteen forty two": (1940, 1942),
        "It wasn't nineteen fifty, it was nineteen sixty two": (1962, 1962),
        "before nineteen forty": None,
        "I was born in nineteen thirty five": None,
        "There were nineteen people.": None,
    }
    for said, want in cases.items(): assert rules.spoken(said) == want, said
