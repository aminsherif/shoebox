#!/usr/bin/env bash
# Prove on the live site that Grandma's copy can't use Gemini or Tigris, and keep the log.
#   bash scripts/prove.sh
# Uses her copy if there is one, and leaves it alone. If there is none, it makes one and removes it at the end. It reads only:
# no photo is scanned, no batch is opened, and Gemini is only asked to describe its model, which uses none of the free quota.
# The log has no address of a stored file, no bucket name, no connector ID and no private link in it.
. "$(dirname "${BASH_SOURCE[0]}")/common.sh"
real_org; U=$(url "$MAIN"); C=$(url "$REVIEW"); JAR=$(mktemp); LOG=demo/safety-proof.log; T=$(mktemp); FAILED=0; MADE=; CODES=
finish() { [ -z "$MADE" ] || post /api/review/close >/dev/null || true; rm -f "$JAR" "$T"; }
trap finish EXIT
note() { printf '%s\n' "$*" | tee -a "$T"; }
pass() { note "  ok    $*"; }
fail() { note "  FAIL  $*"; FAILED=1; }
MODEL=$(sed -nE 's/.*gemini_model: str = "([^"]+)".*/\1/p' shoebox/config.py)
code() { local s=$1; shift; on "$s" curl -s -m 30 -o /dev/null -w '%{http_code}' "$@" 2>/dev/null | tr -dc 0-9 || true; }

say "Sign in"; sign_in
AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)
say "The two computers"
note "Shoebox safety proof, $AT"
[[ $REVIEW != "$BASE"* ]] && pass "Grandma's copy is called $REVIEW, which does not start with $BASE" || fail "the copy's name starts with $BASE, so the connectors would let it in"
S=$(get /api/state)
if [[ $S == *'"mode":"fork"'* ]]; then echo "        using the copy that is already there. It stays as it is"
else
  R=$(post /api/review/create)
  [[ $R == *'"mode":"fork"'* ]] || die "The copy could not be made, so nothing was proved. The answer was: ${R:0:300}"
  MADE=1; echo "        made a copy for this test"
fi
for _ in $(seq 30); do G=$(curl -s -m 20 "$C/api/health" || true); [[ $G == *review* ]] && break; sleep 2; done
[[ ${G:-} == *'"role":"review"'* ]] && pass "the copy is awake and knows that it is a copy" || fail "the copy did not answer as a copy"
N=$(curl -s -m 20 -o /dev/null -w '%{http_code}' "$C/" || true); [ "$N" = 404 ] && pass "without the private link the copy shows nothing ($N)" || fail "without the private link the copy answered $N"

note "The same request from both, through the connector gateway"
FILE=$(get /api/archive | field sample)
for K in gemini tigris; do
  M=$(on "$MAIN" sprite-env connectors find $K 2>/dev/null || true); GW=$(echo "$M" | field gateway_base_url)
  if [[ ! $M =~ \"match\":\ *\"connected\" || -z $GW ]]; then fail "$K is not connected to the main Sprite, so this proves nothing about it"; continue; fi
  F=$(on "$REVIEW" sprite-env connectors find $K 2>&1 || true)
  if [[ $F == *'"match"'* && ! $F =~ \"match\":\ *\"connected\" ]]; then pass "$K: the copy is told it may not use it"; else fail "$K: the copy was not clearly refused. In the connector, set Name Prefix to $BASE, leave Sprite Labels empty and turn \"Allow all sprites\" off"; fi
  WHAT="v1beta/models/$MODEL"; [ $K = gemini ] || WHAT=$FILE
  [[ $WHAT == */* ]] || { fail "$K: no file is stored there yet. Scan and save one photo first"; continue; }
  C1=$(code "$MAIN" "$GW/$WHAT"); C2=$(code "$REVIEW" "$GW/$WHAT"); CODES="$CODES, \"$K\": {\"main\": ${C1:-0}, \"copy\": ${C2:-0}}"
  if [[ $C1 == 200 && $C2 == 4* ]]; then pass "$K: the main Sprite gets $C1, the copy gets $C2"; else fail "$K: the main Sprite got ${C1:-no answer}, the copy got ${C2:-no answer}"; fi
done
note "        Both Sprites carry the label \"$LABEL\", so a connector that let that label in would have let the copy in too."
N=$(code "$REVIEW" https://example.com/)
[[ $N == [23]* ]] && note "  note  the copy can still reach the ordinary internet. Fly.io lets only an account token change that, and Shoebox keeps none" || note "  note  the copy could not reach the ordinary internet (${N:-no answer})"
[ $FAILED = 0 ] && note "Result: passed" || note "Result: FAILED"

cp "$T" "$LOG"; printf '{"at": "%s", "passed": %s, "copy": "%s"%s}\n' "$AT" "$([ $FAILED = 0 ] && echo true || echo false)" "$REVIEW" "$CODES" > demo/safety-proof.json
say "Saved in $LOG"
[ $FAILED = 0 ] || { echo "Something failed, so the page will not show this as proof. Paste me the log."; exit 1; }
echo "Commit demo/safety-proof.log and demo/safety-proof.json, then run scripts/deploy.sh to show the result on the sample of Grandma's page."
