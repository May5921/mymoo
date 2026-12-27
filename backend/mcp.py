"""Lightweight MCP (JSON-RPC 2.0) server for external agents (e.g. Muse).

Exposes two write tools by default and an explicitly authorized diary read tool:
- diary.write: write or append a daily diary entry tagged with the agent's label
- diary.read: read recent diary entries (human and agent-authored)
- note.capture: capture a non-sensitive Keep note

The local encrypted private vault is physically client-side and never reachable here.
"""
import hashlib
import json
import re
import secrets
import time
from datetime import date

from . import memo_assistant, records

PROTOCOL_VERSION = "2025-03-26"
MAX_TOKENS_PER_ACCOUNT = 10
TOKEN_PREFIX = "mymoo_mcp_"

TOOLS = [
    {
        "name": "diary.write",
        "description": (
            "Write or append a daily diary entry in the user's Memo diary timeline. "
            "Entries are tagged with this agent's name and never overwrite human-written diaries."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "date": {
                    "type": "string",
                    "description": "Date in YYYY-MM-DD format (defaults to today).",
                },
                "title": {
                    "type": "string",
                    "description": "Short 1-2 line summary shown on the diary timeline (max 160 chars).",
                },
                "body": {
                    "type": "string",
                    "description": "Full Markdown diary entry body.",
                },
                "mode": {
                    "type": "string",
                    "enum": ["append", "create"],
                    "description": "If 'append' (default), appends to today's existing entry by this same agent.",
                },
            },
            "required": ["title", "body"],
            "additionalProperties": False,
        },
    },
    {
        "name": "diary.read",
        "description": "Read the user's recent diary entries (both human-written and agent-written).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "date": {
                    "type": "string",
                    "description": "Optional exact date filter (YYYY-MM-DD).",
                },
                "query": {
                    "type": "string",
                    "description": "Optional keyword filter across title and body.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 30,
                    "description": "Maximum number of entries to return (default 10).",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "note.capture",
        "description": "Save an ordinary, non-sensitive note to Memo Keep. Rejects secrets and API keys.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Optional short title (max 160 chars).",
                },
                "body": {
                    "type": "string",
                    "description": "Note body text (Markdown allowed).",
                },
                "tags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "maxItems": 8,
                    "description": "Optional tags (max 8).",
                },
            },
            "required": ["body"],
            "additionalProperties": False,
        },
    },
]


def tables(c):
    c.execute(
        "CREATE TABLE IF NOT EXISTS mcp_tokens("
        "id TEXT PRIMARY KEY, "
        "uid TEXT NOT NULL REFERENCES accounts(id), "
        "label TEXT NOT NULL, "
        "digest TEXT UNIQUE NOT NULL, "
        "prefix TEXT NOT NULL, "
        "created INTEGER NOT NULL, "
        "last_used INTEGER NOT NULL DEFAULT 0, "
        "diary_read INTEGER NOT NULL DEFAULT 0 CHECK(diary_read IN (0,1)))"
    )
    # Existing tokens historically included diary.read. Keep that explicit capability
    # visible to owners instead of silently breaking existing integrations. New token
    # INSERTs always store the requested scope (default false).
    if "diary_read" not in {r[1] for r in c.execute("PRAGMA table_info(mcp_tokens)")}:
        c.execute("ALTER TABLE mcp_tokens ADD COLUMN diary_read INTEGER NOT NULL DEFAULT 1 CHECK(diary_read IN (0,1))")
    c.execute(
        "CREATE TABLE IF NOT EXISTS record_authors("
        "uid TEXT NOT NULL, "
        "id TEXT NOT NULL, "
        "author TEXT NOT NULL, "
        "PRIMARY KEY(uid, id))"
    )


def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _clean_label(label):
    if not isinstance(label, str):
        raise ValueError("请填写 Agent 名称")
    value = label.strip()
    if not 1 <= len(value) <= 32 or any(ord(ch) < 32 for ch in value):
        raise ValueError("Agent 名称须为 1–32 个字符")
    return value


def list_tokens(store, uid):
    with store.db() as c:
        tables(c)
        rows = c.execute(
            "SELECT id, label, prefix, created, last_used, diary_read FROM mcp_tokens "
            "WHERE uid=? ORDER BY created DESC",
            (uid,),
        ).fetchall()
    return [
        {
            "id": r[0],
            "label": r[1],
            "prefix": r[2],
            "created": r[3],
            "lastUsed": r[4],
            "diaryRead": bool(r[5]),
        }
        for r in rows
    ]


def create_token(store, uid, label, diary_read=False):
    if type(diary_read) is not bool:
        raise ValueError("读取日记权限必须明确选择")
    clean = _clean_label(label)
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    tid = secrets.token_hex(12)
    now = int(time.time())
    prefix = token[: len(TOKEN_PREFIX) + 6] + "…"
    with store.db() as c:
        tables(c)
        c.execute("BEGIN IMMEDIATE")
        count = c.execute("SELECT count(*) FROM mcp_tokens WHERE uid=?", (uid,)).fetchone()[0]
        if count >= MAX_TOKENS_PER_ACCOUNT:
            raise ValueError(f"每个账号最多创建 {MAX_TOKENS_PER_ACCOUNT} 个 MCP 令牌")
        c.execute(
            "INSERT INTO mcp_tokens(id, uid, label, digest, prefix, created, last_used, diary_read) VALUES(?,?,?,?,?,?,0,?)",
            (tid, uid, clean, _digest(token), prefix, now, int(diary_read)),
        )
    return {
        "id": tid,
        "label": clean,
        "prefix": prefix,
        "created": now,
        "lastUsed": 0,
        "diaryRead": diary_read,
        "token": token,
    }


def revoke_token(store, uid, tid):
    if not isinstance(tid, str) or not re.fullmatch(r"[a-f0-9]{24}", tid):
        raise ValueError("无效令牌 ID")
    with store.db() as c:
        tables(c)
        deleted = c.execute("DELETE FROM mcp_tokens WHERE uid=? AND id=?", (uid, tid)).rowcount
    if not deleted:
        raise ValueError("令牌不存在")
    return {"ok": True}


def restrict_diary_read(store, uid, tid):
    """Allow owners to remove read permission without rotating write tokens."""
    if not isinstance(tid, str) or not re.fullmatch(r"[a-f0-9]{24}", tid):
        raise ValueError("无效令牌 ID")
    with store.db() as c:
        tables(c)
        changed = c.execute("UPDATE mcp_tokens SET diary_read=0 WHERE uid=? AND id=?", (uid, tid)).rowcount
    if not changed:
        raise ValueError("令牌不存在")
    return {"ok": True}


def authenticate(store, header):
    """Resolve an Authorization Bearer token to (uid, label, diary_read) or None."""
    if not isinstance(header, str) or not header.startswith("Bearer "):
        return None
    token = header[7:].strip()
    if not token.startswith(TOKEN_PREFIX) or len(token) > 120:
        return None
    digest = _digest(token)
    now = int(time.time())
    with store.db() as c:
        tables(c)
        row = c.execute(
            "SELECT id, uid, label, diary_read FROM mcp_tokens WHERE digest=?",
            (digest,),
        ).fetchone()
        if not row:
            return None
        c.execute("UPDATE mcp_tokens SET last_used=? WHERE id=?", (now, row[0]))
    return row[1], row[2], bool(row[3])


def _guard_no_secret(text):
    if memo_assistant.SECRET.search(text or ""):
        raise ValueError("检测到疑似密钥或密码；请勿通过 MCP 写入服务器，改用 MyMoo 本机私密便签")


def _set_author(store, uid, record_id, author):
    with store.db() as c:
        tables(c)
        c.execute("INSERT OR REPLACE INTO record_authors(uid, id, author) VALUES(?,?,?)", (uid, record_id, author))


def _call_tool(store, uid, agent_label, name, args, *, diary_read=False):
    if name == "diary.read" and not diary_read:
        raise ValueError("此令牌未获读取日记权限")
    if not isinstance(args, dict):
        raise ValueError("工具参数必须是对象")

    if name == "diary.write":
        allowed = {"date", "title", "body", "mode"}
        if set(args) - allowed:
            raise ValueError("包含未知参数")
        day = args.get("date") or date.today().isoformat()
        if not isinstance(day, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            raise ValueError("date 必须为 YYYY-MM-DD")
        date.fromisoformat(day)
        title = args.get("title")
        body = args.get("body")
        if not isinstance(title, str) or not title.strip() or len(title) > 160:
            raise ValueError("title 须为 1–160 字符")
        if not isinstance(body, str) or not body.strip():
            raise ValueError("body 不能为空")
        mode = args.get("mode", "append")
        if mode not in ("append", "create"):
            raise ValueError("mode 必须为 append 或 create")
        _guard_no_secret(title)
        _guard_no_secret(body)

        if mode == "append":
            existing = [
                x for x in records.listing(store, uid)
                if x["kind"] == "diary" and x["date"] == day and x.get("author") == agent_label
            ]
            if existing:
                target = existing[0]
                merged_body = target["body"].rstrip() + "\n\n---\n\n" + body.strip()
                saved = records.save(
                    store,
                    uid,
                    {
                        "id": target["id"],
                        "revision": target["revision"],
                        "kind": "diary",
                        "title": title.strip(),
                        "body": merged_body,
                        "date": day,
                        "origin": "自动",
                    },
                )
                _set_author(store, uid, saved["id"], agent_label)
                return {
                    "id": saved["id"],
                    "date": saved["date"],
                    "title": saved["title"],
                    "author": agent_label,
                    "action": "appended",
                }

        saved = records.save(
            store,
            uid,
            {
                "kind": "diary",
                "title": title.strip(),
                "body": body.strip(),
                "date": day,
                "origin": "自动",
            },
        )
        _set_author(store, uid, saved["id"], agent_label)
        return {
            "id": saved["id"],
            "date": saved["date"],
            "title": saved["title"],
            "author": agent_label,
            "action": "created",
        }

    if name == "diary.read":
        allowed = {"date", "query", "limit"}
        if set(args) - allowed:
            raise ValueError("包含未知参数")
        day_filter = args.get("date", "")
        if day_filter:
            if not isinstance(day_filter, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day_filter):
                raise ValueError("date 必须为 YYYY-MM-DD")
        query = (args.get("query") or "").strip().lower() if isinstance(args.get("query", ""), str) else ""
        limit = args.get("limit", 10)
        if type(limit) is not int or not 1 <= limit <= 30:
            raise ValueError("limit 必须为 1–30 的整数")
        entries = [x for x in records.listing(store, uid) if x["kind"] == "diary"]
        if day_filter:
            entries = [x for x in entries if x["date"] == day_filter]
        if query:
            entries = [x for x in entries if query in (x["title"] + "\n" + x["body"]).lower()]
        entries.sort(key=lambda x: (x["date"], x["updated"]), reverse=True)
        return {
            "items": [
                {
                    "id": x["id"],
                    "date": x["date"],
                    "title": x["title"],
                    "body": x["body"][:8000],
                    "author": x.get("author") or "self",
                }
                for x in entries[:limit]
            ]
        }

    if name == "note.capture":
        allowed = {"title", "body", "tags"}
        if set(args) - allowed:
            raise ValueError("包含未知参数")
        body = args.get("body")
        title = args.get("title", "")
        tags = args.get("tags")
        if not isinstance(body, str) or not body.strip():
            raise ValueError("body 不能为空")
        if not isinstance(title, str) or len(title) > 160:
            raise ValueError("title 过长")
        _guard_no_secret(title)
        _guard_no_secret(body)
        payload = {
            "kind": "note",
            "title": title.strip() or body.strip().splitlines()[0][:80],
            "body": body.strip(),
            "origin": "自动",
        }
        if tags is not None:
            payload["tags"] = tags
        saved = records.save(store, uid, payload)
        _set_author(store, uid, saved["id"], agent_label)
        return {
            "id": saved["id"],
            "title": saved["title"],
            "author": agent_label,
            "action": "created",
        }

    raise ValueError(f"未知工具：{name}")


def _rpc_error(rpc_id, code, message):
    return {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": code, "message": message}}


def handle_rpc(store, uid, agent_label, payload, *, diary_read=False):
    """Process one JSON-RPC 2.0 MCP message. Returns (status_code, dict | None)."""
    if not isinstance(payload, dict) or payload.get("jsonrpc") != "2.0":
        return 400, _rpc_error(None, -32600, "Invalid JSON-RPC 2.0 request")
    method = payload.get("method")
    rpc_id = payload.get("id")
    params = payload.get("params") or {}
    if not isinstance(method, str):
        return 400, _rpc_error(rpc_id, -32600, "Missing method")

    # Notifications have no id and return 202 Accepted with no body.
    if "id" not in payload and method.startswith("notifications/"):
        return 202, None

    if method == "initialize":
        return 200, {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "mymoo-memo", "version": "1.0.0"},
            },
        }
    if method == "ping":
        return 200, {"jsonrpc": "2.0", "id": rpc_id, "result": {}}
    if method == "tools/list":
        return 200, {"jsonrpc": "2.0", "id": rpc_id, "result": {"tools": [tool for tool in TOOLS if diary_read or tool["name"] != "diary.read"]}}
    if method == "tools/call":
        if not isinstance(params, dict) or not isinstance(params.get("name"), str):
            return 200, _rpc_error(rpc_id, -32602, "Missing tool name")
        try:
            result = _call_tool(store, uid, agent_label, params["name"], params.get("arguments", {}), diary_read=diary_read)
            return 200, {
                "jsonrpc": "2.0",
                "id": rpc_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
                    "isError": False,
                },
            }
        except ValueError as exc:
            return 200, {
                "jsonrpc": "2.0",
                "id": rpc_id,
                "result": {
                    "content": [{"type": "text", "text": str(exc)[:300]}],
                    "isError": True,
                },
            }
    return 200, _rpc_error(rpc_id, -32601, f"Method not found: {method}")
