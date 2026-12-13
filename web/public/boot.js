// Runs before the first paint: the saved theme, and whether this tab has already shown the opening once.
(function(){
  var root=document.documentElement,again=false;
  try{var t=localStorage.getItem('safeledger-theme');if(t==='dark'||t==='light')root.setAttribute('data-theme',t);}catch(e){}
  try{again=sessionStorage.getItem('capzoryx-opened')==='1';sessionStorage.setItem('capzoryx-opened','1');}catch(e){}
  var still=!!(window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches);
  root.classList.add('booting');if(again)root.classList.add('boot-again');
  // First opening: the mark draws itself. After that a refresh shows it ready and leaves as soon as the screen is there.
  var start=performance.now(),ready=false,gone=false,SHOWN=still?300:again?260:1150,LIMIT=3600,MOVE=again?420:600;
  function end(){var el=document.getElementById('boot');if(el)el.remove();root.classList.remove('booting');}
  function leave(){
    if(gone)return;gone=true;
    var el=document.getElementById('boot');if(!el)return end();
    var mark=el.querySelector('.boot-mark'),to=null,all=document.querySelectorAll('#root .brand .logo-mark');
    for(var i=0;i<all.length&&!to;i++){var r=all[i].getBoundingClientRect();if(r.width&&r.top>=0&&r.top<160)to=r;}
    el.classList.add('leave');
    if(!mark||!mark.animate||still||!to){el.classList.add('stay');setTimeout(end,460);return;}
    // The mark flies to its own place in the page, and the page's logo takes over when it lands.
    var from=mark.getBoundingClientRect();
    mark.animate({transform:['none','translate('+(to.left-from.left)+'px,'+(to.top-from.top)+'px) scale('+to.width/from.width+')']},{duration:MOVE,easing:'cubic-bezier(.6,0,.12,1)',fill:'forwards'});
    setTimeout(function(){root.classList.add('boot-landed');mark.animate({opacity:[1,0]},{duration:160,fill:'forwards'});},MOVE);
    setTimeout(function(){end();root.classList.remove('boot-landed');},MOVE+180);
  }
  function check(){var past=performance.now()-start;if(!ready)return;if(past>=SHOWN)leave();else setTimeout(leave,SHOWN-past);}
  window.capzoryxBoot={ready:function(){ready=true;check();},limit:function(){setTimeout(leave,Math.max(0,LIMIT-(performance.now()-start)));}};
  // Never leave the page covered, whatever happens to the app.
  setTimeout(leave,12000);
})();
