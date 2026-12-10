/** The Capzoryx mark: a coin (today's cash), a road that bends into a C, and an arrow that climbs toward tomorrow. */
export const MARK_PATH='M22.35 15.01A10 10 0 1 0 29.88 31.16L34.19 25.64M29.23 26.25L34.19 25.64L34.8 30.6';
export function Logo({size=36}:{size?:number}){
  const small=size<24;
  return <svg className="logo-mark" width={size} height={size} viewBox="0 0 48 48" aria-hidden="true" focusable="false"><rect x=".6" y=".6" width="46.8" height="46.8" rx="13" className="logo-tile"/><path d={MARK_PATH} pathLength={1} fill="none" className="logo-road" strokeWidth={small?5.2:4} strokeLinecap="round" strokeLinejoin="round"/><circle cx="31.4" cy="15.2" r={small?3.8:3.2} className="logo-coin"/></svg>;
}
export function Brand(){return <div className="brand"><Logo/><span className="brand-name">Capzoryx <b>Copilot</b></span></div>;}
