# Shared by deploy.sh, smoke.sh and refresh_demo.sh.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export MSYS_NO_PATHCONV=1 MSYS2_ARG_CONV_EXCL='*'        # keeps Git Bash on Windows from rewriting /home/... paths

BASE=shoebox-main; MAIN="${SHOEBOX_MAIN:-$BASE}"; REVIEW=grandma-review; LABEL=shoebox; APP="${SHOEBOX_APP:-/home/sprite/shoebox}"
[ -f .deploy.env ] && . ./.deploy.env
ORG="${SHOEBOX_ORG:-${ORG:-personal}}"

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
url()   { echo "https://http--$1--default--$ORG.sprites.app"; }
field() { sed -nE "s/.*\"$1\": ?\"?([^\",}]*)\"?.*/\1/p" | head -n1; }                                         # one plain value out of JSON
