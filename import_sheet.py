"""One-shot import for a sheet shared by link. Read only columns A:C."""

import re
import sys
from urllib.request import urlopen

import app
from bot_tools import fingerprint, roster


def main(sheet, expected):
    if not re.fullmatch("[a-zA-Z0-9_-]{20,100}", sheet):
        raise ValueError
    url = f"https://docs.google.com/spreadsheets/d/{sheet}/gviz/tq?tqx=out:csv&gid=0&range=A1:C1000&headers=1"
    with urlopen(url, timeout=15) as r:
        names = roster(r.read(1024**2 + 1))
    if fingerprint(names) != expected:
        raise ValueError
    with app.app.app_context():
        app.write()
        app.install_roster(names)
        app.db().commit()
    print("Roster verified:", len(names))


if __name__ == "__main__":
    try:
        main(*sys.argv[1:])
    except (ValueError, OSError, TypeError):
        sys.exit("Roster not changed. Check access or import CSV via /admin.")
