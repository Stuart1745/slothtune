"""The installed app's entry point (decision 263): with no command it starts the app (``gui``) and opens
the browser, as Sloth Tune.cmd does from the repo; with one it runs that command, as
``py -3.12 tools/slothtune <command>`` would."""
import sys

from slothtune.cli import main

if __name__ == "__main__":
    args = sys.argv[1:]
    # macOS passes -psn_... to an app opened from Finder on older systems: not a command.
    args = [a for a in args if not a.startswith("-psn_")]
    sys.exit(main(args or ["gui"]))
