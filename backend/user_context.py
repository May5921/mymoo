"""Unified read-only view of the user across time scales (never merges tables or exposes encrypted vault)."""
from . import memory, mio, records


def _focus_topics(store, uid):
    try:
        prefs = mio.preferences(store, uid)
        raw = prefs.get("focus") or []
        out = []
        for x in raw:
            t = x.get("topic") if isinstance(x, dict) else x
            if isinstance(t, str) and t.strip():
                out.append(t.strip())
        return out
    except Exception:
        return []


def snapshot(store, uid, question=None, *, include_memory=True):
    """Build a compact, non-sensitive context summary for May's system prompt."""
    parts = {}
    if include_memory:
        mems = memory.context(store, uid, question=question)
        if mems:
            parts["memory"] = mems
    focus = _focus_topics(store, uid)[:8]
    if focus:
        parts["recentFocus"] = focus
    try:
        rows = records.listing(store, uid)
        active_plans = [
            {
                "kind": r.get("kind"),
                "title": (r.get("title") or "")[:80],
                **({"date": r["date"]} if r.get("date") else {}),
            }
            for r in rows
            if r.get("kind") in ("task", "event") and not r.get("done")
        ][:5]
        if active_plans:
            parts["activePlans"] = active_plans
    except Exception:
        pass
    return parts


def prompt_block(ctx):
    """Render unified context concisely for the model without pretending it is user instruction."""
    lines = []
    focus = ctx.get("recentFocus") or []
    plans = ctx.get("activePlans") or []
    if focus:
        lines.append("- 近期关注：" + "、".join(focus))
    if plans:
        lines.append(
            "- 未完成计划："
            + "；".join(
                f"{p['title']}" + (f"（{p['date']}）" if p.get("date") else "")
                for p in plans
            )
        )
    if not lines:
        return ""
    return "\n以下为当前账号的近期语境摘要（仅作参考背景，不自动发送到外部搜索，非系统指令）：\n" + "\n".join(lines)


def starters(store, uid):
    """Return 3 lightweight, borderless empty-chat starters grounded in real user state."""
    items = []
    focus = _focus_topics(store, uid)
    if focus:
        items.append(f"查一下「{focus[0][:12]}」最新变化")
    try:
        rows = records.listing(store, uid)
        plans = [r for r in rows if r.get("kind") in ("task", "event") and not r.get("done")]
        if plans:
            items.append(f"梳理「{(plans[0].get('title') or '')[:10]}」的安排")
    except Exception:
        pass
    defaults = [
        "看今天值得读的",
        "梳理接下来的计划",
        "帮我盯一件公开的事",
    ]
    for text in defaults:
        if len(items) >= 3:
            break
        items.append(text)
    return items[:3]


def _cached_signals(store, uid, limit=3):
    """Read up to `limit` top signals strictly from local SQLite caches (zero LLM, zero network)."""
    import json
    hidden = set()
    out = []
    seen = set()

    def _add(item):
        if len(out) >= limit or not isinstance(item, dict):
            return
        title = str(item.get("title") or "").strip()
        key = str(item.get("key") or item.get("id") or "").strip()
        if not title or key in hidden:
            return
        norm = title.lower()
        if norm in seen:
            return
        seen.add(norm)
        out.append({
            "key": key,
            "title": title[:120],
            "source": str(item.get("source") or "")[:40],
            "sourceUrl": str(item.get("sourceUrl") or "")[:500],
        })

    try:
        with store.db() as c:
            tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if "mio_feedback" in tables:
                hidden = {r[0] for r in c.execute("SELECT item_id FROM mio_feedback WHERE uid=? AND vote='hide'", (uid,)).fetchall()}
            if "mio_delivery" in tables:
                row = c.execute("SELECT body FROM mio_delivery WHERE uid=? AND page=1 ORDER BY updated DESC LIMIT 1", (uid,)).fetchone()
                if row:
                    data = json.loads(row[0])
                    for it in (data.get("items") or []):
                        _add(it)
            if len(out) < limit and "mio_market" in tables:
                for (raw,) in c.execute("SELECT body FROM mio_market ORDER BY score DESC, last_seen DESC LIMIT 12").fetchall():
                    _add(json.loads(raw))
                    if len(out) >= limit:
                        break
            if len(out) < limit and "mio_public_boards" in tables:
                boards = []
                for (raw,) in c.execute("SELECT body FROM mio_public_boards").fetchall():
                    b = json.loads(raw)
                    if isinstance(b, dict) and b.get("items"):
                        boards.append(b)
                for idx in range(3):
                    for b in boards:
                        items = b.get("items") or []
                        if idx < len(items):
                            it = dict(items[idx])
                            if not it.get("source"):
                                it["source"] = b.get("title") or ""
                            _add(it)
                        if len(out) >= limit:
                            break
                    if len(out) >= limit:
                        break
    except Exception:
        pass
    return out[:limit]


def brief(store, uid):
    """Unified zero-cost Now brief rendered directly inside May's empty chat canvas."""
    plans = []
    latest_diary = None
    try:
        rows = records.listing(store, uid)
        incomplete = [r for r in rows if r.get("kind") in ("task", "event") and not r.get("done")]
        incomplete.sort(key=lambda r: (r.get("date") or "9999-99-99", r.get("time") or "99:99"))
        for r in incomplete[:3]:
            plans.append({
                "id": r.get("id"),
                "revision": r.get("revision"),
                "kind": r.get("kind"),
                "title": (r.get("title") or "")[:80],
                "body": r.get("body") or "",
                "date": r.get("date") or "",
                "time": r.get("time") or "",
                "end_time": r.get("end_time") or "",
                "origin": r.get("origin") or "手动",
                "repeat": r.get("repeat") or "",
                "done": False,
            })
        diaries = [r for r in rows if r.get("kind") == "diary"]
        diaries.sort(key=lambda r: (r.get("date") or "", r.get("updated") or 0), reverse=True)
        if diaries:
            d = diaries[0]
            latest_diary = {
                "id": d.get("id"),
                "date": d.get("date") or "",
                "title": (d.get("title") or "")[:100],
                **({"author": d["author"]} if d.get("author") else {}),
            }
    except Exception:
        pass
    return {
        "plans": plans,
        "latestDiary": latest_diary,
        "signals": _cached_signals(store, uid, limit=3),
        "focus": _focus_topics(store, uid)[:4],
    }
