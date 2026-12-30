"""Hands `python -m wormhole` over to musicamea.

The update in the web UI re-executes the running server under its old name, with the old
variable for the env file. Needed until install.sh has moved the server
(server/migrate-wormhole.sh).
"""

import os
import sys

if "WORMHOLE_ENV" in os.environ:
    os.environ.setdefault("MUSICAMEA_ENV", os.environ["WORMHOLE_ENV"])

from musicamea.__main__ import main  # noqa: E402  (after the environment is set)

if __name__ == "__main__":
    sys.exit(main())
