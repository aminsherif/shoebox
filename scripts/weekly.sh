#!/usr/bin/env bash
# The weekly check: wake the Sprite on Sundays, prepare up to three questions for Grandma, and let it fall asleep again.
#   bash scripts/weekly.sh          turn it on, or change it
#   bash scripts/weekly.sh status   when it ran last and runs next
#   bash scripts/weekly.sh off      remove it
#   SHOEBOX_WHEN='17 9 * * SUN' SHOEBOX_ZONE=Africa/Addis_Ababa bash scripts/weekly.sh   another time or time zone
# Sprites schedules can only be made with a Sprites API token. This asks for one, uses it from this computer and forgets it.
# It never goes to the Sprite, into a file or into a command line.
. "$(dirname "${BASH_SOURCE[0]}")/common.sh"
DO="${1:-on}"; WHEN="${SHOEBOX_WHEN:-17 9 * * SUN}"; ZONE="${SHOEBOX_ZONE:-Africa/Addis_Ababa}"; API="${SHOEBOX_API:-https://api.sprites.dev}/v1/sprites/$MAIN/automations/weekly-questions"
[[ $WHEN =~ ^[A-Za-z0-9*,/\ -]+$ && $ZONE =~ ^[A-Za-z0-9_+/-]+$ && $APP =~ ^[A-Za-z0-9_./-]+$ ]] || die "That time or time zone doesn't look right."
TOKEN="${SPRITES_TOKEN:-}"; [ -n "$TOKEN" ] || { read -rsp "  Sprites API token: " TOKEN; echo; }
call() { # method, then maybe a body. The token goes in through a pipe, where other programs can't see it.
  printf 'header = "Authorization: Bearer %s"\n' "$TOKEN" | curl -sS -m 60 -K - -X "$1" -H 'Sprites-Api-Version: 2026-12-01' ${2:+-H 'Content-Type: application/json' -d "$2"} -w '\n%{http_code}' "$API" || true
}
case $DO in
  on)     R=$(call PUT "{\"when\":{\"type\":\"cron\",\"expression\":\"$WHEN\",\"timezone\":\"$ZONE\"},\"action\":{\"type\":\"exec\",\"argv\":[\"bash\",\"-c\",\"cd $APP && exec .venv/bin/python -m shoebox weekly\"],\"timeout\":240},\"enabled\":true}") ;;
  off)    R=$(call DELETE) ;;
  status) R=$(call GET) ;;
  *)      die "Use: bash scripts/weekly.sh, or with status or off after it." ;;
esac
N=${R##*$'\n'}; B=${R%$'\n'*}
if [[ $N == 2* ]]; then
  [ "$DO" = off ] && { ok "the weekly check is off. The button on the page still works"; exit 0; }
  ok "the weekly check is on. Next run: $(echo "$B" | field next_run_at)"
  for K in last_triggered_at last_exit_code last_error; do V=$(echo "$B" | field $K); [[ -z $V || $V == null ]] || echo "        $K: $V"; done
elif [[ $DO != on && $N == 404 ]]; then ok "there is no weekly check"
else die "Fly.io answered $N: ${B:0:300}"; fi
