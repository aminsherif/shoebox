import sys

if sys.argv[1:] == ["weekly"]:
    from .weekly import run
    sys.exit(run())

from .server import main

main()
