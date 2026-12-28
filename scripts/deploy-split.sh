#!/usr/bin/env bash
# Optional: put a second Sprite in front of Shoebox, so visitors never reach the one that holds the family's photos.
#
#   visitors  ->  shoebox-web, no connectors, no photos  ->  a service grant  ->  shoebox-main, private
#
#   bash scripts/deploy-split.sh          1. makes or updates shoebox-web and checks it. shoebox-main stays open to the public as well
#   bash scripts/deploy-split.sh close    2. makes shoebox-main's own address private. Links to it stop working for the public
#   bash scripts/deploy-split.sh open     takes step 2 back
#
# Run deploy.sh first. Run this again after each deploy.sh, so both Sprites have the same code.
. "$(dirname "${BASH_SOURCE[0]}")/common.sh"
DO="${1:-front}"; [[ $DO =~ ^(front|close|open)$ ]] || die "Use: bash scripts/deploy-split.sh, or with close or open after it."
[[ $WEB != "$BASE"* && $WEB != "$REVIEW" ]] || die "The front door can't be called $WEB: the connectors let in every name that starts with $BASE."
VAULT="http://vault-api--$MAIN.sprite.internal"
real_org; U=$(url "$MAIN"); W=$(url "$WEB"); FAILED=0
no() { bad "$*"; FAILED=1; }
code() { curl -s -m 60 -o /dev/null -w '%{http_code}' "$@" || true; }
has() { sp grants get -o "$ORG" "$1" --service "$2" >/dev/null 2>&1; }

check() { # everything the split promises, asked for real
  for _ in $(seq 30); do F=$(curl -s -m 10 "$W/api/front" || true); [[ $F == *'"role"'*'"web"'* ]] && break; sleep 2; done
  [[ ${F:-} == *'"web"'* ]] && ok "the front door answers at $W" || no "the front door doesn't answer at $W. Look at: $FLY sprites services logs -o $ORG $WEB http"
  [[ $(curl -s -m 60 "$W/api/health" || true) == *main* ]] && ok "it reaches shoebox-main through the service grant" || no "it can't reach $VAULT"
  C=$(code "$W/api/archive"); [ "$C" = 404 ] && ok "the owner's routes are refused at the front door ($C)" || no "/api/archive got $C at the front door, not 404"
  C=$(on "$WEB" curl -s -m 30 -o /dev/null -w '%{http_code}' "$VAULT/api/archive" 2>/dev/null | tr -dc 0-9 || true); [ "$C" = 404 ] && ok "and shoebox-main refuses them on that port too ($C)" || no "shoebox-main answered ${C:-nothing} to an owner's route on its internal port, not 404"
  for K in box gemini tigris pinecone; do
    R=$(on "$WEB" sprite-env connectors find $K 2>&1 || true)
    if [[ $R == *'"match"'* && ! $R =~ \"match\":\ *\"connected\" ]]; then ok "the front door is told it may not use $K"; else no "the front door may be able to use $K. In the connector, set Name Prefix to $BASE, leave Sprite Labels empty and turn \"Allow all sprites\" off"; fi
  done
  C=$(on "$WEB" curl -s -m 10 -o /dev/null -w '%{http_code}' https://example.com 2>/dev/null | tr -dc 0-9 || true); [[ $C != [23]* ]] && ok "the front door can't reach the outside internet" || no "the front door reached example.com ($C), so deny * isn't in force"
}

deny() { # the Sprite: block the outside internet
  if printf '{"rules":[{"action":"deny","domain":"*"}]}' | sp network-policy set -o "$ORG" -s "$1" --file - >/dev/null; then ok "$1: deny *"; else no "$1: the network policy could not be set. Set it to deny * in the dashboard"; fi
}

if [ "$DO" = open ]; then
  say "Open shoebox-main's own address again"
  has shoebox-public http || sp grants create -o "$ORG" shoebox-public --service http --source-label sprite_public_internet --target-label "$LABEL" --description "Shoebox: http"
  CLOSED=; remember; ok "$U is public. The front door still works too"; exit 0
fi

if [ "$DO" = close ]; then
  say "Check the front door first"; check
  [ "$FAILED" = 0 ] || die "Something is wrong with the front door, so shoebox-main was left as it is."
  say "Make shoebox-main's own address private"
  ! has shoebox-public http || sp grants delete -o "$ORG" shoebox-public --service http --yes
  CLOSED=1; remember      # so that deploy.sh doesn't open it again
  sp config update -o "$ORG" "$MAIN" --url-auth sprite --private-access admins
  C=$(code "$U/"); [ "$C" != 200 ] && ok "a stranger gets $C at $U" || die "$U still answers strangers. Look for another grant from sprite_public_internet: $FLY sprites grants list -o $ORG"
  # That grant also opened Grandma's copy. She needs one for her copy alone.
  has shoebox-review-public http || sp grants create -o "$ORG" shoebox-review-public --source-label sprite_public_internet --target "$REVIEW/http" --description "Shoebox: Grandma's page" \
    || bad "Grandma's copy has no public address now. After making her link, run: $FLY sprites config update -o $ORG $REVIEW --url-auth public"
  cat <<TXT

Share this address from now on:   $W
Yours, as the owner:              $U    (Fly.io asks you to sign in, then Shoebox asks for your passcode)
Try Ask Grandma once and open her link in a private window, since the grant for her copy is new.
smoke.sh and prove.sh need shoebox-main to be public. Run "bash scripts/deploy-split.sh open" before them.
TXT
  exit 0
fi

say "1. The front door's Sprite ($WEB, in $ORG)"
sp info -o "$ORG" "$MAIN" >/dev/null 2>&1 || die "There is no $MAIN yet. Run scripts/deploy.sh first."
if sp info -o "$ORG" "$WEB" >/dev/null 2>&1; then ok "it is already there"
else sp create -o "$ORG" "$WEB" --label "$WEB_LABEL" --max-cpus 1 --max-ram-gb 1 --skip-console; ok "made, with 1 CPU and 1 GB"; fi
sp spend-limit set -o "$ORG" "$WEB" "${SHOEBOX_WEB_SPEND:-1.50}" && ok "spend limit set to \$${SHOEBOX_WEB_SPEND:-1.50}" || no "could not set a spend limit for $WEB"

say "2. The same code on it"
put_code "$WEB"

say "3. A second, internal port on $MAIN"
on "$MAIN" bash -lc "cd $APP && .venv/bin/python - <<'PY'
import json, pathlib
f = pathlib.Path('data/config.json'); c = json.loads(f.read_text()); c['role'] = 'vault'; f.write_text(json.dumps(c)); f.chmod(0o600)
PY"
sp services restart -o "$ORG" "$MAIN" http
sp services register -o "$ORG" "$MAIN" vault-api --port 8081 --protocol http
ok "vault-api, on port 8081. It answers only the few routes a visitor needs"

say "4. Service grants"
if has shoebox-web-to-vault vault-api; then ok "vault-api (already granted)"
else sp grants create -o "$ORG" shoebox-web-to-vault --source "$WEB" --target "$MAIN/vault-api" --description "Shoebox: the front door may ask the vault"; ok "$WEB may use vault-api on $MAIN, and nothing else"; fi
if has shoebox-web-public http; then ok "the front door is public (already granted)"
else sp grants create -o "$ORG" shoebox-web-public --service http --source-label sprite_public_internet --target-label "$WEB_LABEL" --description "Shoebox: the front door"; ok "the front door is public"; fi

say "5. Start it"
LINK=$(on "$MAIN" bash -lc "cd $APP && .venv/bin/python -c 'from shoebox import config; print(config.load().public_box_url)'" | tr -d '\r' | tail -n1 || true); [[ $LINK == https://* ]] || LINK=      # the link for judges, as deploy.sh keeps it
sp services register -o "$ORG" "$WEB" http --port 8080 --restart always --cwd "$APP" --env PYTHONUNBUFFERED=1 --env SHOEBOX_BACKEND=sprite --env SHOEBOX_ROLE=web --env "SHOEBOX_VAULT_URL=$VAULT" --env "SHOEBOX_BASE_URL=$W" ${LINK:+--env "SHOEBOX_PUBLIC_BOX_URL=$LINK"} -- "$APP/.venv/bin/python" -m shoebox
sp services restart -o "$ORG" "$WEB" http

say "6. No outside internet, on both"
deny "$WEB"; deny "$MAIN"

say "7. Does it hold?"; check
[ "$FAILED" = 0 ] || die "Something failed above. $MAIN still works at $U as before."
[ -n "$CLOSED" ] && echo "$MAIN's own address is private already." || cat <<TXT

The front door works at   $W
$MAIN is still public too. When you are ready to share only the front door:   bash scripts/deploy-split.sh close
TXT
