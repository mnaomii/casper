r"""Print a portal_users.yaml snippet with a PBKDF2 hash (card C2.1). Never writes files.

    py portal\hashpw.py --user ana --display-name Ana --host DESK-01 --zone desk
"""

from __future__ import annotations

import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from users import hash_password  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate a portal_users.yaml entry")
    parser.add_argument("--user", required=True)
    parser.add_argument("--display-name")
    parser.add_argument("--host")
    parser.add_argument("--zone")
    parser.add_argument("--password", help="demo/test convenience only; omit to be prompted")
    args = parser.parse_args(argv)
    password = args.password
    if password is None:
        password = getpass.getpass("Password: ")
        if getpass.getpass("Password (again): ") != password:
            print("ERROR: passwords do not match", file=sys.stderr)
            return 1
    if not password:
        print("ERROR: empty password", file=sys.stderr)
        return 1
    user = args.user.strip().lower()
    display = args.display_name or user.capitalize()
    print(f"  {user}:")
    print(f'    display_name: "{display}"')
    print(f"    host: {args.host or 'null'}")
    print(f"    zone: {args.zone or 'null'}")
    print(f'    password_hash: "{hash_password(password)}"')
    return 0


if __name__ == "__main__":
    sys.exit(main())
