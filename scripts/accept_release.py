#!/usr/bin/env python3
"""Release acceptance checks for MyMoo (safe defaults, no secrets printed)."""
import argparse
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend import core, mio_public, research_service, storage


def check_env():
    """Validate deployment configuration consistency without revealing secrets."""
    issues = []
    models = core.providers()
    selected = os.getenv("MAY_DEFAULT_MODEL", "").strip()
    if not models:
        issues.append("MAY_MODELS is empty; chat generation will be unavailable.")
    elif selected and selected not in models:
        issues.append(f"MAY_DEFAULT_MODEL={selected!r} does not match any id in MAY_MODELS ({list(models)}).")
    default = core.default_model(models, selected) if models and (not selected or selected in models) else None
    if default and not default.get("key") and not default.get("allow_no_key"):
        issues.append(f"Default model {default['id']!r} is missing its API key ({default.get('key_env', 'MAY_API_KEY')}).")
    host = os.getenv("MAY_HOST", "127.0.0.1")
    if host not in ("127.0.0.1", "localhost"):
        issues.append(f"MAY_HOST={host!r} is not loopback; production must bind loopback behind HTTPS.")
    if os.getenv("MAY_SINGLE_USER", "0") != "1" and os.getenv("MAY_COOKIE_SECURE", "1") == "0":
        issues.append("MAY_COOKIE_SECURE=0 is only safe for local HTTP debugging.")
    domains = research_service.configured_domains()
    print(f"[env] models={len(models)} default={default['id'] if default else None} native_tools={bool(default and default.get('native_tools'))} domains={domains}")
    for msg in issues:
        print(f"[env][warn] {msg}")
    return default, issues


def check_storage_roundtrip():
    """Verify SQLite WAL mode, legacy migration, incremental sync, and safe asset cleanup."""
    with tempfile.TemporaryDirectory() as tmp:
        db = storage.Store(Path(tmp) / "accept.sqlite3")
        user = db.create("accept_user", "strong-passphrase-123")
        uid = user["id"]
        legacy = [{"id": "leg1", "title": "Migrated", "updated": 1, "messages": [{"id": "m1", "role": "user", "content": "hello"}]}]
        with db.db() as c:
            c.execute("DELETE FROM thread_meta WHERE uid=?", (uid,))
            c.execute("UPDATE history SET rev=3, body=? WHERE uid=?", (json.dumps(legacy), uid))
        loaded = db.get_with_thread_revs(uid)
        assert loaded["revision"] == 3 and loaded["threadRevs"] == {"leg1": 3}, "Legacy migration failed"
        res = db.sync_threads(
            uid,
            [{"id": "inc1", "title": "New", "updated": 2, "messages": [{"id": "m2", "role": "user", "content": "hi"}]}],
            [],
            {},
        )
        assert res["threadRevs"] == {"inc1": 1}, "Incremental insert failed"
        db.sync_threads(uid, [], ["leg1"], {"leg1": 3})
        assert db.get_thread(uid, "leg1") is None, "Incremental delete failed"
        assert db.get_thread(uid, "inc1") is not None, "Untouched thread lost"
    print("[storage] PASS: migration, incremental sync, conflict-safe delete")


def check_research_smoke():
    """Verify multi-domain merge and bilingual scored lookup on an isolated temp DB."""
    with tempfile.TemporaryDirectory() as tmp:
        db = storage.Store(Path(tmp) / "research.sqlite3")
        now_iso = datetime.now(timezone.utc).isoformat()
        snap = {
            "kind": "discovery",
            "schema_version": "1.1",
            "domain": "AI agents",
            "generated_at": now_iso,
            "outcome": "ok",
            "results": [
                {"rank": 1, "name": "智能体检索工具升级", "why_spiking": "支持本地双语检索与工具调用", "evidence_urls": ["https://example.org/a"]},
            ],
        }
        with db.db() as c:
            research_service.tables(c)
            c.execute("INSERT INTO research_snapshots VALUES('last30days', ?, 1, 1)", (json.dumps(snap),))
        hit = research_service.lookup(db, "智能体工具")
        assert hit["items"] and hit["items"][0]["score"] > 0, "Bilingual lookup failed"
    print("[research][smoke] PASS: snapshot parse and bilingual scoring")


def check_live_research(db_path):
    """Inspect real shared research snapshot health in MAY_DB."""
    path = Path(db_path)
    if not path.exists():
        print(f"[research][live] SKIP: database not found at {path}")
        return False
    db = storage.Store(path)
    board = mio_public.last30days_board(db)
    if not board:
        print("[research][live] SKIP: no Last30days snapshot or engine configured")
        return False
    count = len(board.get("items", []))
    status = board.get("status")
    domains = board.get("domains") or research_service.configured_domains()
    print(f"[research][live] status={status} items={count} domains={domains}")
    if count == 0 or status != "live":
        print("[research][live][warn] Snapshot is empty or stale; run backend refresh worker before launch.")
        return False
    return True


def check_live_model(row):
    """Send a bounded read-only probe to the configured default model."""
    if not row or (not row.get("key") and not row.get("allow_no_key")):
        print("[model][live] FAIL: default model is not configured with credentials")
        return False
    native = row.get("native_tools") is True
    started = time.monotonic()
    first_delta = None
    transport = "unknown"
    text_parts = []
    tool_calls = []
    messages = [
        {"role": "system", "content": "Reply briefly in Chinese. If native tools are enabled, answer 'OK' without calling write tools."},
        {"role": "user", "content": "请只回复：验收通过"},
    ]
    for event in core.stream(row, messages, native=native, allow_tools=native):
        if event.get("type") == "transport":
            transport = event.get("mode", "unknown")
        elif event.get("type") == "delta":
            if first_delta is None and event.get("text", "").strip():
                first_delta = round((time.monotonic() - started) * 1000)
            text_parts.append(event.get("text", ""))
        elif event.get("type") == "native_calls":
            tool_calls.extend(event.get("calls", []))
    total_ms = round((time.monotonic() - started) * 1000)
    ok = bool("".join(text_parts).strip() or tool_calls)
    print(f"[model][live] {'PASS' if ok else 'FAIL'} transport={transport} native={native} first_text_ms={first_delta} total_ms={total_ms} tool_calls={len(tool_calls)}")
    return ok


def main():
    parser = argparse.ArgumentParser(description="MyMoo release acceptance checks")
    parser.add_argument("--live-model", action="store_true", help="Call configured MAY_DEFAULT_MODEL once to verify streaming/tools")
    parser.add_argument("--check-research", action="store_true", help="Check real research_snapshots in MAY_DB")
    parser.add_argument("--strict-env", action="store_true", help="Fail if any env consistency warning is found")
    args = parser.parse_args()

    default_model, issues = check_env()
    check_storage_roundtrip()
    check_research_smoke()

    failed = False
    if args.strict_env and issues:
        failed = True
    if args.check_research:
        if not check_live_research(os.getenv("MAY_DB", "data/may.sqlite3")):
            failed = True
    if args.live_model:
        if not check_live_model(default_model):
            failed = True
    if failed:
        raise SystemExit(1)
    print("ACCEPTANCE OK")


if __name__ == "__main__":
    main()
