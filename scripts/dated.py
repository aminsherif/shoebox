"""Make demo/dated, demo/inside.json and demo/ripple.json. The last two are the saved copy of Inside Box and the start of the sample timeline, which are in the front page from the start. In demo/dated are the samples with their known dates inside, as they stand in Shoebox/Public samples/Finished in Box. It needs ExifTool.
Run it only after a sample changed. The files are kept in the repository, so that their fingerprints can be compared with Box's."""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from shoebox import config, imaging, metadata  # noqa: E402
from shoebox.demo import Demo  # noqa: E402
from shoebox.inside import Inside  # noqa: E402
from shoebox.ripple import Ripple  # noqa: E402

demo = Demo(config.ROOT / "demo")
for kind in ("dated", "small"): (demo.root / kind).mkdir(exist_ok=True)
for id, i in demo.items.items():
    f = demo.root / "dated" / f"{id}.jpg"; shutil.copy(demo.root / "photo" / f.name, f); g = i["guess"]; year = int(i["date_from"][:4])
    metadata.write(f, i["date_from"], i.get("date_to"), i["caption"], [], metadata.comment(i["date_from"], i.get("date_to"), None, g["clues"] if g["from"] <= year <= g["to"] else []))      # clues that led to a wrong year aren't kept
    (demo.root / "small" / f.name).write_bytes(imaging.to_jpeg(imaging.fit(imaging.open_image((demo.root / "table" / f.name).read_bytes(), 1 << 30, 1 << 30), 420), 78))      # for the row of samples on the front page
    print(id)
(demo.root / "inside.json").write_text(json.dumps(Inside(demo).view(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
(demo.root / "ripple.json").write_text(json.dumps(Ripple(demo).start(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
