"""Isolated, time/memory-limited PDF text extraction."""
import io,json,sys

def main():
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS,(384*1024*1024,384*1024*1024))
        resource.setrlimit(resource.RLIMIT_CPU,(12,15))
    except ImportError:pass
    from pypdf import PdfReader
    try:
        reader=PdfReader(io.BytesIO(sys.stdin.buffer.read(4*1024*1024+1)),strict=False)
        if reader.is_encrypted:raise ValueError("暂不支持加密 PDF")
        if len(reader.pages)>80:raise ValueError("PDF 最多 80 页")
        chunks=[];size=0;truncated=False
        for i,page in enumerate(reader.pages):
            text=page.extract_text() or ""
            if not text.strip():continue
            chunk=f"\n[第 {i+1} 页]\n"+text
            chunks.append(chunk);size+=len(chunk)
            if size>80000:truncated=True;break
        text="".join(chunks)
        if not text.strip():raise ValueError("没有可提取文字，暂不支持扫描件 OCR")
        print(json.dumps({"text":text[:80000],"truncated":truncated},ensure_ascii=False))
    except ValueError as e:print(json.dumps({"error":str(e)[:200]},ensure_ascii=False))
    except Exception:print(json.dumps({"error":"PDF 无法读取"},ensure_ascii=False))
if __name__=="__main__":main()
