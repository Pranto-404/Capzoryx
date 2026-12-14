import {useId} from 'react';
/** The Capzoryx mark. The thick ring is a coin and a C. The pointer is the copilot: it leaves through the opening and
 * shows the way ahead. One drawing for every size, with nothing small inside it, so it stays bold at 16px.
 * The same drawing is in index.html (opening screen), public/favicon.svg and the icons made by scripts/make_icons.py. */
export function MarkShapes(){
  const id=useId();
  return <><defs><linearGradient id={id} x1="8" y1="40" x2="38" y2="8" gradientUnits="userSpaceOnUse"><stop stopColor="#0fbf73"/><stop offset=".55" stopColor="#39ff8f"/><stop offset="1" stopColor="#c9ff4a"/></linearGradient></defs>
    <path className="mark-ring" pathLength={1} d="M21.62 10.11A14.6 14.6 0 1 0 37.89 26.38" fill="none" stroke={`url(#${id})`} strokeWidth="7.4" strokeLinecap="round"/>
    <g className="mark-pointer"><g transform="translate(31 17) rotate(45) scale(1.34)"><path d="M0-10 7.4 8 0 4.2Z" fill="#7bd61f"/><path d="M0-10-7.4 8 0 4.2Z" fill="#c9ff4a"/></g></g></>;
}
export function Logo({size=36}:{size?:number}){
  return <svg className="logo-mark" width={size} height={size} viewBox="0 0 48 48" aria-hidden="true" focusable="false"><rect x=".6" y=".6" width="46.8" height="46.8" rx="13" className="logo-tile"/><MarkShapes/></svg>;
}
export function Brand(){return <div className="brand"><Logo/><span className="brand-name">Capzoryx <b>Copilot</b></span></div>;}
