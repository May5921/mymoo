/** Dismiss the first-paint logo as soon as the real startup state is known. */
export function finishSplash(immediate=false){
 const splash=document.getElementById("may-splash");if(!splash)return;
 if(immediate||splash.classList.contains("leaving")||window.matchMedia("(prefers-reduced-motion: reduce)").matches){splash.remove();return}
 splash.classList.add("leaving");
 splash.addEventListener("animationend",()=>splash.remove(),{once:true});
 // A missing animation event must not leave an overlay behind.
 window.setTimeout(()=>splash.remove(),250);
}
