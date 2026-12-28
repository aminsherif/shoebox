#!/usr/bin/env bash
# Make the Pinecone index, send the descriptions of the samples and of the family's photos, and try one search. Run it after deploy.sh.
# Running it again changes nothing that is right already. If you deleted the index in Pinecone's console, this makes a new one.
#   bash scripts/pinecone.sh
. "$(dirname "${BASH_SOURCE[0]}")/common.sh"
say "Filling the Pinecone index"
on "$MAIN" bash -lc "cd $APP && .venv/bin/python -m shoebox index" || die "It didn't work. The lines above say why. The rest of Shoebox carries on without it."
ok "done. Reload the page, and \"Find photos like this one\" is there"
