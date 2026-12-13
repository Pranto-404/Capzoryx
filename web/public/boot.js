try{var t=localStorage.getItem('safeledger-theme');if(t==='dark'||t==='light')document.documentElement.setAttribute('data-theme',t);}catch(e){}
// Opening screen: stays at least long enough to see the mark, at most LIMIT, and goes as soon as the app says its first screen is ready.
(function(){
  var start=performance.now(),ready=false,gone=false,SHOWN=700,LIMIT=3600;
  function leave(){
    if(gone)return;gone=true;
    var el=document.getElementById('boot');if(!el)return;
    el.classList.add('leave');setTimeout(function(){el.remove();},400);
  }
  function check(){var past=performance.now()-start;if(ready&&past>=SHOWN)leave();else if(ready)setTimeout(leave,SHOWN-past);}
  window.capzoryxBoot={ready:function(){ready=true;check();},limit:function(){setTimeout(leave,Math.max(0,LIMIT-(performance.now()-start)));}};
})();
