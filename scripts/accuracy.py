"""Print the README's table of samples from the answers saved in demo/photos.json. Nothing is asked again, and no miss is left out.

    python scripts/accuracy.py

"Yes" means everything known is inside the range. "Partly" means the source itself only gives a few years, and the range covers some of them."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from shoebox import dating, imaging  # noqa: E402


def rows():
    for i in json.loads((ROOT / "demo/photos.json").read_text(encoding="utf-8")):
        lo = int(i["date_from"][:4]); hi = int((i.get("date_to") or i["date_from"])[:4]); g = i["guess"]
        assert i["guess_by"].startswith("Gemini"), f"{i['id']} has no real answer"
        rough = dating.rough_guess(imaging.look_of(imaging.open_image((ROOT / "demo/photo" / f"{i['id']}.jpg").read_bytes(), 1 << 30, 1 << 30)), [])
        yield dict(id=i["id"], known=(lo, hi), rough=(rough["from"], rough["to"]), gemini=(g["from"], g["to"]), looks=len(g["steps"]) if "steps" in g else None, how=g["how"], stamp=g.get("stamp_text", ""))


def verdict(known, r): return "yes" if r[0] <= known[0] and known[1] <= r[1] else "partly" if r[0] <= known[1] and known[0] <= r[1] else "no"
def years(r): return str(r[0]) if r[0] == r[1] else f"{r[0]} to {r[1]}"


def table():
    all = sorted(rows(), key=lambda r: r["known"]); ok = lambda r, k: verdict(r["known"], r[k]); count = lambda k, v: sum(ok(r, k) == v for r in all)
    out = ["| Sample | Known year | Without AI | Gemini | Closer looks | Gemini right? |", "|---|---|---|---|---|---|"]
    out += [f"| {r['id'].replace('-', ' ').capitalize()} | {years(r['known'])} | {years(r['rough'])}{ {'yes': '', 'partly': ' (partly right)', 'no': ' (wrong)'}[ok(r, 'rough')]} | {years(r['gemini'])}{', read off the print' if r['how'] == 'stamp' else ''} | {'not recorded' if r['looks'] is None else r['looks']} | { {'yes': 'yes', 'partly': '**partly**', 'no': '**no**'}[ok(r, 'gemini')]} |" for r in all]
    wide = lambda k: round(sum(r[k][1] - r[k][0] for r in all) / len(all))
    return "\n".join(out + ["", f"Of {len(all)}, Gemini got {count('gemini', 'yes')} right, {count('gemini', 'partly')} partly and {count('gemini', 'no')} wrong, with ranges {wide('gemini')} years wide on average. The guess without AI got {count('rough', 'yes')} right, {count('rough', 'partly')} partly and {count('rough', 'no')} wrong, and its ranges are {wide('rough')} years wide."])


if __name__ == "__main__": print(table())
