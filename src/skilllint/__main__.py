import os
import sys

from skilllint.cli import main

try:
    exit_code = main()
    sys.stdout.flush()
except BrokenPipeError:
    # The reader went away (for example `| head`). Point stdout at devnull so the
    # interpreter's exit-time flush does not print a second error.
    os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
    exit_code = 1
sys.exit(exit_code)
