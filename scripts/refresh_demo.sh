#!/usr/bin/env bash
# Optional: replace the samples' saved answers with real ones from Gemini. Uses about 12 calls of the free quota.
# Run it once Gemini is connected, look at the changes with `git diff demo/photos.json`, then run deploy.sh again.
. "$(dirname "${BASH_SOURCE[0]}")/common.sh"
say "Asking Gemini about each sample (about a minute)"
on "$MAIN" bash -lc "cd $APP && .venv/bin/python - <<'PY'
import json, sys, time
from shoebox import config
from shoebox.dating import GatewayGemini
from shoebox.gateway import ServiceError
cfg = config.load(); ai = GatewayGemini(cfg.gemini_model); items = json.loads((cfg.demo / 'photos.json').read_text(encoding='utf-8')); got = 0
for i in items:
    try: i['guess'] = ai.ask((cfg.demo / 'photo' / (i['id'] + '.jpg')).read_bytes(), None, {}); i['guess_by'] = 'Gemini, saved earlier'; got += 1; print('  ok   ', i['id'], i['guess']['from'], i['guess']['to'])
    except ServiceError as e: print('  kept ', i['id'], '-', e)
    time.sleep(5)
(cfg.data / 'photos.new.json').write_text(json.dumps(items, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
sys.exit(not got)
PY" || die "Gemini answered none of them, so nothing was changed."
T=$(mktemp); on "$MAIN" cat "$APP/data/photos.new.json" > "$T"
grep -q '"guess_by"' "$T" && tail -c 3 "$T" | grep -q ']' || die "The answers did not come back whole, so nothing was changed."
mv "$T" demo/photos.json; ok "demo/photos.json is updated. Check it with git diff, then run: bash scripts/deploy.sh"
