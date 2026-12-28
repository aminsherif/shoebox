#!/usr/bin/env bash
# Prove on the live site that Grandma's copy can't use Gemini, Tigris or Box, and that an Undo leaves the originals in Box alone.
# Keeps the log.
#   bash scripts/prove.sh
# Uses her copy if there is one, and leaves it alone. If there is none, it makes one and removes it at the end. No photo is scanned or
# changed, and Gemini is only asked to list its models, which uses none of the free quota. It opens an empty batch and undoes it, so
# the site restarts once, and a visitor's scan from those few seconds is lost.
# The log has no address of a stored file, no bucket name, no connector ID and no private link in it.
. "$(dirname "${BASH_SOURCE[0]}")/common.sh"
real_org; U=$(url "$MAIN"); C=$(url "$REVIEW"); JAR=$(mktemp); LOG=demo/safety-proof.log; T=$(mktemp); FAILED=0; MADE=; CODES=
finish() { [ -z "$MADE" ] || post /api/review/close >/dev/null || true; rm -f "$JAR" "$T"; }
trap finish EXIT
note() { printf '%s\n' "$*" | tee -a "$T"; }
pass() { note "  ok    $*"; }
fail() { note "  FAIL  $*"; FAILED=1; }
code() { local s=$1; shift; on "$s" curl -s -m 30 -o /dev/null -w '%{http_code}' "$@" 2>/dev/null | tr -dc 0-9 || true; }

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
for K in gemini tigris box; do
  M=$(on "$MAIN" sprite-env connectors find $K 2>/dev/null || true); GW=$(echo "$M" | field gateway_base_url)
  if [[ ! $M =~ \"match\":\ *\"connected\" || -z $GW ]]; then fail "$K is not connected to the main Sprite, so this proves nothing about it"; continue; fi
  F=$(on "$REVIEW" sprite-env connectors find $K 2>&1 || true)
  if [[ $F == *'"match"'* && ! $F =~ \"match\":\ *\"connected\" ]]; then pass "$K: the copy is told it may not use it"; else fail "$K: the copy was not clearly refused. In the connector, set Name Prefix to $BASE, leave Sprite Labels empty and turn \"Allow all sprites\" off"; fi
  WANT=200
  case $K in
    gemini) WHAT=v1beta/models ;;
    box)    WHAT=2.0/folders/0/items ;;
    tigris) WHAT=$FILE                                     # a file from before Box. If there never was one, the bucket itself saying "no such file" (404) shows the way in is open
            [[ $WHAT == */* ]] || { WHAT=$BUCKET_USED/no-such-file; WANT=404; note "        no file was ever filed in Tigris, so this asks for one that isn't there: 404 is the bucket itself answering"; }
            [[ -n $BUCKET_USED && $BUCKET_USED != null ]] || { fail "$K: Shoebox knows no bucket. Deploy with SHOEBOX_BUCKET"; continue; } ;;
  esac
  C1=$(code "$MAIN" "$GW/$WHAT"); C2=$(code "$REVIEW" "$GW/$WHAT"); CODES="$CODES, \"$K\": {\"main\": ${C1:-0}, \"copy\": ${C2:-0}}"
  if [[ $C1 == "$WANT" && $C2 == 4* && $WANT$C2 != 404404 ]]; then pass "$K: the main Sprite gets $C1, the copy gets $C2"; else fail "$K: the main Sprite got ${C1:-no answer}, the copy got ${C2:-no answer}"; fi
done
note "        Both Sprites carry the label \"$LABEL\", so a connector that let that label in would have let the copy in too."
N=$(code "$REVIEW" https://example.com/)
[[ $N == [23]* ]] && note "  note  the copy can still reach the ordinary internet. Fly.io lets only an account token change that, and Shoebox keeps none" || note "  note  the copy could not reach the ordinary internet (${N:-no answer})"
[ $FAILED = 0 ] && note "Result: passed" || note "Result: FAILED"

cp "$T" "$LOG"; printf '{"at": "%s", "passed": %s, "copy": "%s"%s}\n' "$AT" "$([ $FAILED = 0 ] && echo true || echo false)" "$REVIEW" "$CODES" > demo/safety-proof.json
say "Saved in $LOG"
[ $FAILED = 0 ] || { echo "Something failed, so the page will not show this as proof. Paste me the log."; exit 1; }
echo "Commit demo/safety-proof.log and demo/safety-proof.json, then run scripts/deploy.sh to show the result on the sample of Grandma's page."
