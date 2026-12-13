"""Deterministic bounded CSV profiling; never execute model-generated code."""
import csv,io,math,statistics
def profile(text):
    try:
        reader=csv.reader(io.StringIO(text))
        header=next(reader,[])
        if not header or len(header)>80:return None
        rows=[]
        for i,r in enumerate(reader):
            if i>=2000:break
            if len(r)==len(header):rows.append(r)
        result=[]
        for j,name in enumerate(header):
            vals=[];missing=0
            for r in rows:
                v=r[j].strip()
                if not v:missing+=1;continue
                try:
                    n=float(v)
                    if math.isfinite(n) and abs(n)<=1e100:vals.append(n)
                except ValueError:pass
            item={"column":name[:100],"missing":missing,"numeric":len(vals)}
            if vals:item.update(min=min(vals),max=max(vals),mean=statistics.fmean(vals),sum=sum(vals))
            result.append(item)
        return {"rows_analyzed":len(rows),"columns":result,"bounded":True}
    except (csv.Error,ValueError,OverflowError):return None
