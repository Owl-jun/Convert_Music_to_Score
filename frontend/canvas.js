function noteIcon(key){
  const stem=key===7?'':'<path d="M13 18V3" stroke="currentColor" stroke-width="1.6"/>'
  const flags=Array.from({length:Math.max(0,5-key)},(_,i)=>
    '<path d="M13 '+(3+4*i)+'q8 4 5 10q0-4-5-6Z"/>').join('')
  return '<svg viewBox="0 0 24 24" width="23" height="23" fill="currentColor" aria-hidden="true"><ellipse cx="9" cy="18" rx="4.3" ry="2.8" transform="rotate(-22 9 18)" stroke="currentColor" stroke-width="1.8" fill="'+(key>=6?'none':'currentColor')+'"/>'+stem+flags+'</svg>'
}
// The preview remains a script-free sandbox. Only the parent binds notation IDs.
function scoreCanvas(url,project,getScore,select,shortcut){
  window.stopEditing?.()
  const frame=$('preview'),status=$('renderState')
  const lifetime=new AbortController()
  let timer,request,version=0,zoom=100,scroll=[0,0],ready=false
  let target='',reveal=false
  function size(){
    $('zoom').textContent=zoom+'%'
    frame.contentDocument?.documentElement.style.setProperty('--page',zoom+'%')
  }
  $('zoomOut').onclick=()=>{zoom=Math.max(50,zoom-15);size()}
  $('zoomIn').onclick=()=>{zoom=Math.min(280,zoom+15);size()}
  $('zoom').onclick=()=>{zoom=100;size()}
  function highlight(){
    const doc=frame.contentDocument
    if(!ready||!doc)return
    doc.querySelectorAll('.picked').forEach(g=>g.classList.remove('picked'))
    if(!target)return
    const nodes=doc.querySelectorAll('[id^="'+target+'-"]')
    nodes.forEach(g=>g.classList.add('picked'))
    if(reveal&&nodes.length){
      const rect=nodes[0].getBoundingClientRect()
      if(rect.top<10||rect.bottom>frame.clientHeight-10||rect.left<0||rect.right>frame.clientWidth){
        frame.contentWindow.scrollBy(rect.left-frame.clientWidth/2,rect.top-frame.clientHeight/2)
      }
      reveal=false
    }
  }
  function loaded(){
    const doc=frame.contentDocument
    if(!doc?.querySelector('svg')||doc.getElementById('scoreStyle'))return
    const style=doc.createElement('style')
    style.id='scoreStyle'
    style.textContent=`
      body{background:#dfe3ec;margin:0;padding:20px;box-sizing:border-box}
      section{background:white;box-shadow:0 2px 8px #1b253423;margin:0 auto 20px;
        width:var(--page,100%);max-width:none;min-width:480px;box-sizing:border-box}
      section>svg{display:block;width:100%;height:auto;aspect-ratio:210/296}
      header{top:2.1%;left:5%;right:5%;font:12px system-ui;color:#555b6d}
      g[id^="event-"],g[id^="gap-"]{cursor:pointer;pointer-events:bounding-box;touch-action:manipulation}
      g[id^="event-"]:hover,g[id^="gap-"]:hover,.picked{color:#5843e8!important;fill:#5843e8!important}
      .picked{filter:drop-shadow(0 0 3px #7767ff99)}
      .picked .notehead,.picked .rest,.picked use{color:#5030ed!important;fill:#5030ed!important}
      @media(max-width:550px){body{padding:9px}}
    `
    doc.head.append(style)
    doc.addEventListener('click',e=>{
      if(!ready)return
      const node=e.target.closest('[id^="event-"],[id^="gap-"]')
      if(!node)return
      const [kind,p,i,t,k,d]=node.id.split('-')
      select(+p,+i,kind==='gap'?{t:+t,d:+d}:null,+k)
    })
    doc.addEventListener('keydown',shortcut)
    size()
    frame.contentWindow.scrollTo(...scroll)
    ready=true
    status.textContent=doc.querySelectorAll('section').length+'쪽 · 음표나 쉼표를 눌러 편집'
    highlight()
  }
  frame.onload=loaded
  document.addEventListener('keydown',shortcut,{signal:lifetime.signal})
  function cancel(){
    version++
    clearTimeout(timer)
    request?.abort()
  }
  window.stopEditing=()=>{
    lifetime.abort();cancel();frame.onload=null
  }
  function update(){
    cancel()
    const id=version
    ready=false
    status.textContent='악보 갱신 중…'
    timer=setTimeout(async()=>{
      request=new AbortController()
      try{
        const r=await fetch(url+'/draft',{method:'POST',signal:request.signal,
          headers:{'X-Local':'1','Content-Type':'application/json'},
          body:JSON.stringify({revision:project.revision,score:getScore()})})
        if(!r.ok)throw Error(r.status===409?'저장본이 변경됐습니다. 다시 열어 주세요.':'입력 범위나 음표 겹침을 확인하세요.')
        const html=await r.text()
        if(id!==version)return
        scroll=[frame.contentWindow.scrollX,frame.contentWindow.scrollY]
        frame.srcdoc=html
      }catch(e){if(id===version)status.textContent=e.message}
    },180)
  }
  return {update,select(p,i,gap,move=false){
    target=gap?'gap-'+p+'-'+gap.t:'event-'+p+'-'+i
    reveal=move;highlight()
  },saved(){
    cancel()
    scroll=[frame.contentWindow.scrollX,frame.contentWindow.scrollY]
    ready=false
  }}
}
