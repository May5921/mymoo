"""Explicit opt-in OpenAI-compatible image adapter. No remote image URL fetches."""
import os,json,urllib.request,base64,io
from urllib.parse import urlsplit
from PIL import Image
from .core import NoRedirect,ModelError
from . import images

def config():
    url=os.getenv("MAY_IMAGE_URL","")
    model=os.getenv("MAY_IMAGE_MODEL","")
    key=os.getenv("MAY_IMAGE_KEY","")
    try:
        p=urlsplit(url)
        if p.scheme!="https" or not p.hostname or p.username or p.password or p.query or p.fragment:return None
    except ValueError:return None
    return {"url":url,"model":model,"key":key} if model and key else None

def generate(store,uid,prompt,row):
    if not isinstance(prompt,str) or not 1<=len(prompt.strip())<=2000:raise ValueError("图片描述须为 1–2000 字符")
    if not row:raise ValueError("未配置图片生成服务")
    payload={"model":row["model"],"prompt":prompt,"n":1,"size":"1024x1024"}
    # Some compatible endpoints require response_format; enable only by operator.
    if os.getenv("MAY_IMAGE_RESPONSE_FORMAT","")=="b64_json":payload["response_format"]="b64_json"
    request=urllib.request.Request(row["url"],data=json.dumps(payload).encode(),headers={"Authorization":"Bearer "+row["key"],"Content-Type":"application/json"},method="POST")
    try:
        with urllib.request.build_opener(NoRedirect()).open(request,timeout=110) as response:
            raw=response.read(16*1024*1024+1)
        if len(raw)>16*1024*1024:raise ValueError("图片响应过大")
        item=json.loads(raw)["data"][0]
        data=base64.b64decode(item["b64_json"],validate=True)
        if len(data)>10*1024*1024:raise ValueError("图片过大")
        with Image.open(io.BytesIO(data)) as image:
            if image.width*image.height>12000000:raise ValueError("图片尺寸过大")
            image.thumbnail((1600,1600))
            out=io.BytesIO();image.convert("RGB").save(out,format="JPEG",quality=90)
        return images.save(store,uid,base64.b64encode(out.getvalue()).decode())
    except (OSError,ValueError,KeyError,IndexError,TypeError,Image.DecompressionBombError):
        raise ModelError("图片生成失败；服务必须返回 b64_json 图片") from None
