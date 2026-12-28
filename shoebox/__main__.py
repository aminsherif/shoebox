import sys

if sys.argv[1:] == ["weekly"]:
    from .weekly import run
    sys.exit(run())

if sys.argv[1:] == ["samples"]:
    from .samples import put_up
    sys.exit(put_up())

from .server import main

main()
