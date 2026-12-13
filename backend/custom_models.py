"""Per-account models with encrypted keys; only operator-approved endpoints."""
import os, json, secrets
from urllib.parse import urlsplit
from cryptography.fernet import Fernet, InvalidToken

def settings():
    raw=json.loads(os.getenv("MAY_CUSTOM_ENDPOINTS","[]"))
    if not isinstance(raw,list):raise ValueError("MAY_CUSTOM_ENDPOINTS must be a list")
    result=[]
    for url in raw:
        p=urlsplit(url)
        if p.scheme!="https" or not p.hostname or p.username or p.password or p.fragment or p.query:
            raise ValueError("Custom endpoint must be an approved HTTPS URL")
        if url not in result:result.append(url)
    key=os.getenv("MAY_MODEL_SECRET","")
    return result,Fernet(key.encode()) if key else None

def list_models(store,uid,endpoints):
    with store.db() as c:
        rows=c.execute("SELECT id,name,endpoint,model,vision FROM custom_models WHERE uid=? ORDER BY name",(uid,)).fetchall()
    return [{"id":r[0],"name":r[1],"endpoint":r[2],"model":r[3],"vision":bool(r[4]),"available":r[2] in endpoints,"custom":True} for r in rows]

def save_model(store,uid,p,endpoints,cipher):
    if not cipher or not endpoints:raise ValueError("服务器未开放自定义模型")
    name,endpoint,model,key=(p.get(k) for k in ("name","endpoint","model","key"))
    if not isinstance(name,str) or not name.strip() or len(name)>80:raise ValueError("请输入模型名称")
    if not isinstance(endpoint,str) or endpoint not in endpoints:raise ValueError("API 地址未获批准")
    if not isinstance(model,str) or not model.strip() or len(model)>180 or any(ord(x)<32 for x in model):raise ValueError("请输入有效模型 ID")
    if not isinstance(key,str) or len(key)>4096 or any(ord(x)<33 or ord(x)>126 for x in key):raise ValueError("无效 API Key")
    vision=int(p.get("vision") is True)
    mid=p.get("id")
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        if mid:
            if not isinstance(mid,str):raise ValueError("无效模型 ID")
            row=c.execute("SELECT endpoint,secret FROM custom_models WHERE uid=? AND id=?",(uid,mid)).fetchone()
            if not row:raise ValueError("模型不存在")
            if not key and row[0]!=endpoint:raise ValueError("更换地址必须重新输入密钥")
            secret=cipher.encrypt(key.encode()) if key else row[1]
            c.execute("UPDATE custom_models SET name=?,endpoint=?,model=?,secret=?,vision=? WHERE uid=? AND id=?",(name.strip(),endpoint,model.strip(),secret,vision,uid,mid))
        else:
            if not key:raise ValueError("请输入 API Key")
            count=c.execute("SELECT count(*) FROM custom_models WHERE uid=?",(uid,)).fetchone()[0]
            if count>=20:raise ValueError("最多添加 20 个模型")
            mid="custom:"+secrets.token_hex(12)
            c.execute("INSERT INTO custom_models VALUES(?,?,?,?,?,?,?)",(uid,mid,name.strip(),endpoint,model.strip(),cipher.encrypt(key.encode()),vision))
    return mid

def delete_model(store,uid,mid):
    if not isinstance(mid,str):raise ValueError("无效模型 ID")
    with store.db() as c:
        if c.execute("DELETE FROM custom_models WHERE uid=? AND id=?",(uid,mid)).rowcount!=1:raise ValueError("模型不存在")

def resolve(store,uid,mid,endpoints,cipher):
    if not cipher:return None
    with store.db() as c:
        row=c.execute("SELECT name,endpoint,model,secret,vision FROM custom_models WHERE uid=? AND id=?",(uid,mid)).fetchone()
    if not row or row[1] not in endpoints:return None
    try:key=cipher.decrypt(row[3]).decode()
    except (InvalidToken,UnicodeError):raise ValueError("密钥无法解密，请重新配置") from None
    return {"name":row[0],"url":row[1],"model":row[2],"key":key,"vision":bool(row[4])}
