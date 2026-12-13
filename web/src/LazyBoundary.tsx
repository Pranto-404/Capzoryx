import {Component,type ReactNode} from 'react';
import {t} from './i18n';
export class LazyBoundary extends Component<{children:ReactNode},{failed:boolean}>{
 state={failed:false};
 static getDerivedStateFromError(){return {failed:true};}
 componentDidCatch(error:Error){
  // A page left open across an update asks for files that were replaced. Load the new version by itself, at most once a minute.
  if(!navigator.onLine||!/dynamically imported module|module script|preload CSS/i.test(error.message))return;
  try{const last=Number(sessionStorage.getItem('capzoryx-reloaded')||0);if(Date.now()-last<60000)return;sessionStorage.setItem('capzoryx-reloaded',String(Date.now()));window.location.reload();}catch{/* The button below still works. */}
 }
 render(){return this.state.failed?<section className="panel" role="alert"><h2>{t('This panel could not load.')}</h2><p>{t('Your saved records are still on the server. Reload to open the latest version.')}</p><button onClick={()=>window.location.reload()}>{t('Reload workspace')}</button></section>:this.props.children;}
}
