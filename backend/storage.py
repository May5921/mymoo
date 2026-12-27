"""SQLite persistence. Account-scoped state and optimistic revisions."""
import hashlib, hmac, json, re, secrets, sqlite3, time
from pathlib import Path
from contextlib import contextmanager
from .ui import validate_many

class Conflict(Exception): pass

def hash_password(password,salt):
    return hashlib.pbkdf2_hmac("sha256",password.encode(),salt,600000)

def credentials(username,password):
    if not isinstance(username,str) or not re.fullmatch(r"[a-zA-Z0-9_.-]{3,32}",username):
        raise ValueError("用户名须为 3–32 位字母、数字或 ._-")
    if not isinstance(password,str) or not 8<=len(password)<=128:
        raise ValueError("密码须为 8–128 位")
    return username.lower(),password

def validate_thread(t):
    if not isinstance(t, dict) or not isinstance(t.get("id"), str) or not 1 <= len(t["id"]) <= 100:
        raise ValueError("无效的对话 ID")
    if not isinstance(t.get("title"), str) or len(t["title"]) > 300 or not isinstance(t.get("updated"), (int, float)):
        raise ValueError("无效的对话信息")
    if not isinstance(t.get("messages"), list) or len(t["messages"]) > 300:
        raise ValueError("无效的消息列表")
    mids = set()
    for m in t["messages"]:
        if not isinstance(m, dict) or m.get("role") not in ("user", "assistant") or not isinstance(m.get("content"), str) or len(m["content"]) > 200000:
            raise ValueError("无效的消息")
        if not isinstance(m.get("id"), str) or not 1 <= len(m["id"]) <= 100 or m["id"] in mids:
            raise ValueError("无效的消息 ID")
        mids.add(m["id"])
        if "sentAt" in m and (type(m["sentAt"]) not in (int, float) or not 0 < m["sentAt"] <= 8640000000000000):
            raise ValueError("无效消息时间")
        for k in ("model", "error"):
            if k in m and (not isinstance(m[k], str) or len(m[k]) > 300):
                raise ValueError("无效的消息属性")
        if "steps" in m and (not isinstance(m["steps"], list) or len(m["steps"]) > 16 or any(not isinstance(x, str) or len(x) > 150 for x in m["steps"])):
            raise ValueError("无效处理过程")
        if "versions" in m:
            versions = m["versions"]
            if m["role"] != "assistant" or not isinstance(versions, list) or len(versions) > 4 or type(m.get("version")) is not int or not 0 <= m["version"] <= len(versions):
                raise ValueError("无效回复版本")
            for v in versions:
                if not isinstance(v, dict) or not isinstance(v.get("content"), str) or len(v["content"]) > 200000:
                    raise ValueError("无效回复版本内容")
                if "components" in v:
                    v["components"] = validate_many(v["components"])
        if "components" in m:
            if m["role"] != "assistant":
                raise ValueError("无效交互组件")
            m["components"] = validate_many(m["components"])
        if "systemActions" in m:
            xs = m["systemActions"]
            if m["role"] != "assistant" or not isinstance(xs, list) or len(xs) > 6:
                raise ValueError("无效操作回执")
            for x in xs:
                if not isinstance(x, dict) or x.get("target") not in ("mio", "record", "watch", "work", "memory", "task") or not isinstance(x.get("label"), str) or not 1 <= len(x["label"]) <= 200 or (x["target"] in ("record", "work") and x.get("id") is not None and (not isinstance(x.get("id"), str) or not re.fullmatch(r"[a-f0-9]{32}", x["id"]))):
                    raise ValueError("无效操作回执")
        if "memoSaved" in m:
            x = m["memoSaved"]
            if m["role"] != "assistant" or not isinstance(x, dict) or not isinstance(x.get("id"), str) or not re.fullmatch(r"[a-f0-9]{32}", x["id"]) or not isinstance(x.get("title"), str) or len(x["title"]) > 160 or type(x.get("revision")) is not int or x["revision"] < 0:
                raise ValueError("无效笔记引用")
        if "refs" in m:
            from .tools import validate_refs
            if m["role"] != "user":
                raise ValueError("无效引用角色")
            m["refs"] = validate_refs(m["refs"])
        if "files" in m:
            fs = m["files"]
            if m["role"] != "user" or not isinstance(fs, list) or len(fs) > 4:
                raise ValueError("无效文件")
            for f in fs:
                if not isinstance(f, dict) or not isinstance(f.get("id"), str) or not re.fullmatch(r"[a-f0-9]{64}", f["id"]) or not isinstance(f.get("name"), str) or len(f["name"]) > 150:
                    raise ValueError("无效文件")
        if "generatedImages" in m:
            g = m["generatedImages"]
            if m["role"] != "assistant" or not isinstance(g, list) or len(g) > 4 or any(not isinstance(x, str) or not re.fullmatch(r"[a-f0-9]{64}", x) for x in g):
                raise ValueError("无效生成图片")
        if "images" in m:
            if not isinstance(m["images"], list) or len(m["images"]) > 4 or any(not isinstance(x, str) or not re.fullmatch(r"[a-f0-9]{64}", x) for x in m["images"]):
                raise ValueError("无效图片")
        if "sources" in m:
            if not isinstance(m["sources"], list) or len(m["sources"]) > 10:
                raise ValueError("无效的来源")
            for s in m["sources"]:
                if not isinstance(s, dict) or any(not isinstance(s.get(k), str) for k in ("id", "title", "url", "snippet")):
                    raise ValueError("无效的来源")
    return json.dumps(t, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def validate_threads(threads):
    if not isinstance(threads, list) or len(threads) > 200:
        raise ValueError("对话数量超过限制")
    ids = set()
    blobs = []
    for t in threads:
        blob = validate_thread(t)
        if t["id"] in ids:
            raise ValueError("无效的对话 ID")
        ids.add(t["id"])
        blobs.append(blob)
    total = "[" + ",".join(blobs) + "]"
    if len(total.encode()) > 4 * 1024 * 1024:
        raise ValueError("历史记录超过 4 MB，请导出并清理")
    return total

class Store:
    def __init__(self,path):
        self.path=str(path)
        Path(path).parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        with self.db() as c:
            c.execute("PRAGMA journal_mode=WAL")
            c.executescript("""
            CREATE TABLE IF NOT EXISTS accounts(id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, salt BLOB NOT NULL, digest BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS avatars(uid TEXT PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE, body TEXT NOT NULL, updated INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS sessions(digest TEXT PRIMARY KEY, uid TEXT NOT NULL REFERENCES accounts(id), expires INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS review_summaries(uid TEXT NOT NULL REFERENCES accounts(id), thread_id TEXT NOT NULL, fingerprint TEXT NOT NULL, summary TEXT NOT NULL, PRIMARY KEY(uid,thread_id));
            CREATE TABLE IF NOT EXISTS chat_checkpoints(uid TEXT NOT NULL REFERENCES accounts(id), tid TEXT NOT NULL, mid TEXT NOT NULL, text TEXT NOT NULL, status TEXT NOT NULL, updated INTEGER NOT NULL, expires INTEGER NOT NULL, PRIMARY KEY(uid,tid,mid));
            CREATE TABLE IF NOT EXISTS history(uid TEXT PRIMARY KEY REFERENCES accounts(id), rev INTEGER NOT NULL, body TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS thread_meta(uid TEXT PRIMARY KEY REFERENCES accounts(id), rev INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS threads(uid TEXT NOT NULL REFERENCES accounts(id), id TEXT NOT NULL, title TEXT NOT NULL, updated REAL NOT NULL, pinned INTEGER NOT NULL DEFAULT 0, archived INTEGER NOT NULL DEFAULT 0, rev INTEGER NOT NULL DEFAULT 0, position INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL, PRIMARY KEY(uid,id));
            CREATE INDEX IF NOT EXISTS threads_recent ON threads(uid,pinned DESC,updated DESC,position ASC);
            CREATE TABLE IF NOT EXISTS custom_models(uid TEXT NOT NULL REFERENCES accounts(id), id TEXT NOT NULL, name TEXT NOT NULL, endpoint TEXT NOT NULL, model TEXT NOT NULL, secret BLOB NOT NULL, vision INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(uid,id));
            CREATE TABLE IF NOT EXISTS images(uid TEXT NOT NULL REFERENCES accounts(id), id TEXT NOT NULL, mime TEXT NOT NULL, body BLOB NOT NULL, PRIMARY KEY(uid,id));
            CREATE TABLE IF NOT EXISTS exported_files(uid TEXT NOT NULL REFERENCES accounts(id), id TEXT NOT NULL, name TEXT NOT NULL, mime TEXT NOT NULL, body BLOB NOT NULL, updated INTEGER NOT NULL, PRIMARY KEY(uid,id));
            CREATE TABLE IF NOT EXISTS documents(uid TEXT NOT NULL REFERENCES accounts(id), id TEXT NOT NULL, name TEXT NOT NULL, size INTEGER NOT NULL, body TEXT NOT NULL, truncated INTEGER NOT NULL, PRIMARY KEY(uid,id));
            CREATE TABLE IF NOT EXISTS artifacts(uid TEXT NOT NULL REFERENCES accounts(id), id TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL, language TEXT NOT NULL, rev INTEGER NOT NULL, updated INTEGER NOT NULL, PRIMARY KEY(uid,id));
            CREATE TABLE IF NOT EXISTS personal_records(uid TEXT NOT NULL REFERENCES accounts(id), id TEXT NOT NULL, kind TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL, day TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL, done INTEGER NOT NULL, origin TEXT NOT NULL, rev INTEGER NOT NULL, updated INTEGER NOT NULL, PRIMARY KEY(uid,id));
            CREATE INDEX IF NOT EXISTS records_recent ON personal_records(uid,updated DESC);
            CREATE TABLE IF NOT EXISTS record_receipts(uid TEXT NOT NULL REFERENCES accounts(id), token TEXT NOT NULL, record_id TEXT NOT NULL, PRIMARY KEY(uid,token));
            CREATE TABLE IF NOT EXISTS agent_approvals(uid TEXT NOT NULL REFERENCES accounts(id), token TEXT NOT NULL, state TEXT NOT NULL, expires INTEGER NOT NULL, body TEXT NOT NULL, PRIMARY KEY(uid,token));
            CREATE INDEX IF NOT EXISTS agent_approvals_expiry ON agent_approvals(expires);
            CREATE TABLE IF NOT EXISTS memory(uid TEXT NOT NULL REFERENCES accounts(id), id TEXT NOT NULL, body TEXT NOT NULL, created INTEGER NOT NULL, PRIMARY KEY(uid,id));
            CREATE TABLE IF NOT EXISTS mio_articles(uid TEXT NOT NULL REFERENCES accounts(id), id TEXT NOT NULL, body TEXT NOT NULL, updated INTEGER NOT NULL, PRIMARY KEY(uid,id));
            CREATE INDEX IF NOT EXISTS mio_articles_recent ON mio_articles(uid,updated DESC);
            CREATE TABLE IF NOT EXISTS mio_preferences(uid TEXT PRIMARY KEY REFERENCES accounts(id), brief TEXT NOT NULL, rev INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS mio_focus(uid TEXT NOT NULL REFERENCES accounts(id), topic TEXT NOT NULL, updated INTEGER NOT NULL, PRIMARY KEY(uid,topic));
            CREATE TABLE IF NOT EXISTS mio_feedback(uid TEXT NOT NULL REFERENCES accounts(id), item_id TEXT NOT NULL, title TEXT NOT NULL, category TEXT NOT NULL, vote TEXT NOT NULL, updated INTEGER NOT NULL, PRIMARY KEY(uid,item_id));
            CREATE INDEX IF NOT EXISTS mio_feedback_recent ON mio_feedback(uid,updated DESC);
            CREATE TABLE IF NOT EXISTS mio_digest(uid TEXT NOT NULL REFERENCES accounts(id), stream TEXT NOT NULL, day TEXT NOT NULL, rev INTEGER NOT NULL, body TEXT NOT NULL, PRIMARY KEY(uid,stream));
            CREATE TABLE IF NOT EXISTS preferences(uid TEXT PRIMARY KEY REFERENCES accounts(id), memory_enabled INTEGER NOT NULL DEFAULT 0);
            CREATE TABLE IF NOT EXISTS quota(uid TEXT NOT NULL REFERENCES accounts(id), day INTEGER NOT NULL, count INTEGER NOT NULL, PRIMARY KEY(uid,day));
            CREATE TABLE IF NOT EXISTS watch_tasks(uid TEXT NOT NULL REFERENCES accounts(id),id TEXT NOT NULL,title TEXT NOT NULL,query TEXT NOT NULL,interval TEXT NOT NULL,active INTEGER NOT NULL,next_due INTEGER NOT NULL,last_checked INTEGER NOT NULL DEFAULT 0,status TEXT NOT NULL DEFAULT 'waiting',rev INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(uid,id));
            CREATE INDEX IF NOT EXISTS watch_due ON watch_tasks(active,next_due);
            CREATE TABLE IF NOT EXISTS watch_rules(uid TEXT NOT NULL,task_id TEXT NOT NULL,criterion TEXT NOT NULL,PRIMARY KEY(uid,task_id));
            CREATE TABLE IF NOT EXISTS watch_seen(uid TEXT NOT NULL,task_id TEXT NOT NULL,key TEXT NOT NULL,PRIMARY KEY(uid,task_id,key));
            CREATE TABLE IF NOT EXISTS watch_events(uid TEXT NOT NULL,id TEXT NOT NULL,task_id TEXT NOT NULL,created INTEGER NOT NULL,kind TEXT NOT NULL,body TEXT NOT NULL,read INTEGER NOT NULL,PRIMARY KEY(uid,id));
            """)
            from .asset_search import initialize
            initialize(c)
            from .mcp import tables as initialize_mcp
            initialize_mcp(c)
            from .taskflows import initialize as initialize_tasks
            initialize_tasks(c)
            from .memory import initialize as initialize_memory
            initialize_memory(c)
    @contextmanager
    def db(self):
        c=sqlite3.connect(self.path,timeout=15)
        try:
            c.execute("PRAGMA foreign_keys=ON")
            with c: yield c
        finally: c.close()
    def create(self,username,password):
        username,password=credentials(username,password)
        uid=secrets.token_hex(16);salt=secrets.token_bytes(16);digest=hash_password(password,salt)
        try:
            with self.db() as c:
                c.execute("INSERT INTO accounts VALUES(?,?,?,?)",(uid,username,salt,digest))
                c.execute("INSERT INTO history VALUES(?,0,'[]')",(uid,))
                c.execute("INSERT INTO thread_meta VALUES(?,0)",(uid,))
        except sqlite3.IntegrityError: raise ValueError("用户名已存在") from None
        return {"id":uid,"username":username}
    def bootstrap(self,password):
        with self.db() as c:
            exists=c.execute("SELECT 1 FROM accounts WHERE username='may'").fetchone()
        if not exists:
            if not password: raise RuntimeError("首次启动必须配置 MAY_PASSWORD")
            self.create("may",password)
    def owner(self):
        with self.db() as c:
            row=c.execute("SELECT id,username FROM accounts WHERE username='may'").fetchone()
        return {"id":row[0],"username":row[1]} if row else None
    def bootstrap_personal(self,password=""):
        self.bootstrap(password or secrets.token_urlsafe(32))
        return self.owner()
    def reset_password(self,uid,password,current=None):
        # Operator reset uses current=None; HTTP callers must supply the current password.
        if not isinstance(password,str) or not 8<=len(password)<=128:raise ValueError("新密码须为 8–128 位")
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT salt,digest FROM accounts WHERE id=?",(uid,)).fetchone()
            if not row:raise ValueError("账号不存在")
            if current is not None:
                if not isinstance(current,str) or not 8<=len(current)<=128 or not hmac.compare_digest(hash_password(current,row[0]),row[1]):raise ValueError("当前密码错误")
            salt=secrets.token_bytes(16)
            c.execute("UPDATE accounts SET salt=?,digest=? WHERE id=?",(salt,hash_password(password,salt),uid))
            c.execute("DELETE FROM sessions WHERE uid=?",(uid,))
    def login(self,username,password):
        try: username,password=credentials(username,password)
        except ValueError: return None
        with self.db() as c:
            row=c.execute("SELECT id,salt,digest FROM accounts WHERE username=?",(username,)).fetchone()
        salt=row[1] if row else b"\0"*16
        digest=hash_password(password,salt)
        if not row or not hmac.compare_digest(digest,row[2]): return None
        return {"id":row[0],"username":username}
    def issue(self,user):
        token=secrets.token_urlsafe(32); digest=self.token_hash(token)
        with self.db() as c:
            c.execute("DELETE FROM sessions WHERE expires<=?",(int(time.time()),))
            c.execute("INSERT INTO sessions VALUES(?,?,?)",(digest,user["id"],int(time.time())+30*86400))
        return token
    @staticmethod
    def token_hash(token):
        return hashlib.sha256(token.encode()).hexdigest()
    def session(self,token):
        if not token or len(token)>100:return None
        with self.db() as c:
            row=c.execute("SELECT a.id,a.username FROM sessions s JOIN accounts a ON a.id=s.uid WHERE s.digest=? AND s.expires>?",(self.token_hash(token),int(time.time()))).fetchone()
        return {"id":row[0],"username":row[1]} if row else None
    def revoke(self,token):
        with self.db() as c:c.execute("DELETE FROM sessions WHERE digest=?",(self.token_hash(token),))
    def get_avatar(self,uid):
        with self.db() as c:
            row=c.execute("SELECT body FROM avatars WHERE uid=?",(uid,)).fetchone()
        return row[0] if row else ""
    def set_avatar(self,uid,avatar):
        if avatar is None or avatar=="":
            with self.db() as c:c.execute("DELETE FROM avatars WHERE uid=?",(uid,))
            return ""
        if not isinstance(avatar,str) or len(avatar)>120000 or not re.fullmatch(r"data:image/(?:jpeg|png|webp);base64,[A-Za-z0-9+/=]+",avatar):
            raise ValueError("头像格式无效或超过大小限制（仅支持 JPG/PNG/WebP）")
        with self.db() as c:
            c.execute("INSERT INTO avatars(uid,body,updated) VALUES(?,?,?) ON CONFLICT(uid) DO UPDATE SET body=excluded.body,updated=excluded.updated",(uid,avatar,int(time.time())))
        return avatar
    def _ensure_migrated(self, c, uid):
        """Idempotently migrate legacy JSON-blob history rows into per-thread rows."""
        meta = c.execute("SELECT rev FROM thread_meta WHERE uid=?", (uid,)).fetchone()
        if meta is not None:
            return meta[0]
        legacy = c.execute("SELECT rev,body FROM history WHERE uid=?", (uid,)).fetchone()
        if legacy is None:
            raise ValueError("无效账号")
        rev, body = legacy
        rows = json.loads(body) if body else []
        for pos, t in enumerate(rows):
            if not isinstance(t, dict) or not isinstance(t.get("id"), str):
                continue
            blob = json.dumps(t, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            c.execute(
                "INSERT OR IGNORE INTO threads(uid,id,title,updated,pinned,archived,rev,position,body) VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    uid,
                    t["id"],
                    str(t.get("title", ""))[:300],
                    float(t.get("updated", 0)),
                    int(bool(t.get("pinned"))),
                    int(bool(t.get("archived"))),
                    rev,
                    pos,
                    blob,
                ),
            )
        c.execute("INSERT OR IGNORE INTO thread_meta(uid,rev) VALUES(?,?)", (uid, rev))
        return rev
    def get(self, uid):
        with self.db() as c:
            rev = self._ensure_migrated(c, uid)
            rows = c.execute("SELECT body FROM threads WHERE uid=? ORDER BY position ASC, updated DESC", (uid,)).fetchall()
        return {"revision": rev, "threads": [json.loads(r[0]) for r in rows]}
    def get_with_thread_revs(self, uid):
        with self.db() as c:
            rev = self._ensure_migrated(c, uid)
            rows = c.execute("SELECT id,rev,body FROM threads WHERE uid=? ORDER BY position ASC, updated DESC", (uid,)).fetchall()
        return {
            "revision": rev,
            "threads": [json.loads(r[2]) for r in rows],
            "threadRevs": {r[0]: r[1] for r in rows},
        }
    def get_thread(self, uid, tid):
        if not isinstance(tid, str) or not 1 <= len(tid) <= 100:
            return None
        with self.db() as c:
            self._ensure_migrated(c, uid)
            row = c.execute("SELECT body FROM threads WHERE uid=? AND id=?", (uid, tid)).fetchone()
        return json.loads(row[0]) if row else None
    def save(self, uid, revision, threads):
        if type(revision) is not int or revision < 0:
            raise ValueError("无效版本")
        validate_threads(threads)
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            current = self._ensure_migrated(c, uid)
            if current != revision:
                raise Conflict("历史已被其他设备更新，请先导出本机记录再重新加载")
            existing = {
                row[0]: (row[1], row[2])
                for row in c.execute("SELECT id,rev,body FROM threads WHERE uid=?", (uid,)).fetchall()
            }
            keep = set()
            for pos, t in enumerate(threads):
                tid = t["id"]
                keep.add(tid)
                blob = json.dumps(t, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
                old = existing.get(tid)
                if old is not None and old[1] == blob:
                    c.execute("UPDATE threads SET position=? WHERE uid=? AND id=?", (pos, uid, tid))
                else:
                    next_rev = (old[0] + 1) if old is not None else 1
                    c.execute(
                        "INSERT INTO threads(uid,id,title,updated,pinned,archived,rev,position,body) VALUES(?,?,?,?,?,?,?,?,?) "
                        "ON CONFLICT(uid,id) DO UPDATE SET title=excluded.title,updated=excluded.updated,pinned=excluded.pinned,"
                        "archived=excluded.archived,rev=excluded.rev,position=excluded.position,body=excluded.body",
                        (
                            uid,
                            tid,
                            t["title"],
                            float(t["updated"]),
                            int(bool(t.get("pinned"))),
                            int(bool(t.get("archived"))),
                            next_rev,
                            pos,
                            blob,
                        ),
                    )
            from .taskflows import discard_thread
            for old_id in set(existing) - keep:
                discard_thread(c,uid,old_id)
                c.execute("DELETE FROM threads WHERE uid=? AND id=?", (uid, old_id))
                c.execute("DELETE FROM review_summaries WHERE uid=? AND thread_id=?", (uid, old_id))
            c.execute("UPDATE thread_meta SET rev=rev+1 WHERE uid=?", (uid,))
            from .checkpoints import discard_saved
            discard_saved(c, uid, threads)
        return revision + 1
    def sync_threads(self, uid, upserts=(), deletes=(), thread_revs=None):
        """Atomic per-thread incremental sync with optimistic per-thread conflict checks."""
        if not isinstance(upserts, list) or not isinstance(deletes, list):
            raise ValueError("无效同步参数")
        if len(upserts) > 200 or len(deletes) > 200:
            raise ValueError("单次同步数量超过限制")
        revs_in = thread_revs if isinstance(thread_revs, dict) else {}
        validated = []
        seen_upserts = set()
        for t in upserts:
            blob = validate_thread(t)
            tid = t["id"]
            if tid in seen_upserts:
                raise ValueError("重复的对话 ID")
            seen_upserts.add(tid)
            validated.append((t, blob))
        delete_ids = []
        for tid in deletes:
            if not isinstance(tid, str) or not 1 <= len(tid) <= 100:
                raise ValueError("无效的对话 ID")
            if tid not in seen_upserts and tid not in delete_ids:
                delete_ids.append(tid)
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            current_meta = self._ensure_migrated(c, uid)
            existing = {
                row[0]: (row[1], len(row[2].encode()), row[3])
                for row in c.execute("SELECT id,rev,body,position FROM threads WHERE uid=?", (uid,)).fetchall()
            }
            conflicts = []
            for t, _ in validated:
                tid = t["id"]
                expected = revs_in.get(tid)
                old = existing.get(tid)
                if expected is not None:
                    if type(expected) is not int or expected < 0:
                        raise ValueError("无效对话版本")
                    if old is not None and old[0] != expected:
                        conflicts.append(tid)
                    elif old is None and expected > 0:
                        conflicts.append(tid)
            for tid in delete_ids:
                expected = revs_in.get(tid)
                old = existing.get(tid)
                if old is not None and expected is not None:
                    if type(expected) is not int or expected < 0:
                        raise ValueError("无效对话版本")
                    if old[0] != expected:
                        conflicts.append(tid)
            if conflicts:
                raise Conflict("部分对话已在其他设备更新，请刷新后重试")
            # Enforce account-level bounds (200 threads, 4 MB total).
            projected_sizes = {tid: meta[1] for tid, meta in existing.items()}
            for tid in delete_ids:
                projected_sizes.pop(tid, None)
            for t, blob in validated:
                projected_sizes[t["id"]] = len(blob.encode())
            if len(projected_sizes) > 200:
                raise ValueError("对话数量超过限制")
            if sum(projected_sizes.values()) + len(projected_sizes) > 4 * 1024 * 1024:
                raise ValueError("历史记录超过 4 MB，请导出并清理")
            if not validated and not delete_ids:
                return {"revision": current_meta, "threadRevs": {}}
            updated_revs = {}
            min_pos = min((m[2] for m in existing.values()), default=0)
            from .taskflows import discard_thread
            for tid in delete_ids:
                discard_thread(c,uid,tid)
                c.execute("DELETE FROM threads WHERE uid=? AND id=?", (uid, tid))
                c.execute("DELETE FROM review_summaries WHERE uid=? AND thread_id=?", (uid, tid))
            for t, blob in validated:
                tid = t["id"]
                old = existing.get(tid)
                next_rev = (old[0] + 1) if old is not None else 1
                pos = old[2] if old is not None else (min_pos - 1)
                if old is None:
                    min_pos = pos
                c.execute(
                    "INSERT INTO threads(uid,id,title,updated,pinned,archived,rev,position,body) VALUES(?,?,?,?,?,?,?,?,?) "
                    "ON CONFLICT(uid,id) DO UPDATE SET title=excluded.title,updated=excluded.updated,pinned=excluded.pinned,"
                    "archived=excluded.archived,rev=excluded.rev,body=excluded.body",
                    (
                        uid,
                        tid,
                        t["title"],
                        float(t["updated"]),
                        int(bool(t.get("pinned"))),
                        int(bool(t.get("archived"))),
                        next_rev,
                        pos,
                        blob,
                    ),
                )
                updated_revs[tid] = next_rev
            c.execute("UPDATE thread_meta SET rev=rev+1 WHERE uid=?", (uid,))
            from .checkpoints import discard_saved
            affected = [t["id"] for t, _ in validated] + delete_ids
            discard_saved(c, uid, [t for t, _ in validated], thread_ids=affected)
            new_rev = current_meta + 1
        return {"revision": new_rev, "threadRevs": updated_revs}
    def prune_unreferenced_assets(self, uid, keep_images=(), keep_files=()):
        """Remove uploaded images/documents not referenced by any saved thread or active draft."""
        hex64 = re.compile(r"^[a-f0-9]{64}$")
        ref_images = {x for x in keep_images if isinstance(x, str) and hex64.match(x)}
        ref_files = {x for x in keep_files if isinstance(x, str) and hex64.match(x)}
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            self._ensure_migrated(c, uid)
            for (body,) in c.execute("SELECT body FROM threads WHERE uid=?", (uid,)).fetchall():
                t = json.loads(body)
                for m in t.get("messages", []):
                    for x in m.get("images") or ():
                        if isinstance(x, str):
                            ref_images.add(x)
                    for x in m.get("generatedImages") or ():
                        if isinstance(x, str):
                            ref_images.add(x)
                    for f in m.get("files") or ():
                        if isinstance(f, dict) and isinstance(f.get("id"), str):
                            ref_files.add(f["id"])
            del_img = 0
            for (mid,) in c.execute("SELECT id FROM images WHERE uid=?", (uid,)).fetchall():
                if mid not in ref_images:
                    c.execute("DELETE FROM images WHERE uid=? AND id=?", (uid, mid))
                    del_img += 1
            del_doc = 0
            for (mid,) in c.execute("SELECT id FROM documents WHERE uid=?", (uid,)).fetchall():
                if mid not in ref_files:
                    c.execute("DELETE FROM documents WHERE uid=? AND id=?", (uid, mid))
                    del_doc += 1
        return {"deletedImages": del_img, "deletedFiles": del_doc}
    def charge(self,uid,limit):
        day=int(time.time())//86400
        with self.db() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("DELETE FROM quota WHERE day<?",(day-2,))
            row=c.execute("SELECT count FROM quota WHERE uid=? AND day=?",(uid,day)).fetchone()
            if row and row[0]>=limit:return False
            c.execute("INSERT INTO quota VALUES(?,?,1) ON CONFLICT(uid,day) DO UPDATE SET count=count+1",(uid,day))
        return True
