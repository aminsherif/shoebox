# Shared by the other scripts here.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*'        # keeps Git Bash on Windows from rewriting /home/... paths

BASE=shoebox-main; MAIN="${SHOEBOX_MAIN:-$BASE}"; REVIEW=grandma-review; LABEL=shoebox; APP="${SHOEBOX_APP:-/home/sprite/shoebox}"
WEB="${SHOEBOX_WEB:-shoebox-web}"; WEB_LABEL=shoebox-front      # the optional front door. It must not carry the label above, which may checkpoint and delete Sprites
ORG=; BUCKET=; CLOSED=; [ -f .deploy.env ] && . ./.deploy.env
ORG="${SHOEBOX_ORG:-${ORG:-personal}}"; BUCKET="${SHOEBOX_BUCKET:-$BUCKET}"

say()  { printf '\n\033[1m%s\033[0m\n' "$*"; }
ok()   { printf '  ok    %s\n' "$*"; }
bad()  { printf '  FAIL  %s\n' "$*"; }
die()  { printf '\n%s\n' "$*" >&2; exit 1; }

if command -v fly >/dev/null; then FLY=fly; elif command -v flyctl >/dev/null; then FLY=flyctl; else die "flyctl is not installed. See https://fly.io/docs/flyctl/install/"; fi
command -v curl >/dev/null || die "curl is not installed."
$FLY auth whoami >/dev/null 2>&1 || die "flyctl is not signed in. Run: $FLY auth login"
$FLY sprites --help >/dev/null 2>&1 || die "This flyctl is too old for Sprites 2. Run: $FLY version upgrade   (0.5.39 or later)"

sp()    { $FLY sprites "$@"; }
on()    { local s=$1; shift; sp exec -o "$ORG" -s "$s" --no-port-forward --no-stdin --timeout 10m -- "$@"; }   # run a command on a Sprite
url()   { echo "https://http--$1--default--$SITE_ORG.sprites.app"; }
remember() { printf 'ORG=%s\nBUCKET=%s\nCLOSED=%s\n' "$ORG" "$BUCKET" "$CLOSED" > .deploy.env; }
put_code() { # to one Sprite. Copied beside the running version, then swapped in.
  tar -cf - --exclude=__pycache__ shoebox demo requirements.txt | sp exec -o "$ORG" -s "$1" --no-port-forward --stdin -- bash -c "rm -rf $APP.new && mkdir -p $APP.new $APP && tar -xf - -C $APP.new"
  on "$1" bash -lc "set -e; cd $APP; [ -x .venv/bin/python ] || python3 -m venv .venv; .venv/bin/pip install -q --disable-pip-version-check -r $APP.new/requirements.txt
rm -rf shoebox demo; mv $APP.new/shoebox $APP.new/demo $APP.new/requirements.txt .; rm -rf $APP.new
.venv/bin/python -c 'import cv2, flask, PIL, shoebox.server; print(\"code is in place\")'"
}
# Commands take the nickname "personal", but web addresses need the organization's real name, so ask Fly.io for it.
real_org() {
  SITE_ORG=$ORG; [ "$ORG" = personal ] || return 0
  SITE_ORG=$(sp info -o "$ORG" --json "$MAIN" | field organization) || SITE_ORG=
  [[ $SITE_ORG =~ ^[a-z0-9][a-z0-9-]*$ && $SITE_ORG != personal ]] || die "I could not find your organization's real name. It is the last part of your page's address, before .sprites.app. Run this again with SHOEBOX_ORG=that-name in front."
  ok "your organization's real name is $SITE_ORG"
}
field() { sed -nE "s/.*\"$1\": ?\"?([^\",}]*)\"?.*/\1/p" | head -n1; }                                         # one plain value out of JSON

# Talking to the live page as its owner. These need $U, the page's address, and $JAR, a file for cookies.
EMPTY='{}'
get()  { curl -sS -m 90 -b "$JAR" -c "$JAR" "$U$1" || true; }
post() { curl -sS -m 170 -b "$JAR" -c "$JAR" -H 'X-Shoebox: 1' -H 'Content-Type: application/json' -d "${2-$EMPTY}" "$U$1" || true; }
watch_rewind() { # boot id before, and maybe a log. Asks the page's own question once a second and notes each answer.
  local t0=$SECONDS down="" h log="${2:-/dev/null}"; : > "$log"
  while (( SECONDS - t0 < 240 )); do
    h=$(curl -s -m 5 "$U/api/health" || true); echo "$((SECONDS - t0))s ${h:-no answer}" >> "$log"
    if [[ $h != *'"ok"'* ]]; then down=1
    elif [[ $h == *failed* ]]; then echo failed; return
    elif [[ $h == *moved* ]]; then echo "moved $((SECONDS - t0))"; return
    elif [[ $h != *"$1"* && $h == *'"undo":null'* ]]; then echo "back $((SECONDS - t0)) ${down:+after going quiet}"; return; fi
    sleep 1
  done; echo timeout
}
sign_in() {
  CODE="${SHOEBOX_PASSCODE:-}"; [ -n "$CODE" ] || { read -rsp "  Owner passcode from deploy.sh: " CODE; echo; }
  [[ $(get /api/health) == *main* ]] || die "Shoebox is not answering at $U. Run scripts/deploy.sh first."
  [[ $(printf '{"passcode":"%s"}' "$CODE" | curl -sS -b "$JAR" -c "$JAR" -H 'X-Shoebox: 1' -H 'Content-Type: application/json' -d @- "$U/api/login") == *true* ]] || die "That passcode was not accepted."
  ok "signed in"
}
