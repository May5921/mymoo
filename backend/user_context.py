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
        items.append(f"查一下「{focus[0][:18]}」最近有什么值得关注的变化，做好汇报我")
    try:
        rows = records.listing(store, uid)
        plans = [r for r in rows if r.get("kind") in ("task", "event") and not r.get("done")]
        if plans:
            items.append(f"帮我梳理接下来的计划，先从「{(plans[0].get('title') or '')[:16]}」开始")
    except Exception:
        pass
    defaults = [
        "研究一下最近 AI Agent 的新动向，整理要点放后台做好叫我",
        "结合今天的热点，挑 3 条最值得我看的",
        "每天帮我盯着一件公开的事，有新变化提醒我",
    ]
    for text in defaults:
        if len(items) >= 3:
            break
        items.append(text)
    return items[:3]
