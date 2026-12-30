const $=id=>document.getElementById(id)
let current, timer
for(const [i,name] of 'C Db D Eb E F Gb G Ab A Bb B C C# D Eb E F F# G G# A Bb B'.split(' ').entries()){
  $('keyId').add(new Option(name+(i<12?' major':' minor'),i))
}
async function api(url,method='GET',body){
  const headers={'X-Local':'1'}
  if(body && !(body instanceof FormData)){
    headers['Content-Type']='application/json'
    body=JSON.stringify(body)
  }
  const r=await fetch(url,{method,headers,body})
  if(!r.ok && r.headers.get('content-type')?.includes('application/json'))throw Error((await r.json()).error)
  if(!r.ok)throw Error(({409:'저장 충돌 또는 작업 중입니다. 다시 열어 주세요.',400:'음표 겹침, 파트 선택 및 입력 범위를 확인하세요.',413:'용량 초과',415:'지원하지 않는 형식'})[r.status]||r.status)
  return r.json()
}
window.onunhandledrejection=e=>$('msg').textContent=e.reason.message
function button(parent,label,fn){
  const b=document.createElement('button')
  b.textContent=label;b.onclick=fn;parent.append(b)
}
async function list(){
  const projects=await api('/projects')
  $('list').replaceChildren()
  for(const p of projects)button($('list'),p.title,()=>openProject(p.id))
}
$('upload').onsubmit=async e=>{
  e.preventDefault()
  $('msg').textContent='전송 중…'
  const p=await api('/projects','POST',new FormData(e.target))
  e.target.reset()
  list();openProject(p.id)
}
async function openProject(id){
  clearTimeout(timer)
  current='/projects/'+id
  const url=current
  const p=await api(url)
  if(current!==url)return
  $('studio').hidden=true
  for(const a of document.querySelectorAll('audio'))a.pause()
  const msg=$('msg')
  msg.textContent=p.error?p.error+' · 파일 확인 후 다시 업로드하세요':p.status
  if(!['failed','cancelled','ready'].includes(p.status)){
    button(msg,'취소',async()=>{await api(url,'POST');openProject(id)})
    timer=setTimeout(()=>openProject(id),800);return
  }
  button(msg,'삭제',async()=>{
    if(confirm('원본과 편집 기록을 삭제할까요?')){await api(url,'DELETE');location.reload()}
  })
  if(p.status!=='ready')return
  if(!('detectedBpm' in p)){
    msg.textContent='기존 음원의 BPM 측정 중…'
    await api(url+'/tempo','POST')
    if(current===url)timer=setTimeout(()=>openProject(id),600)
    return
  }
  $('studio').hidden=false
  $('title').textContent=p.title+' · v'+p.revision
  $('mix').src=url+'/mix.wav'
  $('low').src=url+'/0.wav'
  $('high').src=url+'/1.wav'
  const pending=p.sheetStatus==='working'
  $('generate').disabled=pending
  $('generate').textContent=pending?'분석 중…':p.variants?'악보 5종 다시 생성':'악보 5종 생성'
  $('variants').replaceChildren()
  $('stems').replaceChildren()
  if(pending){
    $('editor').replaceChildren();$('description').textContent=p.sheetProgress||'분석 중…'
    timer=setTimeout(()=>openProject(id),1000);return
  }
  if(p.sheetStatus==='failed')msg.append(' · '+p.sheetError)
  const base=p.variants?.lead||p.score
  $('keyId').value=base.keyId??''
  $('extended').checked=base.extended??true
  if(base.separated){
    const sources={vocals:'보컬',drums:'드럼',bass:'베이스',other:'반주 (기타 포함)'}
    if(base.guitarDetected)sources.guitar='기타'
    for(const [file,label] of Object.entries(sources)){
      const audio=document.createElement('audio')
      audio.id='stem-'+file
      audio.controls=true;audio.preload='none';audio.src=url+'/'+file+'.wav'
      $('stems').append(label,audio)
    }
  }
  const auto=p.detectedBpm
  $('tempo').value=(!p.variants&&!p.revision&&auto)||base.bpm
  $('beats').value=base.meter;$('offset').value=base.offset||0
  $('measurement').textContent=auto?'자동 측정 · '+auto+' BPM ':'박을 찾기 어렵습니다. BPM을 직접 확인하세요.'
  if(auto)button($('measurement'),'측정값 적용',()=>{$('tempo').value=auto})
  const key=base.keyEstimate
  if(p.variants)$('measurement').append(document.createElement('br'),key?
    (base.keyId==null?'추정 조성 · ':'지정 조성 · ')+key.name+'  /  '+key.notes.join(' '):('keyEstimate' in base?'조성 미확인 · 조성을 직접 지정할 수 있습니다.':'기존 악보 · 다시 생성하면 조성을 분석합니다.'))
  if(base.diatonic?.length)$('measurement').append(document.createElement('br'),'다이아토닉 코드 · '+base.diatonic.join('  '))
  $('generate').onclick=async()=>{
    if(p.variants&&!confirm('다섯 악보의 편집 내용을 교체합니다. 원본 대역 악보는 유지됩니다.'))return
    await api(url+'/sheets','POST',{extended:$('extended').checked,useAI:$('useAI').checked,keyId:$('keyId').value===''?null:+$('keyId').value,bpm:+$('tempo').value,meter:+$('beats').value,offset:+$('offset').value,revision:p.revision,replace:!!p.variants})
    openProject(id)
  }
  const modes={lead:['멜로디 + 코드','보컬 음역의 주선율 후보와 장·단3화음'],piano:['피아노','멜로디와 저음을 양손에 배치한 편곡'],drums:['드럼','타격 추정 · 킥 36, 스네어 38, 하이햇 42, 탐 45, 심벌 49'],bass:['베이스','저역 단음 추정 · 실제 소리는 한 옥타브 아래'],guitar:['기타','코드 기반 3화음 편곡 · 실제 소리는 한 옥타브 아래'],original:['원본 대역','대역별 검출 결과']}
  function show(mode){
    $('description').textContent=modes[mode].join(' · ')
    if(mode==='guitar'&&base.guitarDetected)$('description').textContent='통합 기타 · 기타 1/2 미구분 · 동시음과 시작점은 검토가 필요합니다.'
    if(mode==='guitar'&&!base.separated&&!p.variants.guitar.parts[0].notes.length)$('description').textContent='코드만 표시합니다. 기타 음표는 악기 분리를 켜고 다시 생성하세요.'
    if(mode==='lead'&&base.separated){
      const count=base.parts[0].notes.filter(n=>n.lyric).length
      $('description').textContent='보컬 선율과 간주 · 가사 '+count+'개 음표에 배치 · 자동 인식 가사는 검토해 주세요.'
    }
    const score=mode==='original'?p.score:p.variants[mode]
    refresh(url,p.revision,score.mode)
    edit(p,url,score)
  }
  if(p.variants)for(const [key,[label]] of Object.entries(modes))button($('variants'),label,()=>show(key))
  show(p.variants?'lead':'original')
}
function refresh(url,revision,mode){
  const query='?v='+revision+'&mode='+(mode||'')
  $('pdf').href=url+'/score.pdf'+query
  $('pdf').download=(mode||'score')+'.pdf'
  $('preview').src=url+'/preview'+query
}
list()
