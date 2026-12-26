"""Quick Notes entry point. A second launch talks to the resident process."""

import sys

from quicknotes.app import run

if __name__ == "__main__":
    sys.exit(run(sys.argv))
