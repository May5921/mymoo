"""Local operator-only password reset. Preserves the existing owner UID and all data."""
import os
from getpass import getpass
from pathlib import Path
from backend.storage import Store

def main():
    path=Path(os.environ.get("MAY_DB","data/may.sqlite3"))
    if not path.is_file():raise SystemExit("Existing MAY_DB not found; refusing to create a replacement database.")
    store=Store(path)
    owner=store.owner()
    if not owner:raise SystemExit("Existing may owner not found.")
    first=getpass("New owner password (8–128 characters): ")
    if first!=getpass("Repeat password: "):raise SystemExit("Passwords do not match.")
    store.reset_password(owner["id"],first)
    print("Owner password updated. Existing data preserved; previous sessions revoked.")

if __name__=="__main__":main()
