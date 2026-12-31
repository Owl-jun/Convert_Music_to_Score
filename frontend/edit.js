function edit(project,url,source){
  const panel=$('editor')
  let score=structuredClone(source),part=0,index=0,chord=0
  const beat=source.divisions||4
  const undo=[],redo=[]
  function change(fn){
    undo.push(structuredClone(score));redo.length=0
    fn();draw()
  }
  function draw(){
    panel.innerHTML=`<h2>이벤트 편집</h2>
    <p>한 박은 ${beat}칸입니다. 시작은 0부터, 음높이는 MIDI 번호로 입력하세요. 빈 구간은 쉼표로 채웁니다. 아래 악보와 PDF는 저장 후 갱신됩니다.</p>
    <label>BPM <input id="bpm" type="number"></label>
    <label>박자 <input id="meter" type="number">/4</label><hr>
    <select aria-label="파트" id="part"></select>
    <label>이름 <input id="name" maxlength="20"></label>
    <label><input type="checkbox" id="visible"> 악보 포함</label><br>
    <select aria-label="이벤트" id="events"></select><br>
    <label>시작<input id="t" type="number"></label>
    <label>길이<input id="d" type="number"></label>
    <label>음높이<input id="p" type="number" placeholder="쉼표"></label><div id="actions"></div><hr>`
    const selected=score.parts[part],notes=selected.notes
    index=Math.max(0,Math.min(index,notes.length-1))
    score.parts.forEach((p,i)=>$('part').add(new Option(p.name,i)))
    $('part').value=part
    $('part').onchange=e=>{part=+e.target.value;index=0;draw()}
    const pitch=p=>p==null?'쉼표':score.mode==='drums'?({35:'어쿠스틱 킥',36:'킥',38:'스네어',40:'전자 스네어',42:'닫힌 햇',44:'페달 햇',46:'열린 햇',43:'하이 플로어 탐',48:'하이 미들 탐',52:'차이나',53:'라이드 벨',55:'스플래시',57:'크래시 2',59:'라이드 2',41:'플로어 탐',45:'로우 탐',47:'미들 탐',50:'하이 탐',49:'크래시',51:'라이드'})[p]:'C C# D D# E F F# G G# A A# B'.split(' ')[p%12]+(Math.floor(p/12)-1)
    const position=t=>(Math.floor(t/(score.meter*beat))+1)+'마디 '+(1+t%(score.meter*beat)/beat)+'박'
    notes.forEach((n,i)=>$('events').add(new Option(position(n.t)+' · '+[n.p,...(n.extra||[])].map(pitch).join(' '),i)))
    $('events').value=index
    $('events').onchange=e=>{index=+e.target.value;draw()}
    function field(target,k){
      const el=$(k)
      el.value=target[k]??''
      el.onchange=()=>change(()=>{target[k]=k==='name'?el.value:el.value===''?null:+el.value})
    }
    field(score,'meter');field(score,'bpm');field(selected,'name')
    $('visible').checked=selected.visible
    $('visible').onchange=()=>change(()=>selected.visible=!selected.visible)
    for(const k of ['t','d','p']){
      if(notes.length)field(notes[index],k)
      else $(k).disabled=true
    }
    const actions=$('actions')
    const event=notes[index]
    if(score.bassEngine==='performance' && event?.rawIndex!=null){
      const info=document.createElement('p')
      info.textContent='편집 전 타격 번호 '+event.rawIndex+(event.collisions?.length?' · 같은 칸에 추가 타격 '+event.collisions.join(', '):'')
      actions.append(info)
    }
    if(event?.rawIndices && score.experimental){
      const info=document.createElement('p')
      info.textContent='편집 전 모델 후보 · 분리음 일치 '+event.matched+' / 모델 단독 '+(event.rawIndices.length-event.matched)+' · 원시 번호 '+event.rawIndices.join(', ')
      for(const hit of event.evidence||[]){
        const line=document.createElement('div')
        line.textContent=hit.start.toFixed(3)+'초 · GM '+hit.pitch+' '+pitch(hit.pitch)+
          (hit.peer==null?' · 모델 단독':' · 분리음 '+hit.peer.toFixed(3)+'초')
        info.append(line)
      }
      if(event.rawIndices.length>new Set((event.evidence||[]).map(h=>h.pitch)).size)
        info.append('같은 격자의 동일 음을 합쳐 표시합니다.')
      actions.append(info)
    }else if(event?.rawIndices){
      const info=document.createElement('p')
      info.textContent='편집 전 후보 기준 · 두 엔진 일치 '+event.matched+' / 단독 '+(event.rawIndices.length-event.matched)+' · 원시 번호 '+event.rawIndices.join(', ')
      actions.append(info)
    }
    function listen(player,tick){
      for(const a of document.querySelectorAll('audio'))a.pause()
      player.currentTime=(score.offset||0)+tick*60/(beat*score.bpm)
      player.play()
    }
    if(notes.length&&['drums','guitar','bass','keysBP','keysMT'].includes(score.mode)){
      const stem=$('stem-'+score.mode)
      if(stem)button(actions,'분리음 듣기',()=>listen(stem,notes[index].t))
      button(actions,'원음 비교',()=>listen($('mix'),notes[index].t))
    }
    if(score.mode==='lead'&&notes.length){
      const note=notes[index]
      actions.insertAdjacentHTML('beforeend','<label>가사 <input id="lyric" maxlength="48" placeholder="가사 없음"></label><button id="listen">이 구간 듣기</button><br>')
      $('lyric').value=note.lyric||''
      $('lyric').onchange=e=>change(()=>{note.lyric=e.target.value.trim();note.lyricReview=false})
      $('listen').onclick=()=>{
        const player=note.source==='vocals'?$('stems').querySelector('audio')||$('mix'):$('mix')
        for(const a of document.querySelectorAll('audio'))a.pause()
        player.currentTime=(score.offset||0)+note.t*60/(beat*score.bpm)
        player.play()
      }
    }
    if(score.chords?.length){
      actions.insertAdjacentHTML('beforeend','<p>코드 수정 · 예시 C, Am, G7, Fmaj7, ?</p><select id="symbols" aria-label="코드 위치"></select><input id="symbol" aria-label="코드" size="8"><hr>')
      const kinds={modal:'모달 인터체인지',secondary:'세컨더리 도미넌트',substitute:'대리 도미넌트',dominant:'도미넌트',diatonic:'다이아토닉',manual:'직접 입력'}
      score.chords.forEach((c,i)=>$('symbols').add(new Option(position(c.t)+' · '+c.label+(c.function?' · '+c.function:''),i)))
      $('symbols').value=chord
      $('symbols').onchange=e=>{chord=+e.target.value;draw()}
      $('symbol').value=score.chords[chord].label
      const current=score.chords[chord]
      const reason=document.createElement('p')
      reason.textContent=[kinds[current.kind],current.function,current.coverage!=null?'코드 구성음 비중 '+Math.round(100*current.coverage)+'% · 검토 필요':''].filter(Boolean).join(' · ')
      actions.append(reason)
      score.chords.forEach((c,i)=>{
        if(['modal','secondary','substitute'].includes(c.kind))
          button(actions,position(c.t)+' · '+c.label+' · '+kinds[c.kind],()=>{chord=i;draw();listen($('mix'),c.t)})
      })
      button(actions,'코드 구간 듣기',()=>listen($('mix'),current.t))
      $('symbol').onchange=e=>change(()=>Object.assign(current,{label:e.target.value.trim(),kind:'manual',function:'',coverage:null}))
    }
    if(notes.length&&['guitar','drums','piano','keysBP','keysMT'].includes(score.mode)){
      actions.insertAdjacentHTML('beforeend','<label>동시음 MIDI <input id="extra" placeholder="예: 42,49"></label><br>')
      $('extra').value=(notes[index].extra||[]).join(',')
      $('extra').onchange=e=>change(()=>notes[index].extra=e.target.value.split(',').filter(x=>x.trim()).map(Number))
    }
    function add(p){
      change(()=>{index=notes.length;notes.push({t:Math.max(0,...notes.map(n=>n.t+n.d)),d:beat,p})})
    }
    button(actions,'음표 추가',()=>add(score.mode==='drums'?38:score.mode==='bass'?40:score.mode?60:part?69:45))
    button(actions,'쉼표 추가',()=>add(null))
    button(actions,'이벤트 삭제',()=>notes.length&&change(()=>notes.splice(index,1)))
    for(const [label,from,to] of [['실행 취소',undo,redo],['다시 실행',redo,undo]]){
      button(panel,label,()=>{if(from.length){to.push(score);score=from.pop();draw()}})
    }
    button(panel,'저장',async()=>{
      try{
        const result=await api(url,'PATCH',{revision:project.revision,score})
        project.revision=result.revision
        $('title').textContent=project.title+' · v'+result.revision
        Object.assign(source,structuredClone(score))
        refresh(url,result.revision,score.mode)
        $('notice').textContent='저장 완료'
      }catch(e){$('notice').textContent=e.message}
    })
    const notice=document.createElement('p');notice.id='notice'
    notice.textContent=JSON.stringify(source)===JSON.stringify(score)?'':'저장 전 변경 사항'
    panel.append(notice)
  }
  draw()
}
