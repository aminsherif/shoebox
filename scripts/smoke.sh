#!/usr/bin/env bash
# Prove on real Sprites what the local tests can't: save itself, make a public copy that the archive refuses, rewind itself.
# What it learns is written to data/platform.json on the Sprite, so Shoebox uses a fallback for anything that failed.
. "$(dirname "${BASH_SOURCE[0]}")/common.sh"
real_org; U=$(url "$MAIN"); OUT=smoke-output; mkdir -p "$OUT"; JAR=$(mktemp); trap 'rm -f "$JAR"' EXIT; FAILED=0; REVIEW_MODE=fork; UNDO_MODE=restore; EMPTY='{}'
[ "$MAIN" = "$BASE" ] && OTHER=$BASE-b || OTHER=$BASE
[ -f demo/table/"$(ls demo/table | head -n1)" ] || die "There is no sample photo to scan."
SAMPLE=demo/table/$(ls demo/table | head -n1)
get()  { curl -sS -m 90 -b "$JAR" -c "$JAR" "$U$1" || true; }
post() { curl -sS -m 170 -b "$JAR" -c "$JAR" -H 'X-Shoebox: 1' -H 'Content-Type: application/json' -d "${2-$EMPTY}" "$U$1" || true; }
need() { if [[ $1 == *$2* ]]; then ok "$3"; else bad "$3"; echo "        got: ${1:0:300}"; FAILED=1; return 1; fi; }

say "0. Sign in"
CODE="${SHOEBOX_PASSCODE:-}"; [ -n "$CODE" ] || { read -rsp "  Owner passcode from deploy.sh: " CODE; echo; }
[[ $(get /api/health) == *main* ]] || die "Shoebox is not answering at $U. Run scripts/deploy.sh first."
[[ $(printf '{"passcode":"%s"}' "$CODE" | curl -sS -b "$JAR" -c "$JAR" -H 'X-Shoebox: 1' -H 'Content-Type: application/json' -d @- "$U/api/login") == *true* ]] || die "That passcode was not accepted."
ok "signed in"
S=$(get /api/state); [[ $S == *'"open":true'* ]] && die "A scanning batch is open. Press 'Finish it' on the page first, so this test can't undo your work."
save_modes() { on "$MAIN" bash -c "cd $APP/data && printf '{\"undo\":\"$UNDO_MODE\",\"review\":\"$REVIEW_MODE\"}' > platform.json"; }
save_modes

scan() { # caption: scans a sample as the owner, and prints the saved photo
  local id; id=$(curl -sS -m 170 -b "$JAR" -c "$JAR" -H 'X-Shoebox: 1' -F "front=@$SAMPLE;type=image/jpeg" "$U/api/scan" | field id)
  [ -n "$id" ] || { echo "no scan"; return; }
  # The Amharic letters end up in the file's name, so this also proves that the archive takes such names.
  post "/api/scan/$id/save" "{\"date_from\":\"1936\",\"caption\":\"$1 \\u1230\\u120b\\u121d\",\"people\":[]}"
}

say "1. It saves itself, then scans"
A=$(scan "Smoke test one"); need "$A" '"decade":"1930s"' "checkpoint taken, photo scanned, date written" || die "Shoebox can't save a checkpoint of itself, so nothing else can work. Logs: $FLY sprites services logs -o $ORG $MAIN http"
PLATE=$(on "$MAIN" bash -c "cd $APP && ls -t data/photos/*/1936*.jpg | head -n1 | xargs exiftool -s3 -DateTimeOriginal" || true); need "$PLATE" "1936:07:01" "exiftool reads 1936 back from the file" || true
T=$(get /api/archive); echo "$T" > "$OUT/archive.json"; ARCHIVE=$(echo "$T" | field name); SAMPLE_FILE=$(echo "$T" | field sample); BUCKET_USED=$(echo "$T" | field bucket)
[ "$ARCHIVE" = null ] && ARCHIVE=
if [ -z "$ARCHIVE" ]; then bad "neither Box nor Tigris is connected. Set one up with Name Prefix $BASE (see HANDOFF.md)"; FAILED=1
elif [[ $A == *'"in_box":true'* && $A == *"\"archive\":\"$ARCHIVE\""* ]]; then ok "$ARCHIVE took the raw capture and the finished copy"
else bad "$ARCHIVE is connected but has not taken the files"; echo "        $(on "$MAIN" bash -lc "cd $APP && .venv/bin/python -c 'from shoebox import config, shelf; print(shelf.report(config.load())[1])'" || true)"
  echo "        The reason is in: $FLY sprites services logs -o $ORG $MAIN http"; FAILED=1; fi
if [ "$ARCHIVE" = Tigris ] && [[ $SAMPLE_FILE == */* ]]; then
  # The file that was just stored, asked for by a stranger, at each address a public bucket would have.
  for A1 in "https://t3.storage.dev/$SAMPLE_FILE" "https://$BUCKET_USED.t3.storage.dev/${SAMPLE_FILE#*/}" "https://$BUCKET_USED.t3.tigrisfiles.io/${SAMPLE_FILE#*/}"; do
    C=$(curl -s -m 20 -o /dev/null -w '%{http_code}' "$A1" || true); HOST=${A1#https://}; HOST=${HOST%%/*}
    if [[ $C == 4* ]]; then ok "a stranger gets $C from $HOST"; elif [[ $C == [23]* ]]; then bad "ANYONE CAN READ THE BUCKET ($HOST gave $C). Make it private in the Tigris dashboard before you scan more"; FAILED=1; else echo "        $HOST did not answer ($C), so there is nothing public there"; fi
  done
fi

say "2. It makes a public copy that the archive refuses"
R=$(post /api/review/create); L=$(echo "$R" | field url)
if [[ $R == *'"mode":"fork"'* ]]; then
  ok "the fork was made"
  for _ in $(seq 30); do G=$(curl -s -m 20 "$(url "$REVIEW")/api/health" || true); [[ $G == *review* ]] && break; sleep 2; done
  need "${G:-}" '"role":"review"' "the copy answers on its own public address, with no sign in" || REVIEW_MODE=readonly
  need "$(curl -s -m 20 "$L")" "Do you remember these" "the private link opens" || REVIEW_MODE=readonly
  [ "$(curl -s -m 20 -o /dev/null -w '%{http_code}' "$(url "$REVIEW")/")" = 404 ] && ok "without the link it shows nothing" || { bad "the copy shows something without the link"; FAILED=1; REVIEW_MODE=readonly; }
  # Refused is what we want, for both archives. Then try the main Sprite's own address from the copy, which must fail too.
  CONNECTED=0
  for K in box tigris; do
    F=$(on "$REVIEW" sprite-env connectors find $K 2>&1 || true); echo "$F" > "$OUT/$K-from-copy.json"
    if [[ $F == *'"match"'* && ! $F =~ \"match\":\ *\"connected\" ]]; then ok "the copy is told it may not use $K"; else bad "the copy may be able to use $K. Fix the connector: Name Prefix $BASE, no labels, not all sprites"; FAILED=1; REVIEW_MODE=readonly; fi
    M=$(on "$MAIN" sprite-env connectors find $K 2>/dev/null || true); [[ $M =~ \"match\":\ *\"connected\" ]] || continue
    GW=$(echo "$M" | field gateway_base_url); [ -n "$GW" ] || continue
    CONNECTED=1; WHAT=2.0/folders/0
    if [ $K = tigris ]; then WHAT=$SAMPLE_FILE; [[ $WHAT == */* ]] || { echo "        nothing is stored in Tigris yet, so there is no file to try from the copy"; continue; }; fi
    C1=$(on "$MAIN" curl -s -o /dev/null -w '%{http_code}' "$GW/$WHAT" | tr -dc 0-9 || true); C2=$(on "$REVIEW" curl -s -o /dev/null -w '%{http_code}' "$GW/$WHAT" | tr -dc 0-9 || true)
    if [[ $C1 == 200 && $C2 == 4* ]]; then ok "same $K address: main gets $C1, the copy gets $C2"; else bad "same $K address: main got $C1, the copy got $C2"; FAILED=1; [[ $C2 == 2* ]] && REVIEW_MODE=readonly; fi
  done
  [ $CONNECTED = 1 ] || { bad "no archive is connected to the main Sprite, so the refusal is only half proved"; FAILED=1; }
  P=$(need "$(post /api/review/pull)" '"new":0' "the main Sprite can fetch fixes from the copy") && echo "$P" || { echo "$P"; FAILED=1; REVIEW_MODE=readonly; }
else bad "the fork was refused: $R"; FAILED=1; REVIEW_MODE=readonly; fi
post /api/review/close >/dev/null || true
[ "$REVIEW_MODE" = readonly ] && echo "        Fallback: Ask Grandma will be a page for looking only."

say "3. It rewinds itself while the page reconnects"
watch_rewind() { # boot id before. Asks the page's own question once a second and notes each answer.
  local t0=$SECONDS down="" h; : > "$OUT/rewind.log"
  while (( SECONDS - t0 < 240 )); do
    h=$(curl -s -m 5 "$U/api/health" || true); echo "$((SECONDS - t0))s ${h:-no answer}" >> "$OUT/rewind.log"
    if [[ $h != *'"ok"'* ]]; then down=1
    elif [[ $h == *failed* ]]; then echo failed; return
    elif [[ $h == *moved* ]]; then echo "moved $((SECONDS - t0))"; return
    elif [[ $h != *"$1"* && $h == *'"undo":null'* ]]; then echo "back $((SECONDS - t0)) ${down:+after going quiet}"; return; fi
    sleep 1
  done; echo timeout
}
B=$(get /api/health | field boot); K=$(post /api/undo); T=$(echo "$K" | field ticket)
[ -n "$T" ] || { bad "Undo did not start: $K"; FAILED=1; }
W=$(watch_rewind "$B")
if [[ $W == back* ]]; then
  ok "it rewound and came back in $W seconds" 
  S=$(get /api/state); [[ $S != *"Smoke test one"* && $S == *'"owner":true'* ]] && ok "the test photo is gone from the catalog and you are still signed in" || { bad "the test photo is still there"; UNDO_MODE=fork; FAILED=1; }
  need "$(post /api/undo/finish "{\"ticket\":\"$T\"}")" set_aside "the archive copies were dealt with" || true
else
  bad "restoring itself did not work ($W). Details: $OUT/rewind.log"; on "$MAIN" cat "$APP/data/undo.json" 2>/dev/null | tee "$OUT/undo-error.json" || true; echo; UNDO_MODE=fork; FAILED=1
fi
save_modes

if [ "$UNDO_MODE" = fork ]; then
  say "3b. Fallback: Undo by forking from the earlier checkpoint"
  if [ "$REVIEW_MODE" = readonly ] && [[ $R != *'"mode":"fork"'* ]]; then bad "forking did not work either, so Undo is not available on this account"
  else
    K=$(post /api/undo); [[ $K == *ticket* ]] || bad "it did not start: $K"
    W=$(watch_rewind none-such); N=$(url "$OTHER")
    if [[ $W == moved* ]]; then
      for _ in $(seq 30); do G=$(curl -s -m 20 "$N/api/health" || true); [[ $G == *main* ]] && break; sleep 2; done
      need "${G:-}" '"role":"main"' "the computer from before the batch is up at $N, and the old address sends people there" || true
      echo "        From now on the main Sprite is $OTHER. Run deploy with care: see HANDOFF.md, \"If Undo had to fork\"."
    else bad "that did not work either ($W)"; fi
  fi
fi

say "4. Gemini"
if on "$MAIN" sprite-env connectors find gemini 2>/dev/null | grep -Eq '"match": *"connected"'; then ok "connected. Try one live photo on the page to be sure the model answers"; else bad "not connected. The samples and rough guesses still work"; fi

say "What Shoebox will use:  Undo by $UNDO_MODE.  Ask Grandma by $REVIEW_MODE.  Files go to ${ARCHIVE:-no archive yet}."
sp spend-limit -o "$ORG" "$MAIN" || true
echo "Your page: $U"
[ "$FAILED" = 0 ] && echo "Everything passed." || { echo "Something failed above. The full record is in $OUT/."; exit 1; }
