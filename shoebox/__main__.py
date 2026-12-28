import sys

if sys.argv[1:] == ["weekly"]:
    from .weekly import run
    sys.exit(run())

if sys.argv[1:] == ["samples"]:
    from .samples import put_up
    sys.exit(put_up())

if sys.argv[1:2] == ["sync"]:
    from .rebuild import run
    sys.exit(run(sys.argv[2:]))

if sys.argv[1:2] == ["index"]:
    from .similar import run
    sys.exit(run(sys.argv[2:]))

from .start import main

main()
