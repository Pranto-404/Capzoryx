import {useEffect,useState} from 'react';
import {t} from './i18n';
import {MarkShapes} from './Logo';
declare global{interface Window{capzoryxBoot?:{ready:()=>void;limit:()=>void}}}

/** The first real screen is on the page: the opening logo may go. */
export function bootReady(){requestAnimationFrame(()=>window.capzoryxBoot?.ready());}

/** The same logo as the opening screen, while a signed-in person's books are on the way. */
export function BootWait(){
  const [slow,setSlow]=useState(false);
  useEffect(()=>{window.capzoryxBoot?.limit();const id=window.setTimeout(()=>setSlow(true),6000);return()=>clearTimeout(id);},[]);
  return <main className="boot-wait" role="status"><div className="boot-sky"/>
    <svg className="boot-mark" viewBox="0 0 48 48" aria-hidden="true"><MarkShapes/></svg>
    <div className="boot-name" aria-hidden="true">Capzoryx <b>Copilot</b></div>
    <p className="boot-note">{slow?t('The server is waking up. The first opening can take up to a minute.'):t('Opening your workspace…')}</p></main>;
}
