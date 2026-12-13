"""Bounded, account-scoped image storage. No remote URL fetching."""
import base64, binascii, hashlib, io, re
from PIL import Image, UnidentifiedImageError

MAX_BYTES=2*1024*1024
MAX_TOTAL=50*1024*1024
Image.MAX_IMAGE_PIXELS=12000000

def save(store,uid,value):
    if not isinstance(value,str) or len(value)>MAX_BYTES*4//3+8:raise ValueError("图片过大")
    try:
        data=base64.b64decode(value,validate=True)
        if len(data)>MAX_BYTES:raise ValueError("图片过大")
        with Image.open(io.BytesIO(data)) as im:
            if im.format not in ("JPEG","PNG","WEBP") or im.width*im.height>12000000:raise ValueError("不支持的图片")
            im.load()
            im.thumbnail((1600,1600))
            out=io.BytesIO()
            im.convert("RGB").save(out,format="JPEG",quality=86)
            data=out.getvalue()
    except (binascii.Error,UnidentifiedImageError,OSError,Image.DecompressionBombError):raise ValueError("无法读取图片") from None
    if len(data)>MAX_BYTES:raise ValueError("处理后图片过大")
    mid=hashlib.sha256(data).hexdigest()
    with store.db() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("SELECT 1 FROM images WHERE uid=? AND id=?",(uid,mid)).fetchone():return mid
        size=c.execute("SELECT coalesce(sum(length(body)),0) FROM images WHERE uid=?",(uid,)).fetchone()[0]
        if size+len(data)>MAX_TOTAL:raise ValueError("图片存储已达 50 MB 上限")
        c.execute("INSERT INTO images VALUES(?,?,?,?)",(uid,mid,"image/jpeg",data))
    return mid

def get(store,uid,mid):
    if not isinstance(mid,str) or not re.fullmatch(r"[a-f0-9]{64}",mid):return None
    with store.db() as c:return c.execute("SELECT mime,body FROM images WHERE uid=? AND id=?",(uid,mid)).fetchone()

def materialize(store,uid,messages,vision):
    count=0;total=0;result=[]
    for m in messages:
        ids=m.get("images",[])
        if not ids:
            result.append({"role":m["role"],"content":m["content"]})
            continue
        if not vision:raise ValueError("此模型不支持图片，请切换视觉模型")
        count+=len(ids)
        if count>12:raise ValueError("当前上下文图片过多，请开启新对话")
        content=[{"type":"text","text":m["content"] or "请分析图片"}]
        for mid in ids:
            row=get(store,uid,mid)
            if not row:raise ValueError("图片不存在或无权访问")
            total+=len(row[1])
            if total>12*1024*1024:raise ValueError("图片上下文过大")
            content.append({"type":"image_url","image_url":{"url":"data:"+row[0]+";base64,"+base64.b64encode(row[1]).decode()}})
        result.append({"role":m["role"],"content":content})
    return result
