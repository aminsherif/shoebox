#!/usr/bin/env bash
# Put the 12 public domain samples on the public shelf in Box (Shoebox/Public samples), with their dated copies by decade, an Archive
# Index.md and a Needs Grandma.md. The front page shows them under Inside Box. Running it again uploads nothing that is already there. Run it after deploy.sh.
#   bash scripts/samples.sh
. "$(dirname "${BASH_SOURCE[0]}")/common.sh"
say "Uploading the public samples to Box"
on "$MAIN" bash -lc "cd $APP && .venv/bin/python -m shoebox samples" || die "Not all of them are there. The lines above say why."
ok "done. The page may take up to ten minutes to notice"
