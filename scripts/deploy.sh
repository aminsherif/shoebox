#!/usr/bin/env bash
# Put Shoebox on a Sprite, or update it. Safe to run again. Needs flyctl signed in; asks for no other key.
#   bash scripts/deploy.sh                     your personal organization
#   SHOEBOX_ORG=my-org bash scripts/deploy.sh  another one
#   SHOEBOX_PUBLIC_BOX_URL=https://app.box.com/s/... bash scripts/deploy.sh   a link you made in Box, shown to judges (remembered; "none" removes it)
#   SHOEBOX_BUCKET=my-bucket bash scripts/deploy.sh   the private Tigris bucket to use when Box isn't connected (remembered)
. "$(dirname "${BASH_SOURCE[0]}")/common.sh"
[ -f demo/photos.json ] || die "demo/photos.json is missing, so the public demo would be empty."
[[ -z $BUCKET || $BUCKET =~ ^[a-z0-9][a-z0-9-]{1,61}[a-z0-9]$ ]] || die "\"$BUCKET\" can't be a bucket name. Use 3 to 63 small letters, digits and dashes."

[[ -z ${SHOEBOX_PUBLIC_BOX_URL:-} || $SHOEBOX_PUBLIC_BOX_URL == none || $SHOEBOX_PUBLIC_BOX_URL =~ ^https://([a-z0-9-]+\.)*box\.com/[A-Za-z0-9/_.~-]+$ ]] || die "SHOEBOX_PUBLIC_BOX_URL should be a link from Box, like https://app.box.com/s/abc123"

say "1. The Sprite ($MAIN, in $ORG)"
if sp info -o "$ORG" "$MAIN" >/dev/null 2>&1; then ok "it is already there"
else
  sp create -o "$ORG" "$MAIN" --label "$LABEL" --max-cpus 2 --max-ram-gb 2 --skip-console
  ok "made, with 2 CPUs and 2 GB so it stays cheap"
fi
real_org; remember
# It sleeps after 30 seconds with nobody on the page. This stops it for the month before the free $5 runs out.
SPEND=
sp spend-limit set -o "$ORG" "$MAIN" "${SHOEBOX_SPEND:-4.50}" && SPEND=${SHOEBOX_SPEND:-4.50} && ok "spend limit set to \$$SPEND" || bad "could not set a spend limit. Set one on the Sprite's page in the dashboard before you share the link"

say "2. What it may do to itself and its copies"
grant() { # name, service, then the source label
  if sp grants get -o "$ORG" "$1" --service "$2" >/dev/null 2>&1; then ok "$2 (already granted)"
  elif sp grants create -o "$ORG" "$1" --service "$2" --source-label "$3" --target-label "$LABEL" --description "Shoebox: $2"; then ok "$2"
  else bad "$2 was not granted. smoke.sh will show whether Shoebox can do without it"; fi
}
for a in checkpoint restore fork destroy; do grant "shoebox-$a" "sprite.$a" "$LABEL"; done
if [ -n "$CLOSED" ]; then echo "        its own address stays private, since deploy-split.sh closed it"
else grant shoebox-public http sprite_public_internet; fi      # opens the web page of the main Sprite, and of a fork as soon as it exists

say "3. Tools and code"
on "$MAIN" bash -lc 'command -v exiftool >/dev/null || { sudo apt-get update -qq && sudo apt-get install -y -qq libimage-exiftool-perl python3-venv >/dev/null; }; exiftool -ver'
put_code "$MAIN"

say "4. Settings"
# The passcode is made on the Sprite, which keeps only a scrypt hash. It is printed once.
on "$MAIN" bash -lc "cd $APP && .venv/bin/python - '$SITE_ORG' '$BASE' '$REVIEW' '${SHOEBOX_NEW_PASSCODE:-}' '$BUCKET' '$SPEND' '${SHOEBOX_PUBLIC_BOX_URL:-}' <<'PY'
import json, pathlib, secrets, sys
from shoebox.server import hash_passcode
org, main, review, new, bucket, spend, link = sys.argv[1:8]
f = pathlib.Path('data/config.json'); f.parent.mkdir(exist_ok=True)
c = json.loads(f.read_text()) if f.exists() else {}
c.update(backend='sprite', org=org, main_name=main, review_name=review, spend=spend)
if bucket: c['tigris_bucket'] = bucket
if link: c['public_box_url'] = '' if link == 'none' else link
if new or not c.get('owner_hash'):
    code = '-'.join(secrets.token_hex(2) for _ in range(5)); c['owner_hash'] = hash_passcode(code)
    print('\n  YOUR PASSCODE (shown once, so save it now):  ' + code + '\n')
f.write_text(json.dumps(c)); f.chmod(0o600)
PY"

say "5. Start it"
sp services register -o "$ORG" "$MAIN" http --port 8080 --restart always --cwd "$APP" --env PYTHONUNBUFFERED=1 -- "$APP/.venv/bin/python" -m shoebox
sp services restart -o "$ORG" "$MAIN" http
U=$(url "$MAIN")
health() { if [ -n "$CLOSED" ]; then on "$MAIN" curl -s -m 10 http://127.0.0.1:8080/api/health; else curl -s -m 10 "$U/api/health"; fi; }
for _ in $(seq 30); do H=$(health || true); [[ $H == *'"ok"'* ]] && break; sleep 2; done
[[ ${H:-} == *'"role":"main"'* || ${H:-} == *'"role": "main"'* ]] || die "It did not answer at $U. Look at: $FLY sprites services logs -o $ORG $MAIN http"
ok "$U"

say "6. The archive"
if on "$MAIN" bash -lc "cd $APP && .venv/bin/python -c 'import sys; from shoebox import config, shelf; ok, said = shelf.report(config.load()); print(\"  \" + said); sys.exit(not ok)'"; then ok "ready"
else bad "no archive is ready. Photos are safe on the Sprite and wait until one is"; fi
echo; sp connectors list -o "$ORG" -s "$MAIN" || true
cat <<EOF

Connectors, once, in the Fly.io dashboard. For each one, set Name Prefix to exactly   $BASE
  Box:     connect your account. Shoebox uses it whenever it is there
  Tigris:  the archive when Box isn't there. SETUP.md, "Set up Tigris", has the steps
  Gemini:  a free key from Google AI Studio
  Pinecone: optional, for the search. A free key. Then run scripts/pinecone.sh
  Leave Sprite Labels empty and "Allow all sprites" off. Grandma's copy shares the label, but not the name.

Next:  bash scripts/smoke.sh
EOF
