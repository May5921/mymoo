"""Shared public research service; no account data or separate persistence."""
import hashlib
import json
import logging
import math
import os
import re
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

LOG = logging.getLogger("may.research.service")
MAX_DOMAINS = 6
REFRESH_INTERVAL = 21600
STOPWORDS = frozenset({"the", "and", "for", "with", "that", "this", "from", "are", "was", "have", "has", "not", "but", "into", "over", "about", "what", "how", "why", "who", "new", "more", "most", "out"})
CJK_RUN = re.compile(r"[\u3400-\u9fff]+")
TOKEN_RE = re.compile(r"[a-z0-9_+-]{2,}|[\u3400-\u9fff]+")


def tables(c):
    c.execute(
        "CREATE TABLE IF NOT EXISTS research_snapshots("
        "provider TEXT PRIMARY KEY, body TEXT NOT NULL, updated INTEGER NOT NULL, attempted INTEGER NOT NULL)"
    )


def configured_domains():
    """Return deduplicated public research domains (supports legacy single-domain env)."""
    raw = os.getenv("MAY_LAST30DAYS_DOMAINS", "").strip()
    if raw:
        items = [part.strip()[:80] for part in re.split(r"[,;\n，；]+", raw) if part.strip()]
    else:
        single = os.getenv("MAY_LAST30DAYS_DOMAIN", "AI agents").strip()[:80]
        items = [single or "AI agents"]
    seen = set()
    out = []
    for item in items:
        key = item.lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(item)
        if len(out) >= MAX_DOMAINS:
            break
    return out


def _provider_key(domain, index=0):
    if index == 0:
        return "last30days"
    digest = hashlib.sha256(domain.lower().encode()).hexdigest()[:12]
    return f"last30days:{digest}"


def snapshot(store):
    """Return the primary (legacy-compatible) discovery snapshot."""
    with store.db() as c:
        tables(c)
        hit = c.execute("SELECT body FROM research_snapshots WHERE provider='last30days'").fetchone()
    return json.loads(hit[0]) if hit else None


def snapshots(store):
    """Return all stored Last30days domain snapshots sorted with primary first."""
    with store.db() as c:
        tables(c)
        rows = c.execute(
            "SELECT provider, body, updated FROM research_snapshots "
            "WHERE provider='last30days' OR provider LIKE 'last30days:%' "
            "ORDER BY CASE WHEN provider='last30days' THEN 0 ELSE 1 END, provider ASC"
        ).fetchall()
    result = []
    for provider, raw, updated in rows:
        try:
            data = json.loads(raw)
        except (ValueError, TypeError):
            continue
        if not isinstance(data, dict):
            continue
        domain = data.get("domain") if isinstance(data.get("domain"), str) else ""
        result.append({"provider": provider, "domain": domain, "data": data, "updated": updated})
    return result


def _refresh_domain(store, engine, domain, provider):
    now = int(time.time())
    with store.db() as c:
        tables(c)
        c.execute("BEGIN IMMEDIATE")
        c.execute("INSERT OR IGNORE INTO research_snapshots VALUES(?, 'null', 0, 0)", (provider,))
        if not c.execute(
            "UPDATE research_snapshots SET attempted=? WHERE provider=? AND attempted<=?",
            (now, provider, now - REFRESH_INTERVAL),
        ).rowcount:
            return False
    try:
        env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "LC_ALL", "SSL_CERT_FILE", "SSL_CERT_DIR")}
        with tempfile.TemporaryFile() as raw:
            subprocess.run(
                [sys.executable, str(Path(engine).resolve()), "--discover", domain, "--discover-shallow", "--emit=json"],
                env=env,
                stdout=raw,
                timeout=240,
                check=True,
            )
            raw.seek(0)
            body = raw.read(1048577)
        if len(body) > 1048576:
            raise ValueError("oversized snapshot")
        data = json.loads(body)
        if (
            not isinstance(data, dict)
            or data.get("kind") != "discovery"
            or data.get("schema_version") != "1.1"
            or data.get("outcome") not in ("ok", "nothing-solid")
            or not isinstance(data.get("results"), list)
        ):
            raise ValueError("invalid snapshot")
        data.setdefault("domain", domain)
        with store.db() as c:
            c.execute(
                "UPDATE research_snapshots SET body=?, updated=? WHERE provider=? AND (updated=0 OR ?)",
                (json.dumps(data, ensure_ascii=False), now, provider, int(bool(data["results"]))),
            )
        return True
    except (OSError, ValueError, subprocess.SubprocessError):
        LOG.exception("Public research refresh failed for domain=%s", domain)
        return False


def refresh(store):
    engine = os.getenv("MAY_LAST30DAYS_ENGINE", "").strip()
    if not engine:
        return
    for idx, domain in enumerate(configured_domains()):
        _refresh_domain(store, engine, domain, _provider_key(domain, idx))


def _tokenize(text):
    """Bilingual tokenizer supporting English words and Chinese bigrams/unigrams."""
    if not isinstance(text, str):
        return []
    tokens = []
    for chunk in TOKEN_RE.findall(text.lower()):
        if CJK_RUN.fullmatch(chunk):
            if len(chunk) == 1:
                tokens.append(chunk)
            else:
                tokens.extend(chunk[i : i + 2] for i in range(len(chunk) - 1))
                tokens.extend(ch for ch in chunk)
        elif chunk not in STOPWORDS:
            tokens.append(chunk)
    return tokens


def _score_item(query_lower, q_tokens, doc_freq, total_docs, item):
    title = (item.get("title") or "").lower()
    summary = (item.get("summary") or "").lower()
    domain = (item.get("domain") or "").lower()
    title_tf = Counter(_tokenize(title))
    summary_tf = Counter(_tokenize(summary))
    domain_tf = Counter(_tokenize(domain))
    # Give Chinese bigrams slightly higher weight than single fallback chars.
    score = 0.0
    if query_lower:
        if query_lower in title:
            score += 8.0
        elif query_lower in summary:
            score += 3.0
        if domain and query_lower in domain:
            score += 2.0
    for term in q_tokens:
        is_cjk_char = len(term) == 1 and bool(CJK_RUN.fullmatch(term))
        weight = 0.45 if is_cjk_char else 1.0
        tf = 2.5 * title_tf.get(term, 0) + summary_tf.get(term, 0) + 1.2 * domain_tf.get(term, 0)
        if tf <= 0:
            continue
        df = doc_freq.get(term, 0)
        idf = math.log(1.0 + (total_docs - df + 0.5) / (df + 0.5))
        score += weight * idf * (tf * 2.2) / (tf + 1.2)
    return round(score, 4)


def lookup(store, query):
    from . import mio, mio_public

    board = mio_public.last30days_board(store)
    items = (board or {}).get("items", [])
    query_str = str(query or "").strip()
    query_lower = query_str.lower()
    q_tokens = list(dict.fromkeys(_tokenize(query_str)))
    if not items or not query_lower:
        return {
            "status": (board or {}).get("status", "unavailable"),
            "updated": (board or {}).get("updated", 0),
            "domains": (board or {}).get("domains", []),
            "items": [],
            "说明": "共享公共研究快照，非实时联网检索",
        }
    doc_freq = Counter()
    for x in items:
        seen = set(_tokenize(x.get("title", "") + " " + x.get("summary", "") + " " + x.get("domain", "")))
        for term in seen:
            doc_freq[term] += 1
    total_docs = len(items)
    scored = []
    for x in items:
        s = _score_item(query_lower, q_tokens, doc_freq, total_docs, x)
        if s > 0:
            scored.append((s, x))
    scored.sort(key=lambda pair: (-pair[0], pair[1].get("rank", 999)))
    matched = [
        {**x, "key": mio.item_key(x), "score": s}
        for s, x in scored[:15]
    ]
    return {
        "status": (board or {}).get("status", "unavailable"),
        "updated": (board or {}).get("updated", 0),
        "domains": (board or {}).get("domains", []),
        "items": matched,
        "说明": "共享公共研究快照（多主题合并、双语相关性排序），非实时联网检索",
    }

