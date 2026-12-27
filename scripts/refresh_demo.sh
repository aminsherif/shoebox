#!/usr/bin/env bash
# Optional: replace the samples' saved answers with real ones from Gemini. Uses up to 48 calls of the free quota,
# since Gemini takes a few steps for each photo.
# Run it once Gemini is connected, look at the changes with `git diff demo/photos.json`, then run deploy.sh again.
. "$(dirname "${BASH_SOURCE[0]}")/common.sh"
say "Asking Gemini about each sample (about five minutes)"
on "$MAIN" bash -lc "cd $APP && .venv/bin/python - <<'PY'
import json, sys, time
from shoebox import config, imaging
from shoebox.dating import GatewayGemini, enlarge
from shoebox.gateway import ServiceError
cfg = config.load(); ai = GatewayGemini(cfg.gemini_model); items = json.loads((cfg.demo / 'photos.json').read_text(encoding='utf-8')); got = 0
for i in items:
    front = (cfg.demo / 'photo' / (i['id'] + '.jpg')).read_bytes(); img = imaging.open_image(front, 1 << 30, 1 << 30); steps = []
    try: i['guess'] = {**ai.ask(front, None, {}, closer=lambda side, place: enlarge(img, place), step=steps.append), 'steps': steps}; i['guess_by'] = 'Gemini, saved earlier'; got += 1; print('  ok   ', i['id'], i['guess']['from'], i['guess']['to'])
    except ServiceError as e: print('  kept ', i['id'], '-', e)
    time.sleep(20)
(cfg.data / 'photos.new.json').write_text(json.dumps(items, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
sys.exit(not got)
PY" || die "Gemini answered none of them, so nothing was changed."
T=$(mktemp); on "$MAIN" cat "$APP/data/photos.new.json" > "$T"
grep -q '"guess_by"' "$T" && tail -c 3 "$T" | grep -q ']' || die "The answers did not come back whole, so nothing was changed."
mv "$T" demo/photos.json; ok "demo/photos.json is updated. Check it with git diff, then run: bash scripts/deploy.sh"
