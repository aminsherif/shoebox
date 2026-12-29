#!/usr/bin/env bash
# Prove on the live site that Grandma's copy can't use Gemini, Tigris, Box or Pinecone, that an Undo leaves the originals in Box alone,
# and that Fly.io's deny-all network policy keeps both Sprites off the outside internet.
# Keeps the log.
#   bash scripts/prove.sh                      the whole proof
#   bash scripts/prove.sh --connectors-only    only asks the connectors, and only reads: no sign-in, no Undo, no checkpoint, no copy made, no deploy
# Uses her copy if there is one, and leaves it alone. If there is none, it makes one and removes it at the end. No photo is scanned or
# changed, and Gemini is only asked to list its models, which uses none of the free quota. It opens an empty batch and undoes it, so
# the site restarts once, and a visitor's scan from those few seconds is lost.
# --connectors-only saves its own record, demo/connectors-proof.log and .json, and never touches the whole proof. It uses Grandma's copy if
# there is one and leaves it alone. If there is none, it asks only from the main Sprite and says so. To test a copy too, press Ask Grandma
# on the page yourself first, and end the link afterwards.
# The log has no address of a stored file, no bucket name, no connector ID and no private link in it.
. "$(dirname "${BASH_SOURCE[0]}")/common.sh"
ONLY=; case "${1:-}" in "") ;; --connectors-only) ONLY=1 ;; *) die "Use: bash scripts/prove.sh [--connectors-only]" ;; esac
real_org; U=$(url "$MAIN"); C=$(url "$REVIEW"); JAR=$(mktemp); LOG=demo/safety-proof.log; T=$(mktemp); FAILED=0; MADE=; CODES=
finish() { [ -z "$MADE" ] || post /api/review/close >/dev/null || true; rm -f "$JAR" "$T"; }
trap finish EXIT
note() { printf '%s\n' "$*" | tee -a "$T"; }
pass() { note "  ok    $*"; }
fail() { note "  FAIL  $*"; FAILED=1; }
code() { local s=$1; shift; on "$s" curl -s -m 30 -o /dev/null -w '%{http_code}' "$@" 2>/dev/null | tr -dc 0-9 || true; }

# Asks each connector from the main Sprite, and with 1 also from Grandma's copy. It only reads.
ask_connectors() {
local K M GW F WANT WHAT C1 C2
for K in gemini tigris box pinecone; do
  M=$(on "$MAIN" sprite-env connectors find $K 2>/dev/null || true); GW=$(echo "$M" | field gateway_base_url)
  if [[ $K = pinecone && $M == *'"match"'* && ! $M =~ \"match\":\ *\"connected\" ]]; then note "        pinecone is not connected to the main Sprite. The search is optional, so it is left out here"; continue; fi
  if [[ ! $M =~ \"match\":\ *\"connected\" || -z $GW ]]; then fail "$K is not connected to the main Sprite, so this proves nothing about it"; continue; fi
  F=; [ "$1" = 0 ] || F=$(on "$REVIEW" sprite-env connectors find $K 2>&1 || true)
  if [ "$1" = 0 ]; then :; elif [[ $F == *'"match"'* && ! $F =~ \"match\":\ *\"connected\" ]]; then pass "$K: the copy is told it may not use it"; else fail "$K: the copy was not clearly refused. In the connector, set Name Prefix to $BASE, leave Sprite Labels empty and turn \"Allow all sprites\" off"; fi
  WANT=200
  case $K in
    gemini) WHAT=v1beta/models ;;
    box)    WHAT=2.0/folders/0/items ;;
    pinecone) WHAT=indexes ;;                              # only a list, which uses none of the free quota
    tigris) WHAT=$FILE                                     # a file from before Box. If there never was one, the bucket itself saying "no such file" (404) shows the way in is open
            [[ $WHAT == */* ]] || { WHAT=$BUCKET_USED/no-such-file; WANT=404; note "        no file was ever filed in Tigris, so this asks for one that isn't there: 404 is the bucket itself answering"; }
            [[ -n $BUCKET_USED && $BUCKET_USED != null ]] || { [ -z "$ONLY" ] || { note "        tigris: no bucket is remembered on this computer, so it is left out here"; continue; }; fail "$K: Shoebox knows no bucket. Deploy with SHOEBOX_BUCKET"; continue; } ;;
  esac
  C1=$(code "$MAIN" "$GW/$WHAT")
  if [ "$1" = 0 ]; then
    CODES="$CODES, \"$K\": {\"main\": ${C1:-0}}"
    [ "$C1" = "$WANT" ] && pass "$K: the main Sprite gets $C1" || fail "$K: the main Sprite got ${C1:-no answer}"; continue
  fi
  C2=$(code "$REVIEW" "$GW/$WHAT"); CODES="$CODES, \"$K\": {\"main\": ${C1:-0}, \"copy\": ${C2:-0}}"
  if [[ $C1 == "$WANT" && $C2 == 4* && $WANT$C2 != 404404 ]]; then pass "$K: the main Sprite gets $C1, the copy gets $C2"; else fail "$K: the main Sprite got ${C1:-no answer}, the copy got ${C2:-no answer}"; fi
done
}

if [ -n "$ONLY" ]; then
  LOG=demo/connectors-proof.log; AT=$(date -u +%Y-%m-%dT%H:%M:%SZ); BOTH=0; FILE=; BUCKET_USED=$BUCKET
  note "Shoebox, the connectors asked again, $AT"
  note "Only reading: no Undo, no checkpoint, no copy made and no deploy"
  for _ in $(seq 10); do G=$(curl -s -m 20 "$C/api/health" || true); [[ $G == *'"role":"review"'* ]] && { BOTH=1; break; }; sp info -o "$ORG" "$REVIEW" >/dev/null 2>&1 || break; sleep "${SHOEBOX_NAP:-2}"; done
  [ $BOTH = 1 ] && pass "Grandma's copy is there and awake. It is used as it is, and stays" || note "        Grandma has no copy that answers, so only the main Sprite is asked. Whether her copy is refused was NOT tested"
  note "The same request, through the connector gateway"
  ask_connectors $BOTH
  [ $FAILED = 0 ] || { note "Result: FAILED"; echo; echo "Something failed, so nothing was saved and the page still shows the older record. Read the lines above. If the copy got anything but a refusal, end her link now."; exit 1; }
  if [ $BOTH = 0 ] && grep -q '"complete": true' demo/connectors-proof.json 2>/dev/null; then echo; echo "There is already a record that tested her copy too, so that one is kept."; exit 0; fi
  [ $BOTH = 1 ] && note "Result: passed" || note "Result: passed, for the main Sprite only"
  cp "$T" "$LOG"; printf '{"at": "%s", "passed": true, "complete": %s, "copy": %s%s}\n' "$AT" "$([ $BOTH = 1 ] && echo true || echo false)" "$([ $BOTH = 1 ] && echo "\"$REVIEW\"" || echo null)" "$CODES" > demo/connectors-proof.json
  say "Saved in $LOG"; echo "The whole proof in demo/safety-proof.log is unchanged. Commit demo/connectors-proof.log and demo/connectors-proof.json, and deploy when you like."
  exit 0
fi

say "Sign in"; sign_in
AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)
S=$(get /api/state); [[ $S == *'"open":true'* ]] && die "A scanning batch is open. Press 'Finish it' on the page first, so this can't undo your work."
[[ $S == *'"undo_mode":"restore"'* ]] || die "Undo works by forking here, which would move your site to another address, so this can't be run."
note "Shoebox safety proof, $AT"

say "An Undo and the originals in Box"
note "An Undo of an empty batch, and an untouched original in Box"
SAME=false; TWICE=0; WAS=$(post /api/archive/original)
if [[ $WAS != *'"whole":true'* ]]; then fail "there is no whole original in Box to look at. Connect Box, scan and save one photo, and run this again"
else
  TWICE=$(echo "$WAS" | field second)
  [ "$TWICE" = 409 ] && pass "Box refuses a second file with the same name ($TWICE), so an original is never written over by an upload" || fail "a second file with the same name got $TWICE from Box, not 409"
  B=$(get /api/health | field boot); BATCH=$(post /api/session/start); TICKET=
  # Only a batch that is new and empty is undone. Without this check, a checkpoint that failed would mean undoing the family's last batch.
  if [[ $BATCH == *'"changes":0,'* && $BATCH == *'"open":true'* ]]; then TICKET=$(post /api/undo | field ticket); fi
  W=$([ -z "$TICKET" ] || watch_rewind "$B")
  if [[ $W == back* ]]; then
    pass "the main Sprite saved a checkpoint, undid an empty batch by rewinding itself, and came back"
    post /api/undo/finish "{\"ticket\":\"$TICKET\"}" >/dev/null
    NOW=$(post /api/archive/original)
    if [ "$NOW" = "$WAS" ]; then SAME=true; pass "the original in Box is unchanged after undoing the empty batch: same fingerprint, same version, same time"; else fail "the original in Box is not the same as before the Undo"; fi
  else fail "the Undo did not finish (${W:-it did not start})"; fi
fi
CODES=", \"undo\": {\"original_unchanged\": $SAME}, \"duplicate\": ${TWICE:-0}"

say "The two computers"
note "The two computers"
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
A=$(get /api/archive); FILE=$(echo "$A" | field sample); BUCKET_USED=$(echo "$A" | field bucket)
ask_connectors 1
note "        Both Sprites carry the label \"$LABEL\", so a connector that let that label in would have let the copy in too."
note "The outside internet, blocked by Fly.io itself"
# Fly.io enforces the network policy outside the Sprite, and a Sprite can only read it. deny_all: the policy is the one rule "deny *".
deny_all() { local j; j=$(printf '%s' "$1" | tr -d '[:space:]'); [[ $j == '{"rules":[{"action":"deny","domain":"*"}]}' || $j == '{"rules":[{"domain":"*","action":"deny"}]}' ]]; }
policy() { sp network-policy show "$1" -o "$ORG" --json 2>/dev/null || true; }
NET=true; net_ok() { pass "$@"; }; net_fail() { fail "$@"; NET=false; }
P=$(policy "$MAIN"); deny_all "$P" && net_ok "$MAIN has a deny-all network policy (deny *), so it can reach no outside website" || net_fail "$MAIN does not have the deny-all network policy (deny *). Set it with: $FLY sprites network-policy set $MAIN -o $ORG --file with the one rule deny *"
for S in "$MAIN" "$REVIEW"; do
  N=$(code "$S" https://example.com/); WHO=$([ "$S" = "$MAIN" ] && echo "the main Sprite" || echo "the copy")
  [[ $N == 000 || -z $N ]] && net_ok "$WHO cannot reach the ordinary internet (example.com gave no answer)" || net_fail "$WHO reached the ordinary internet (example.com answered $N)"
done
E=$(on "$MAIN" sprite-env policy network set '{"rules":[{"domain":"*","action":"deny"}]}' 2>&1 || true)   # the same rule again, so nothing changes even if it were let through
[[ $E == *403* && $E == *network_policy_read_only* ]] && net_ok "from inside $MAIN, changing the network policy is refused (403 network_policy_read_only)" || net_fail "from inside $MAIN, changing the network policy was not refused with 403 network_policy_read_only"
P=$(policy "$MAIN"); deny_all "$P" || net_fail "$MAIN no longer has the deny-all network policy (deny *)"
P=$(policy "$REVIEW"); deny_all "$P" && net_ok "the copy, $REVIEW, inherits the deny-all network policy (deny *) from $MAIN" || net_fail "the copy, $REVIEW, does not have the deny-all network policy (deny *)"
CODES="$CODES, \"network\": {\"deny_all\": $NET}"
[ $FAILED = 0 ] && note "Result: passed" || note "Result: FAILED"

cp "$T" "$LOG"; printf '{"at": "%s", "passed": %s, "copy": "%s"%s}\n' "$AT" "$([ $FAILED = 0 ] && echo true || echo false)" "$REVIEW" "$CODES" > demo/safety-proof.json
say "Saved in $LOG"
[ $FAILED = 0 ] || { echo "Something failed, so the page will not show this as proof. Paste me the log."; exit 1; }
echo "Commit demo/safety-proof.log and demo/safety-proof.json, then run scripts/deploy.sh to show the result on the sample of Grandma's page."
