// Keep the static shell visible when a production bundle fails to load.
import("./main").catch((error:unknown)=>{
 console.error("May startup bundle failed",error);
 const message=document.getElementById("may-startup-message");
 if(message)message.textContent="前端资源加载失败，请重新加载。若仍失败，检查 /assets/ 静态资源、JS MIME 类型及部署版本是否一致。";
});
