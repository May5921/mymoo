import "./brand.css";
export const MAY_PATH="M7 45 C4 29 4 8 17 8 C32 8 41 44 51 52 C67 63 71 34 60 20 C48 3 37 30 26 45 C16 59 8 58 7 45Z";
export function MayMark({size=26,motion="static",className=""}:{size?:number;motion?:"static"|"draw"|"breathe"|"working";className?:string}){
 return <svg className={"may-mark "+(motion==="draw"?"may-draw":motion==="breathe"?"may-breathe":motion==="working"?"may-working":"")+" "+className} width={size} height={size*64/72} viewBox="0 0 72 64" preserveAspectRatio="xMidYMid meet" fill="none" aria-hidden="true"><path d={MAY_PATH} stroke="currentColor" strokeWidth="5" strokeLinejoin="round" strokeLinecap="round"/></svg>
}
