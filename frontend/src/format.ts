/** Render common LaTeX delimiters without changing stored text or code examples. */
export function mathDelimiters(source:string):string{
 let out="",i=0,inline=0,fence="",lineStart=true;
 while(i<source.length){
  if(lineStart){
   const m=/^[ \t]{0,3}(\x60{3,}|~{3,})[^\r\n]*/.exec(source.slice(i));
   if(m&&(!fence||m[1][0]===fence[0]&&m[1].length>=fence.length)){
    fence=fence?"":m[1];out+=m[0];i+=m[0].length;lineStart=false;continue
   }
  }
  const ch=source[i];
  if(ch==="\n"){out+=ch;i++;lineStart=true;continue}
  lineStart=false;
  if(!fence&&ch==="\x60"){
   const run=/^\x60+/.exec(source.slice(i))![0];if(!inline)inline=run.length;else if(inline===run.length)inline=0;
   out+=run;i+=run.length;continue
  }
  if(!fence&&!inline&&ch==="\\"&&source[i+1]==="\\"){out+=source.slice(i,i+2);i+=2;continue}
  if(!fence&&!inline&&ch==="\\"&&(source[i+1]==="("||source[i+1]==="[")){
   const block=source[i+1]==="[",close=block?"\\]":"\\)";
   const end=source.indexOf(close,i+2);
   if(end!==-1){
    const value=source.slice(i+2,end);
    if(value.trim()&&(block||!value.includes("\n"))){
     out+=block?"\n\n$$\n"+value.trim()+"\n$$\n\n":"$"+value+"$";i=end+2;continue
    }
   }
  }
  out+=ch;i++;
 }
 return out
}
