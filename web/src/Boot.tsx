import {useEffect,useState} from 'react';
import {t} from './i18n';
declare global{interface Window{capzoryxBoot?:{ready:()=>void;limit:()=>void}}}

/** The first real screen is on the page: the opening logo may go. */
export function bootReady(){requestAnimationFrame(()=>window.capzoryxBoot?.ready());}

/** The same logo as the opening screen, while a signed-in person's books are on the way. */
export function BootWait(){
  const [slow,setSlow]=useState(false);
  useEffect(()=>{window.capzoryxBoot?.limit();const id=window.setTimeout(()=>setSlow(true),6000);return()=>clearTimeout(id);},[]);
  return <main className="boot-wait" role="status"><div className="boot-sky"/>
    <svg className="boot-mark" viewBox="4 6 40 36" aria-hidden="true"><path d="M22.35 15.01A10 10 0 1 0 29.88 31.16L34.19 25.64M29.23 26.25L34.19 25.64L34.8 30.6"/><path className="run" pathLength="1" d="M22.35 15.01A10 10 0 1 0 29.88 31.16L34.19 25.64"/><circle cx="31.4" cy="15.2" r="3.2"/></svg>
    <div className="boot-name" aria-hidden="true">Capzoryx <b>Copilot</b></div>
    <p className="boot-note">{slow?t('The server is waking up. The first opening can take up to a minute.'):t('Opening your workspace…')}</p></main>;
}
