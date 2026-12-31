const $=id=>document.getElementById(id)
let current, timer
$('libraryLink').onclick=()=>$('library').scrollIntoView()
$('setupLink').onclick=()=>$('bandOptions').scrollIntoView()
function leaveEditor(){
  return !window.scoreDirty||confirm('저장하지 않은 변경 사항을 버리고 이동할까요?')
}
window.addEventListener('beforeunload',e=>{
  if(window.scoreDirty){e.preventDefault();e.returnValue=''}
})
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
for(const form of [$('upload'),$('keyboard'),$('drumAI')])form.onsubmit=async e=>{
  e.preventDefault()
  if(!leaveEditor())return
  window.scoreDirty=false
  $('msg').textContent='전송 중…'
  const p=await api(form.id==='upload'?'/projects':'/'+form.id,'POST',new FormData(e.target))
  e.target.reset()
  list();openProject(p.id)
}
async function openProject(id){
  if(!leaveEditor())return
  window.scoreDirty=false
  window.stopEditing?.()
  $('tools').replaceChildren()
  clearTimeout(timer)
  current='/projects/'+id
  const url=current
  const p=await api(url)
  if(current!==url)return
  $('studio').hidden=true
  for(const a of document.querySelectorAll('audio'))a.pause()
  const msg=$('msg')
  msg.textContent=p.error?p.error+' · 파일 확인 후 다시 업로드하세요':p.status
  if(p.status==='keyboard')msg.textContent='건반 후보 분석 중 · 로컬 CPU 처리'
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
  $('setupLink').hidden=!!(p.keyboard||p.drumAI)
  window.scrollTo(0,0)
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
  $('bandOptions').hidden=!!(p.keyboard||p.drumAI)
  if(p.drumAI){
    const k=p.drumAI
    $('description').textContent='YourMT3+ 실험 · 모델 '+k.model+' / 분리음 검출 '+k.acoustic+' / 같은 GM ±50ms 일치 '+k.matched+'쌍 · 미검증. 모델 후보만 표시 · 미지원 GM '+k.rawOnly+'개는 JSON에 보존. 닫힌 햇 42, 열린 햇 46, 탐 41/43/45/47/48/50, 라이드 51, 크래시 49, 스플래시 55'
    const raw=document.createElement('a')
    raw.href=url+'/drumAI.json';raw.textContent='양쪽 원시 후보 JSON'
    $('variants').append(raw)
    const stem=document.createElement('audio')
    stem.id='stem-drums';stem.controls=true;stem.src=url+'/drums.wav'
    $('stems').append('분리 드럼',stem)
    $('pdf').hidden=false
    refresh(url,p.revision,'drums')
    edit(p,url,p.variants.drums)
    return
  }
  if(p.keyboard){
    const k=p.keyboard
    $('editor').replaceChildren()
    $('preview').removeAttribute('src')
    $('pdf').hidden=true
    $('pdfStatus').textContent=''
    $('description').textContent=(k.source==='stem'?'독립 건반':'믹스 · 악기 오인 가능')+
      ' · Basic Pitch '+k.basic+' / YourMT3+ '+k.direct+' · 동일 MIDI ±50ms 일치 '+k.matched+
      '쌍 (정확도 미측정). 검토할 엔진을 선택하세요. 16분 격자에서 동시음은 합치고 길이는 다음 시작점까지 제한합니다.'
    for(const [mode,label] of [['keysBP',k.basicInput+' · Basic Pitch'],['keysMT','YourMT3+ · 직접 분석']]){
      button($('variants'),label,()=>{
        if(!leaveEditor())return
        $('pdf').hidden=false
        refresh(url,p.revision,mode)
        edit(p,url,p.variants[mode])
      })
    }
    const raw=document.createElement('a')
    raw.href=url+'/keyboard.json';raw.textContent='원시 후보와 출처 JSON'
    $('variants').append(raw)
    return
  }
  $('pdf').hidden=false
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
  if(p.detectedStart?.firstSignal!=null){
    const origin=p.detectedStart
    $('measurement').append(document.createElement('br'),'첫 유효음 '+origin.firstSignal+'초 · 시작점 후보 '+origin.offset+'초 (첫 강박은 검수 필요) ')
    button($('measurement'),'자동 시작점 적용',()=>{$('offset').value=origin.offset})
  }
  $('pulseResult').replaceChildren()
  $('pulse').disabled=false
  $('pulse').onclick=async()=>{
    const result=$('pulseResult')
    $('pulse').disabled=true
    result.textContent='타격 위치 비교 중…'
    try{
      const data=await api(url+'/pulse')
      if(current!==url)return
      result.textContent=data.candidates.length?
        data.source+' · 스네어 두 박 주기 / 킥 대비 / 8분 격자 집중도 (정확도 미측정). 박 위치는 첫 마디 추정과 다릅니다.':'안정된 박을 찾지 못했습니다.'
      if(data.origin?.firstSignal!=null){
        const o=data.origin
        const row=document.createElement('div')
        row.textContent='첫 유효음 '+o.firstSignal+'초'+(o.ensembleEntry!=null?' / 합주 진입 후보 '+o.ensembleEntry+'초':'')+' · 카운트인·픽업 확인 필요 '
        button(row,'자동 시작점 '+o.offset+'초 적용',()=>{$('offset').value=o.offset})
        result.append(row)
      }
      for(const c of data.candidates){
        const line=document.createElement('div')
        button(line,c.bpm+' BPM 선택',()=>{$('tempo').value=c.bpm})
        line.append(' '+c.snare+' / '+c.kickContrast+' / '+c.eighth+' ')
        if(c.startOffset!=null)button(line,'시작 구간 박 후보 · '+c.bpm+' BPM + '+c.startOffset+'초',()=>{
          $('tempo').value=c.bpm;$('offset').value=c.startOffset
        })
        result.append(line)
      }
    }catch(error){if(current===url)result.textContent=error.message}
    finally{if(current===url)$('pulse').disabled=false}
  }
  $('useAI').checked=true
  $('bassEngine').value='performance'
  function bassOptions(){
    const enabled=$('bassEngine').value==='performance'
    $('bassHint').textContent=enabled?'미검수 · 기존 악보가 있으면 별도 프로젝트를 만듭니다.':''
    $('generate').textContent=enabled&&p.variants?'새 프로젝트로 악보 5종 생성':p.variants?'악보 5종 다시 생성':'악보 5종 생성'
  }
  $('bassEngine').onchange=()=>{if($('bassEngine').value==='performance')$('useAI').checked=true; bassOptions()}
  $('useAI').onchange=()=>{$('bassEngine').value=$('useAI').checked?'performance':'legacy'; bassOptions()}
  bassOptions()
  const key=base.keyEstimate
  if(p.variants)$('measurement').append(document.createElement('br'),key?
    (base.keyId==null?'추정 조성 · ':'지정 조성 · ')+key.name+'  /  '+key.notes.join(' '):('keyEstimate' in base?'조성 미확인 · 조성을 직접 지정할 수 있습니다.':'기존 악보 · 다시 생성하면 조성을 분석합니다.'))
  if(base.diatonic?.length)$('measurement').append(document.createElement('br'),'다이아토닉 코드 · '+base.diatonic.join('  '))
  $('generate').onclick=async()=>{
    if(!leaveEditor())return
    const bassEngine=$('bassEngine').value
    const experimental=bassEngine==='performance'
    if(experimental&&!$('useAI').checked)throw Error('연주 검출은 악기 분리를 켜 주세요.')
    if(p.variants&&!experimental&&!confirm('다섯 악보의 편집 내용을 교체합니다. 원본 대역 악보는 유지됩니다.'))return
    const next=await api(url+'/sheets','POST',{bassEngine,extended:$('extended').checked,useAI:$('useAI').checked,keyId:$('keyId').value===''?null:+$('keyId').value,bpm:+$('tempo').value,meter:+$('beats').value,offset:+$('offset').value,revision:p.revision,replace:!!p.variants&&!experimental})
    if(next.id&&next.id!==id)list()
    window.scoreDirty=false
    openProject(next.id||id)
  }
  const modes={lead:['멜로디 + 코드','보컬 음역의 주선율 후보와 장·단3화음'],piano:['피아노','양손 편곡 · 실제 건반 연주 미채보'],drums:['드럼','자동 추정 · 킥 36, 스네어 38, 하이햇 42 · 플로어 탐 41, 로우 탐 45, 미들 탐 47, 하이 탐 50, 크래시 49, 라이드 51 · 검토 필요'],bass:['베이스','저역 단음 추정 · 실제 소리는 한 옥타브 아래'],guitar:['기타','통합 기타 후보 · 실제 소리는 한 옥타브 아래'],original:['원본 대역','대역별 검출 결과']}
  function show(mode){
    if(!leaveEditor())return
    for(const el of $('variants').querySelectorAll('button'))el.classList.toggle('active',el.textContent===modes[mode][0])
    $('description').textContent=modes[mode].join(' · ')
    if(mode==='drums'&&p.variants.drums.separated)$('description').append(' · 열린 햇 46, 크래시 49, 라이드 51은 드럼 교정에서 심벌 후보 찾기로 검토하세요.')
    if(mode==='bass'){
      const desc=$('description')
      if(p.variants.bass.bassEngine==='performance'){
        desc.textContent='연주 검출 실험 · 분리 베이스 · 실제 MIDI보다 한 옥타브 높게 기보 · 검토 필요 '
        const link=document.createElement('a')
        link.href=url+'/bass.json';link.download='bass.json';link.textContent='원시 타격 JSON'
        desc.append(link)
      }else desc.textContent='기존 FFT 추정 · 같은 음 병합'
    }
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
  $('pdfStatus').textContent=''
  $('pdf').onclick=async e=>{
    e.preventDefault()
    if(window.scoreDirty){$('pdfStatus').textContent='변경 사항을 먼저 저장하세요.';return}
    const {href,download}=e.currentTarget
    $('pdfStatus').textContent='PDF 생성 중…'
    try{
      const r=await fetch(href)
      if(!r.ok)throw Error((await r.json().catch(()=>({}))).error||'PDF 오류 '+r.status)
      const blob=await r.blob()
      if(await blob.slice(0,5).text()!=='%PDF-')throw Error('PDF 형식 오류')
      const link=document.createElement('a')
      link.href=URL.createObjectURL(blob);link.download=download;link.click()
      setTimeout(()=>URL.revokeObjectURL(link.href),60000)
      $('pdfStatus').textContent='PDF 다운로드 시작'
    }catch(err){$('pdfStatus').textContent=err.message}
  }
  $('preview').removeAttribute('srcdoc')
  $('preview').src=url+'/preview'+query
}
list()
