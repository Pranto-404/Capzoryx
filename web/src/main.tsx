import {installedApp,nativeBuild} from './apiBase';
import { lazy, StrictMode, Suspense } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App';
import {VerifyPassport} from './Passport';
import {ThemeProvider} from './Theme';
import {I18nProvider} from './i18n';
import {warmUp} from './warm';
import {bootReady} from './Boot';
import {LazyBoundary} from './LazyBoundary';
import './style.css';
import './neon.css';
if(location.pathname==='/')warmUp();
const EmailUnsubscribe=lazy(()=>import('./EmailAlerts').then(module=>({default:module.EmailUnsubscribe})));
const CompetitionDemo=lazy(()=>import('./CompetitionDemo'));
const LenderView=lazy(()=>import('./LenderView'));
const PartnerPage=lazy(()=>import('./PartnerPage'));
const passport = /^\/verify\/([a-f0-9]{32})\/?$/.exec(location.pathname);
const demo = /^\/demo\/?$/.test(location.pathname);
const page = demo ? <Suspense fallback={<main/>}><CompetitionDemo/></Suspense>
  : location.pathname==='/bill-reminders/unsubscribe' ? <Suspense fallback={null}><EmailUnsubscribe/></Suspense>
  : /^\/lender\/?$/.test(location.pathname) ? <Suspense fallback={<main/>}><LenderView/></Suspense>
  : /^\/partner\/?$/.test(location.pathname) ? <Suspense fallback={<main/>}><PartnerPage/></Suspense>
  : passport ? <VerifyPassport id={passport[1]}/> : <App/>;
// The root boundary keeps a failed public page or a render error from leaving a blank screen.
createRoot(document.getElementById('root')!).render(<StrictMode><ThemeProvider><I18nProvider><LazyBoundary>{page}</LazyBoundary></I18nProvider></ThemeProvider></StrictMode>);
// Public pages have nothing to wait for; the app itself says when its first screen is ready.
if(location.pathname!=='/')bootReady();

if (!nativeBuild && import.meta.env.PROD && 'serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js').then(reg => {
      // Look for a new version whenever the owner comes back to the page or the installed app.
      document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') void reg.update().catch(() => {}); });
      if (!installedApp) return;
      // The installed app has no footer with an update button: switch to the new version by itself, once.
      const apply = (worker: ServiceWorker | null) => { if (worker && navigator.serviceWorker.controller) worker.postMessage('ACTIVATE_UPDATE'); };
      apply(reg.waiting);
      reg.addEventListener('updatefound', () => {
        const worker = reg.installing;
        worker?.addEventListener('statechange', () => { if (worker.state === 'installed') apply(worker); });
      });
      let reloaded = false;
      navigator.serviceWorker.addEventListener('controllerchange', () => { if (!reloaded) { reloaded = true; location.reload(); } });
    }).catch(() => {});
  });
}

if(installedApp)document.documentElement.classList.add('native-app');
if(nativeBuild){
  void import('./nativeLinks').then(module=>module.listenToNativeLinks());
}
