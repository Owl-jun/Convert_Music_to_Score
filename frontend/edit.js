function edit(project,url,source){
  const panel=$('editor')
  let score=structuredClone(source),part=0,index=0,chord=0
  const beat=source.divisions||4
  const references=new Map()
  let review=null,auditionEvents=null,cymbalRate=null
  const undo=[],redo=[]
  let gap=null,voice=0,follow=false,saving=false
  window.scoreDirty=false
  const canvas=scoreCanvas(url,project,()=>score,(p,i,blank,k)=>{
    if(!score.parts[p]||(!blank&&!score.parts[p].notes[i]))return
    part=p;gap=blank;voice=k
    if(!blank)index=i
    draw()
  },shortcut)
  const kit=[35,36,41,45,43,38,40,47,48,50,44,42,46,51,53,49,55,57,59,52]
  function currentNote(){return score.parts[part].notes[index]}
  function navigate(delta){
    const notes=score.parts[part].notes
    const order=notes.map((n,i)=>i).sort((a,b)=>notes[a].t-notes[b].t)
    if(!order.length)return
    let next=order.indexOf(index)+delta
    if(gap)next=delta>0?order.filter(i=>notes[i].t<gap.t).length:order.filter(i=>notes[i].t<gap.t).length-1
    index=order[Math.max(0,Math.min(order.length-1,next))]
    gap=null;voice=0;follow=true;draw()
  }
  function transpose(delta){
    const n=currentNote()
    if(gap||n?.p==null)return
    const pitches=[n.p,...(n.extra||[])]
    const old=pitches[voice]
    if(old==null)return
    const next=score.mode==='drums'?kit[kit.indexOf(old)+Math.sign(delta)]:old+delta
    if(next==null||next<21||next>108||pitches.includes(next))return
    change(()=>{if(voice)n.extra[voice-1]=next;else n.p=next})
  }
  function insert(duration){
    const notes=score.parts[part].notes
    const n=currentNote()
    const t=gap?.t??(n?n.t+n.d:0)
    const after=notes.filter(v=>v.t>=t).sort((a,b)=>a.t-b.t)[0]
    const d=Math.min(duration??beat,after?after.t-t:Infinity,gap?.d??Infinity)
    if(d<1){$('notice').textContent='빈 쉼표를 선택하거나 앞 음표를 줄여 주세요.';return}
    const p=n?.p??(score.mode==='drums'?38:score.mode==='bass'?40:60)
    change(()=>{
      notes.push({t,d,p});notes.sort((a,b)=>a.t-b.t)
      index=notes.findIndex(v=>v.t===t);voice=0;follow=true
    })
  }
  function length(d){
    if(gap)return insert(d)
    const n=currentNote()
    if(!n||!Number.isInteger(d)||d<1)return
    if(score.parts[part].notes.some(v=>v.t>n.t&&v.t<n.t+d)){
      $('notice').textContent='다음 음표와 겹칩니다.';return
    }
    change(()=>n.d=d)
  }
  function rest(){
    const n=currentNote()
    if(gap||!n)return
    change(()=>{
      n.p=n.p==null?(score.mode==='drums'?38:score.mode==='bass'?40:60):null
      delete n.extra;delete n.lyric;voice=0
    })
  }
  function play(){
    const audio=$('mix')
    if(!audio.paused){audio.pause();return}
    const t=gap?.t??currentNote()?.t??0
    audio.currentTime=Math.max(0,(score.offset||0)+(score.bassAlignment?.shift||0)+t*60/(beat*score.bpm))
    audio.play().catch(()=>{})
  }
  function shortcut(e){
    if(e.isComposing||e.altKey||saving||$('studio').hidden)return
    const key=e.key.toLowerCase()
    if(e.ctrlKey||e.metaKey){
      if(key==='s'){e.preventDefault();document.activeElement?.blur();$('saveScore')?.click()}
      if(e.target.closest?.('input,select,textarea'))return
      if(key==='z'||key==='y'){e.preventDefault();$(key==='y'||e.shiftKey?'redo':'undo')?.click()}
      return
    }
    if(e.target.closest?.('input,select,textarea,button,a,audio,summary'))return
    const fn={arrowleft:()=>navigate(-1),arrowright:()=>navigate(1),
      arrowup:()=>transpose(e.shiftKey?12:1),arrowdown:()=>transpose(e.shiftKey?-12:-1),
      ' ':play,delete:()=>$('deleteEvent')?.click(),'0':rest,n:()=>insert(),
      '.':()=>toggleDot()}[key]
    if(fn){e.preventDefault();fn()}
    else if(/^[2-7]$/.test(key)){e.preventDefault();length(beat*2**(+key-5))}
  }
  function toggleDot(){
    const d=currentNote()?.d
    if(!gap&&d)length(d%3===0?d*2/3:d*1.5)
  }
  function change(fn){
    if(saving)return
    references.clear();review=null
    undo.push(structuredClone(score));redo.length=0
    fn();gap=null;draw();canvas.update()
  }
  function draw(){
    const side=panel.parentElement,oldScroll=side.scrollTop
    panel.innerHTML=`<h2>악보 속성</h2>
    <div class="fields">
    <label>BPM <input id="bpm" type="number"></label>
    <label>박자 <input id="meter" type="number">/4</label></div>
    <select aria-label="파트" id="part"></select>
    <label>이름 <input id="name" maxlength="20"></label>
    <label><input type="checkbox" id="visible"> 악보 포함</label><br>
    <hr><h2 id="selection"></h2><select aria-label="이벤트" id="events"></select>
    <div class="fields"><label>시작 칸<input id="t" type="number"></label>
    <label>길이<input id="d" type="number"></label>
    <label>MIDI<input id="p" type="number" placeholder="쉼표"></label></div>
    <small>한 박 ${beat}칸 · 시작은 0부터</small><div id="actions"></div>`
    const selected=score.parts[part],notes=selected.notes
    index=Math.max(0,Math.min(index,notes.length-1))
    score.parts.forEach((p,i)=>$('part').add(new Option(p.name,i)))
    $('part').value=part
    $('part').onchange=e=>{part=+e.target.value;index=0;voice=0;gap=null;follow=true;draw()}
    const pitch=p=>p==null?'쉼표':score.mode==='drums'?({35:'어쿠스틱 킥',36:'킥',38:'스네어',40:'전자 스네어',42:'닫힌 햇',44:'페달 햇',46:'열린 햇',43:'하이 플로어 탐',48:'하이 미들 탐',52:'차이나',53:'라이드 벨',55:'스플래시',57:'크래시 2',59:'라이드 2',41:'플로어 탐',45:'로우 탐',47:'미들 탐',50:'하이 탐',49:'크래시',51:'라이드'})[p]:'C C# D D# E F F# G G# A A# B'.split(' ')[p%12]+(Math.floor(p/12)-1)
    const position=t=>(Math.floor(t/(score.meter*beat))+1)+'마디 '+(1+t%(score.meter*beat)/beat)+'박'
    notes.forEach((n,i)=>$('events').add(new Option(position(n.t)+' · '+[n.p,...(n.extra||[])].map(pitch).join(' '),i)))
    $('events').value=index
    $('events').onchange=e=>{index=+e.target.value;voice=0;gap=null;follow=true;draw()}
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
    if(score.bassEngine==='performance'){
      const alignment=score.bassAlignment
      const result=document.createElement('p')
      const reason={sparse:'타격 근거가 부족합니다.',unstable:'곡 전체의 박 위치가 일정하지 않아 BPM과 구간별 템포를 확인해야 합니다.',weak:'일괄 보정의 근거가 약합니다.',collision:'같은 칸에 겹치는 음이 늘어납니다.'}
      if(alignment){
        result.textContent=alignment.reason==='aligned'
          ?'생성 기준 '+alignment.bpm+' BPM · 드럼 기준점 '+(alignment.shift>0?'+':'')+Math.round(alignment.shift*1000)+'ms · 베이스 격자 오차 중앙값 '+alignment.medianBeforeMs+' → '+alignment.medianAfterMs+'ms'
          :'기존 박 위치 유지 · '+reason[alignment.reason]
      }else{
        button(actions,'드럼 기준 베이스 재정렬',async()=>{
          try{
            if(JSON.stringify(source)!==JSON.stringify(score))throw Error('저장 전 수정이 있어 재정렬을 건너뛰었습니다.')
            const data=await api(url+'/bass-alignment.json')
            if(!actions.isConnected)return
            if(data.revision!==project.revision)throw Error('저장본이 변경됐습니다. 다시 열어 주세요.')
            if(data.alignment.reason!=='aligned'){result.textContent=reason[data.alignment.reason];return}
            change(()=>{
              selected.notes=data.notes
              score.bassAlignment=data.alignment
              index=Math.max(0,data.notes.findIndex(n=>n.rawIndex===event?.rawIndex))
            })
          }catch(e){result.textContent=e.message}
        })
      }
      actions.append(result)
      function splitBass(i,cuts){
        const n=notes[i],edges=[n.t,...cuts,n.t+n.d]
        const pieces=edges.slice(0,-1).map((t,j)=>{
          const part={...n,t,d:edges[j+1]-t}
          if(j){delete part.rawIndex;delete part.collisions}
          return part
        })
        notes.splice(i,1,...pieces)
      }
      if(event?.p!=null&&event.d>1){
        const label=document.createElement('label'),cut=document.createElement('input')
        cut.type='number';cut.min=1;cut.max=event.d-1
        cut.value=Math.min(event.d-1,beat-event.t%beat)
        label.append('시작 후 ',cut,'칸에서')
        actions.append(label)
        button(actions,'같은 음 연타로 분리',()=>{
          const k=Number(cut.value)
          if(Number.isInteger(k)&&k>0&&k<event.d)change(()=>splitBass(index,[event.t+k]))
          else result.textContent='음표 길이 안에서 분리할 칸을 선택하세요.'
        })
      }
      const reviewBox=document.createElement('div')
      button(actions,'쉼표·연타 검토',async()=>{
        if(JSON.stringify(source)!==JSON.stringify(score)){
          result.textContent='변경 내용을 저장한 다음 검토하세요.';return
        }
        reviewBox.textContent='분리 베이스 확인 중…'
        try{
          const data=await api(url+'/bass-review.json')
          if(!actions.isConnected)return
          if(data.revision!==project.revision)throw Error('저장본이 변경됐습니다. 다시 열어 주세요.')
          const changes=data.changes
          reviewBox.textContent='후보 '+changes.length+'개 · 소리를 듣고 반영할 항목만 선택하세요.'
          if(!changes.length)return
          const list=document.createElement('div'),checks=[]
          list.style.cssText='max-height:18rem;overflow:auto'
          for(const c of changes){
            const row=document.createElement('div'),label=document.createElement('label')
            const check=document.createElement('input'),n=notes[c.index]
            check.type='checkbox';checks.push(check)
            const action=c.kind==='split'?'연타 '+(c.cuts.length+1)+'개로 분리':
              (c.kind==='mute'?'짧게 끊고 쉼표 정리':'짧은 공백 연결')+' · '+n.d+'칸 → '+c.duration+'칸'
            label.append(check,position(n.t)+' · '+action)
            row.append(label)
            const player=$('stem-bass')
            if(player)button(row,'구간 듣기',()=>audition(player,c.time,.36,.48))
            list.append(row)
          }
          reviewBox.append(list)
          button(reviewBox,'선택한 베이스 수정 적용',()=>{
            const edits=changes.filter((_,i)=>checks[i].checked).sort((a,b)=>b.index-a.index)
            if(!edits.length)return
            change(()=>{
              for(const c of edits){
                if(c.kind==='split')splitBass(c.index,c.cuts)
                else notes[c.index].d=c.duration
                index=c.index
              }
            })
          })
        }catch(e){reviewBox.textContent=e.message}
      })
      actions.append(reviewBox)
    }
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
      auditionEvents?.abort()
      for(const a of document.querySelectorAll('audio'))a.pause()
      const shift=score.bassAlignment?.bpm===score.bpm?score.bassAlignment.shift:0
      player.currentTime=Math.max(0,(score.offset||0)+shift+tick*60/(beat*score.bpm))
      player.play()
    }
    function audition(player,seconds,lead=.09,tail=.45){
      auditionEvents?.abort()
      const controller=auditionEvents=new AbortController()
      for(const a of document.querySelectorAll('audio'))a.pause()
      const stop=()=>{if(player.currentTime>=seconds+tail)player.pause()}
      player.currentTime=Math.max(0,seconds-lead)
      player.addEventListener('timeupdate',stop,{signal:controller.signal})
      player.addEventListener('pause',()=>{if(player.paused)controller.abort()},{signal:controller.signal})
      player.play().catch(e=>{if(e.name!=='AbortError')$('notice').textContent=e.message})
    }
    if(notes.length&&['drums','guitar','bass','keysBP','keysMT'].includes(score.mode)){
      const stem=$('stem-'+score.mode)
      if(stem)button(actions,'분리음 듣기',()=>listen(stem,notes[index].t))
      button(actions,'원음 비교',()=>listen($('mix'),notes[index].t))
    }
    if(score.mode==='drums'&&score.separated&&notes.length){
      const box=document.createElement('fieldset')
      box.style.minWidth='0'
      box.innerHTML='<legend>드럼 교정</legend><p>킥·탐은 다른 3마디 이상에서 같은 박에 반복된 킥 또는 직접 지정한 기준음과 비교합니다.</p>'
      actions.append(box)
      if(score.drumCorrection){
        const restore=[]
        notes.forEach((n,i)=>{
          const c=n.autoKick
          const sounds=[n.p,...(n.extra||[])]
          if(c?.tick===n.t&&[41,45].includes(c.before)&&sounds.includes(36)&&
             !sounds.some(p=>[35,41,43,45].includes(p))){
            restore.push({...c,index:i,before:36,after:c.before,reason:'restore'})
          }
        })
        if(restore.length)button(box,'자동 교정 '+restore.length+'개 검토·복원',()=>{cymbalRate=null;review=restore;draw()})
        else box.append('킥으로 자동 교정된 타격이 없습니다.')
      }
      const low=[event.p,...(event.extra||[])].filter(p=>[35,36,41,43,45].includes(p))
      if(low.length===1&&[36,41,45].includes(low[0])){
        for(const p of [36,41,45])button(box,'이 음을 '+pitch(p)+' 기준으로',()=>{
          if(!references.has(index)&&references.size>=12)return alert('기준은 최대 12개입니다.')
          references.set(index,p);review=null;draw()
        })
      }
      for(const [i,p] of references)button(box,position(notes[i].t)+' '+pitch(p)+' 기준 해제',()=>{
        references.delete(i);review=null;draw()
      })
      const status=document.createElement('p')
      async function findCandidates(cymbals){
        if(box.dataset.busy)return
        box.dataset.busy='1';status.textContent='분리 드럼 음색 비교 중…'
        try{
          const request={revision:project.revision,score,
            kind:cymbals==='ai'?'cymbalAI':cymbals?'cymbals':'kick',references:cymbals?[]:Array.from(references,([index,pitch])=>({index,pitch}))}
          let result=await api(url+'/drum-review','POST',request)
          if(result.working){
            status.textContent='로컬 AI 분석 중 · 수 분 걸릴 수 있습니다. 완료 후 저장할 수 있습니다.'
            while(box.isConnected){
              await new Promise(resolve=>setTimeout(resolve,2500))
              if(!box.isConnected)return
              const job=await api(url+'/cymbal-status')
              if(job.working)continue
              if(!job.ready)throw Error('AI 분석 실패 · 심벌 후보 찾기를 이용하세요.')
              result=await api(url+'/drum-review','POST',request)
              break
            }
          }
          if(!box.isConnected)return
          review=result.changes;cymbalRate=result.rate
          draw()
        }catch(e){status.textContent=e.message}
        finally{delete box.dataset.busy}
      }
      button(box,'교정 후보 찾기',()=>findCandidates(false))
      box.insertAdjacentHTML('beforeend','<p>심벌 실험 · 기존 타격 위치에서 열린 햇, 크래시, 라이드를 찾습니다. 분리음을 듣고 적용할 항목을 선택하세요.</p>')
      button(box,'심벌 후보 찾기',()=>findCandidates(true))
      button(box,'심벌 AI 대조',()=>findCandidates('ai'))
      box.append(status)
      if(review){
        const restoring=review[0]?.reason==='restore'
        status.textContent=(restoring?'원래 탐으로 복원할 타격을 선택하세요.':'교정 후보 '+review.length+'개')+' · 유사도는 정답 확률이 아닙니다. 적용 후 저장하세요.'
        if(cymbalRate)status.textContent=(cymbalRate/1000)+' kHz 분리음 · 심벌 후보 '+review.length+'개 · 선택 적용 후 저장하세요.'
        if(review.length){
          const list=document.createElement('div')
          list.style.cssText='max-height:17rem;overflow:auto'
          const checks=[]
          for(const c of review){
            const row=document.createElement('div'),label=document.createElement('label')
            const check=document.createElement('input')
            check.type='checkbox';checks.push(check)
            if(cymbalRate){
              const reason={ring:'지속되는 금속성 공진',wash:'넓은 대역의 긴 잔향',decay:'고역 지속 후 감쇠',model:'AI 단독'}
              const evidence={both:' · AI 일치',sound:' · 음향 단독',conflict:' · AI 불일치 '+(c.alternatives||[]).map(pitch).join('/')}
              label.append(check,position(notes[c.index].t)+' '+(c.before==null?'동시타 추가 · ':pitch(c.before)+' → ')+pitch(c.after)+' · '+reason[c.reason]+(evidence[c.source]||''))
            }else label.append(check,position(notes[c.index].t)+' '+pitch(c.before)+' → '+pitch(c.after)+
              (c.reason==='reference'?' · 직접 지정':' · 유사도 '+c.similarity+' · 일치 '+c.support+'개'))
            row.append(label)
            if(c.source==='conflict'){
              const choose=document.createElement('select')
              choose.setAttribute('aria-label',position(notes[c.index].t)+' 적용할 심벌')
              for(const p of new Set([c.after,...c.alternatives]))if(p!==c.before)choose.add(new Option(pitch(p),p))
              choose.onchange=()=>{c.after=+choose.value;check.checked=true}
              row.append(choose)
            }
            const stem=$('stem-drums')
            if(stem){
              button(row,'타격 듣기',()=>audition(stem,c.time))
              if(c.reference!=null)button(row,'기준 듣기',()=>audition(stem,c.referenceTime))
            }
            list.append(row)
          }
          box.append(list)
          if(!review.some(c=>c.source))button(box,'전체 선택·해제',()=>{
            const all=checks.every(c=>c.checked)
            checks.forEach(c=>c.checked=!all)
          })
          button(box,restoring?'선택한 타격 복원':'선택 적용',()=>{
            const selected=review.filter((_,i)=>checks[i].checked)
            if(!selected.length)return
            change(()=>{
              for(const c of selected){
                const n=notes[c.index]
                const sounds=[n.p,...(n.extra||[])].map(p=>p===c.before?c.after:p)
                if(c.before==null)sounds.push(c.after)
                sounds.sort((a,b)=>a-b)
                n.p=sounds[0];n.extra=sounds.slice(1)
                if(!cymbalRate)delete n.autoKick
              }
              index=selected[0].index
            })
          })
        }
      }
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
    if(!event?.extra?.[voice-1])voice=0
    const name=gap?'빈 쉼표':event?pitch(voice?event.extra[voice-1]:event.p):'음표 없음'
    $('selection').textContent=name+((gap||event)?' · '+position((gap||event).t):'')
    const tools=$('tools')
    tools.replaceChildren()
    function tool(id,text,title,fn,disabled=false,active=false){
      const b=document.createElement('button')
      b.id=id;b.textContent=text;b.title=title;b.setAttribute('aria-label',title.split(' · ')[0])
      b.disabled=disabled;b.className=active?'active':''
      b.onclick=()=>{b.blur();fn()};tools.append(b)
      return b
    }
    function historyMove(from,to){
      if(from.length&&!saving){references.clear();review=null;gap=null;voice=0;to.push(score);score=from.pop();draw();canvas.update()}
    }
    const divide=()=>tools.append(document.createElement('i'))
    tool('undo','↶','실행 취소 · Ctrl+Z',()=>historyMove(undo,redo),!undo.length)
    tool('redo','↷','다시 실행 · Ctrl+Y',()=>historyMove(redo,undo),!redo.length)
    divide()
    tool('prevNote','‹','이전 음표 · ←',()=>navigate(-1))
    tool('playNote','▶','선택 위치 재생 또는 정지 · Space',play)
    tool('nextNote','›','다음 음표 · →',()=>navigate(1))
    divide()
    for(const [key,label] of [[7,'온음표'],[6,'2분음표'],[5,'4분음표'],[4,'8분음표'],[3,'16분음표'],[2,'32분음표']]){
      const d=beat*2**(key-5)
      if(d<1)continue
      const b=tool('value'+key,'',label+' · '+key,()=>length(d),false,!gap&&event?.d===d)
      b.innerHTML=noteIcon(key)
    }
    tool('dot','•','부점 · .',toggleDot,!event||!!gap,!!event&&event.d%3===0)
    tool('rest','쉼표','쉼표 전환 · 0',rest,!event||!!gap)
    divide()
    tool('lower','−','음 낮추기 · ↓',()=>transpose(-1),!!gap||event?.p==null)
    tool('raise','+','음 높이기 · ↑',()=>transpose(1),!!gap||event?.p==null)
    tool('insert','음표 삽입','음표 삽입 · N',()=>insert())
    tool('deleteEvent','삭제','이벤트 삭제 · Delete',()=>change(()=>{notes.splice(index,1);voice=0}),!!gap||!event)
    if(gap){
      for(const k of ['t','d','p'])$(k).disabled=true
      $('t').value=gap.t;$('d').value=gap.d;$('p').value=''
      $('events').selectedIndex=-1
      actions.replaceChildren()
      button(actions,'이 쉼표에 음표 넣기',()=>insert())
    }
    const notice=document.createElement('span');notice.id='notice';notice.setAttribute('role','status')
    window.scoreDirty=JSON.stringify(source)!==JSON.stringify(score)
    notice.textContent=window.scoreDirty?'저장 전 변경 사항':'저장됨'
    tools.append(notice)
    tool('saveScore','저장','저장 · Ctrl+S',async()=>{
      if(saving)return
      saving=true
      $('saveScore').disabled=true
      notice.textContent='저장 중…'
      try{
        const result=await api(url,'PATCH',{revision:project.revision,score})
        if(!notice.isConnected)return
        project.revision=result.revision
        $('title').textContent=project.title+' · v'+result.revision
        Object.assign(source,structuredClone(score))
        window.scoreDirty=false
        canvas.saved()
        refresh(url,result.revision,score.mode)
        $('notice').textContent='저장 완료'
      }catch(e){notice.textContent=e.message}
      finally{saving=false;if(notice.isConnected)$('saveScore').disabled=false}
    })
    side.scrollTop=oldScroll
    canvas.select(part,index,gap,follow);follow=false
  }
  draw()
}
