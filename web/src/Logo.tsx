import {useId} from 'react';
/** The Capzoryx mark. The ring is a coin and a C. The bars inside are the owner's books, growing. The pointer is the
 * copilot: it leaves through the opening and shows the way ahead. Below 28px the bars go and the shapes get heavier.
 * The same drawing is in index.html (opening screen), public/favicon.svg and the icons made by scripts/make_icons.py. */
export function MarkShapes({small=false}:{small?:boolean}){
  const id=useId();
  return <><defs><linearGradient id={id} x1="8" y1="40" x2="38" y2="8" gradientUnits="userSpaceOnUse"><stop stopColor="#0fbf73"/><stop offset=".55" stopColor="#39ff8f"/><stop offset="1" stopColor="#c9ff4a"/></linearGradient></defs>
    {small?<path className="mark-ring" pathLength={1} d="M22.52 9.88A14.2 14.2 0 1 0 38.12 25.48" fill="none" stroke={`url(#${id})`} strokeWidth="7"/>
      :<><path className="mark-ring" pathLength={1} d="M23.47 8.81A15.2 15.2 0 1 0 39.19 24.53" fill="none" stroke={`url(#${id})`} strokeWidth="5.6" strokeLinecap="round"/>
        <rect className="mark-bar" x="16.4" y="26.6" width="4" height="5.4" rx="1.6" fill="#f2fff8"/><rect className="mark-bar late" x="22.2" y="23" width="4" height="9" rx="1.6" fill="#f2fff8"/></>}
    <g className="mark-pointer"><g transform={small?'translate(31.6 16.4) rotate(45) scale(1.3)':'translate(32.6 15.4) rotate(45) scale(1.12)'}><path d="M0-10 7.4 8 0 4.2Z" fill="#7bd61f"/><path d="M0-10-7.4 8 0 4.2Z" fill="#c9ff4a"/></g></g></>;
}
export function Logo({size=36}:{size?:number}){
  return <svg className="logo-mark" width={size} height={size} viewBox="0 0 48 48" aria-hidden="true" focusable="false"><rect x=".6" y=".6" width="46.8" height="46.8" rx="13" className="logo-tile"/><MarkShapes small={size<28}/></svg>;
}
export function Brand(){return <div className="brand"><Logo/><span className="brand-name">Capzoryx <b>Copilot</b></span></div>;}
