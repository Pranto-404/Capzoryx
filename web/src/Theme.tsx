import {Icon} from './Icon';
import {createContext,useContext,useLayoutEffect,useState,type ReactNode,type MouseEvent} from 'react';
import {flushSync} from 'react-dom';
import {t} from './i18n';
type Theme='light'|'dark';
const KEY='safeledger-theme';
/** The browser bar takes the colour of the ground, so the app runs edge to edge. */
const BAR:Record<Theme,string>={light:'#eff4f0',dark:'#050b08'};
const ThemeContext=createContext<{theme:Theme;toggle:(x?:number,y?:number)=>void}>({theme:'light',toggle:()=>{}});
export function ThemeProvider({children}:{children:ReactNode}){
 const [theme,setTheme]=useState<Theme>(()=>{try{return localStorage.getItem(KEY)==='dark'?'dark':'light';}catch{return 'light';}});
 useLayoutEffect(()=>{
  document.documentElement.dataset.theme=theme;
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content',BAR[theme]);
  try{localStorage.setItem(KEY,theme);}catch{/* Theme preference is optional. */}
 },[theme]);
 // Switching themes opens a ring of light from the switch that was tapped.
 const toggle=(x?:number,y?:number)=>{
  const next:Theme=theme==='light'?'dark':'light';
  const run=()=>flushSync(()=>setTheme(next));
  const doc=document as Document&{startViewTransition?:(cb:()=>void)=>{ready:Promise<void>;finished:Promise<void>}};
  let reduce=false;try{reduce=matchMedia('(prefers-reduced-motion: reduce)').matches;}catch{/* old browser */}
  if(!doc.startViewTransition||reduce){run();return;}
  const root=document.documentElement;
  root.style.setProperty('--vx',`${x??innerWidth-40}px`);root.style.setProperty('--vy',`${y??40}px`);
  root.classList.add('vt-theme');
  const vt=doc.startViewTransition(run);
  vt.ready.catch(()=>{/* a newer transition replaced this one */});
  vt.finished.catch(()=>{}).finally(()=>root.classList.remove('vt-theme'));
 };
 return <ThemeContext.Provider value={{theme,toggle}}>{children}</ThemeContext.Provider>;
}
export const useTheme=()=>useContext(ThemeContext);
export function ThemeButton(){
 const {theme,toggle}=useContext(ThemeContext);
 const click=(e:MouseEvent<HTMLButtonElement>)=>{const r=e.currentTarget.getBoundingClientRect();toggle(r.left+r.width/2,r.top+r.height/2);};
 return <button type="button" className="secondary theme-toggle" onClick={click} aria-label={theme==='light'?t('Switch to dark theme'):t('Switch to light theme')} aria-pressed={theme==='dark'}><span aria-hidden="true"><Icon name={theme==='light'?'moon':'sun'}/></span><span>{theme==='light'?t('Dark'):t('Light')}</span></button>;
}
