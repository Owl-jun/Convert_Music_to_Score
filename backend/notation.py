from html import escape
from threading import Lock
import subprocess
from pathlib import Path
import verovio
from .sheets import DRUMS

lock=Lock()

def musicxml(s):
    bar=s['meter']*4
    parts=[(i,p) for i,p in enumerate(s['parts']) if p['visible']]
    if not parts:
        raise ValueError('파트를 선택하세요')
    length=max((n['t']+n['d'] for _,p in parts for n in p['notes']),default=1)
    mode=s.get('mode')
    lyrics=mode=='lead' and any(n.get('lyric') for _,p in parts for n in p['notes'])
    per_line=2 if lyrics or mode in ('guitar','drums') else 4
    key=s.get('keyEstimate') if mode!='drums' else None
    fifths=key['fifths'] if key else 0
    signature=f'<key><fifths>{fifths}</fifths></key>' if key else ''
    length=max(length,s.get('length',1))
    marks={}
    previous=None
    for c in s.get('chords',[]):
        if c['label']!=previous or c['t']%bar==0:
            marks[c['t']]=c['label']
        previous=c['label']
    xml='<score-partwise version="4.0"><part-list>'
    piano=mode=='piano' and len(parts)==2
    if piano: xml+='<part-group type="start" number="1"><group-symbol>brace</group-symbol><group-barline>yes</group-barline></part-group>'
    for i,p in parts:
        xml+=f'<score-part id="P{i}"><part-name>{escape(p["name"])}</part-name></score-part>'
    if piano: xml+='<part-group type="stop" number="1"/>'
    xml+='</part-list>'
    for i,p in parts:
        xml+=f'<part id="P{i}">'
        cursor=0
        short={n['t']:n['d'] for n in p['notes'] if n['d'] in (1,2) and n['p'] is not None
               and n['t']%n['d']==0}
        ends={t+d:d for t,d in short.items()}
        for n in sorted(p['notes'],key=lambda n:n['t'])+[dict(t=((length+bar-1)//bar)*bar,d=0,p=None)]:
            if n['t']<cursor:
                raise ValueError('같은 파트에 겹치는 음표가 있습니다')
            for end,m in ((n['t'],None),(n['t']+n['d'],n['p'])):
                initial=cursor
                while cursor<end:
                    if cursor%bar==0:
                        xml+=f'<measure number="{cursor//bar+1}">'
                        if mode and cursor and cursor%(bar*per_line)==0:
                            rows=4 if mode=='piano' else (8 if lyrics else 7)
                            xml+='<print new-page="yes"/>' if cursor%(bar*per_line*rows)==0 else '<print new-system="yes"/>'
                    if not cursor:
                        bass=mode=='bass' or (mode=='piano' and i==1) or (not mode and i==0)
                        sign,line=('F',4) if bass else ('G',2)
                        if mode=='drums': sign,line='percussion',3
                        clefxml=f'<sign>{sign}</sign><line>{line}</line>'
                        if mode in ('bass','guitar'): clefxml+='<clef-octave-change>-1</clef-octave-change>'
                        xml+=f'<attributes><divisions>4</divisions>{signature}<time><beats>{bar//4}</beats><beat-type>4</beat-type></time><clef>{clefxml}</clef></attributes>'
                    if i==parts[0][0] and cursor in marks:
                        xml+=f'<direction placement="above"><direction-type><words font-weight="bold" font-size="14">{escape(marks[cursor])}</words></direction-type></direction>'
                    limit=min(end-cursor,bar-cursor%bar)
                    if marks:
                        limit=next((j for j in range(1,limit) if cursor+j in marks),limit)
                    d=next(v for v in [16,8,4,2,1] if v<=limit and cursor%bar%v==0)
                    if mode and m is not None and cursor%4==0 and limit in (6,12): d=limit
                    if mode and m is None and cursor%bar==0 and limit==bar:
                        xml+=f'<note><rest measure="yes"/><duration>{bar}</duration></note></measure>'
                        cursor+=bar
                        continue
                    body='<rest/>'
                    ties=[]
                    if m is not None:
                        if cursor>initial: ties.append('stop')
                        if cursor+d<end: ties.append('start')
                    kind={16:'whole',12:'half',8:'half',6:'quarter',4:'quarter',2:'eighth',1:'16th'}[d]
                    beam=''
                    if mode and cursor in short and m is not None and short[cursor]==d:
                        left=ends.get(cursor) if cursor%4 else None
                        right=short.get(cursor+d) if (cursor+d)%4 else None
                        if left or right:
                            label='continue' if left and right else ('end' if left else 'begin')
                            beam=f'<beam number="1">{label}</beam>'
                            if d==1:
                                label=('continue' if left==right==1 else 'begin' if right==1 else
                                       'end' if left==1 else 'forward hook' if right else 'backward hook')
                                beam+=f'<beam number="2">{label}</beam>'
                    for k,pitch in enumerate([m]+(n.get('extra',[]) if m is not None else [])):
                        if pitch is not None:
                            if mode=='drums':
                                step,octave=DRUMS[pitch]
                                body=f'<unpitched><display-step>{step}</display-step><display-octave>{octave}</display-octave></unpitched>'
                            else:
                                step=('CDDEEFGGAABB' if fifths<0 else 'CCDDEFFGGAAB')[pitch%12]
                                alt=(-1 if fifths<0 else 1)*int(pitch%12 in (1,3,6,8,10))
                                if fifths==-6 and pitch%12==11: step,alt='C',-1
                                octave=pitch//12-1+int(step=='C' and alt==-1)
                                body=f'<pitch><step>{step}</step><alter>{alt}</alter><octave>{octave}</octave></pitch>'
                        xml+='<note>'+('<chord/>' if k else '')+f'{body}<duration>{d}</duration>'
                        xml+=''.join(f'<tie type="{t}"/>' for t in ties)+f'<type>{kind}</type>'
                        if d in (6,12): xml+='<dot/>'
                        if mode=='drums' and pitch in (42,49): xml+='<notehead>x</notehead>'
                        if not k: xml+=beam
                        if ties:
                            xml+='<notations>'+''.join(f'<tied type="{t}"/>' for t in ties)+'</notations>'
                        if mode=='lead' and not k and pitch is not None and cursor==initial and n.get('lyric'):
                            xml+='<lyric number="1"><syllabic>single</syllabic><text>'+escape(n['lyric'])+'</text></lyric>'
                        xml+='</note>'
                    cursor+=d
                    if cursor%bar==0: xml+='</measure>'
        xml+='</part>'
    return xml+'</score-partwise>'

def render(s,title,preview=False):
    if s.get('mode')=='piano' and s.get('provenance','arrangement')=='arrangement':
        title='Piano arrangement / '+title
    if s.get('mode')=='guitar' and s.get('guitarDetected'):
        title='Combined guitar / '+title
    with lock:
        verovio.setDefaultResourcePath(str(Path(verovio.__file__).parent/"data"))
        tk=verovio.toolkit()
        if s.get('mode')=='lead' and Path('C:/Windows/Fonts/malgun.ttf').exists():
            family=tk.registerTextFontFile('C:/Windows/Fonts/malgun.ttf')
            if family: tk.setOptions(dict(fontText=family,lyricSize=4.2))
        xml=musicxml(s)
        if s.get('mode'): tk.setOptions(dict(breaks='encoded' if '<print ' in xml else 'auto',spacingSystem=7,mnumInterval=1))
        tk.setOptions(dict(pageWidth=2100,pageHeight=2970,pageMarginTop=180,header='none',footer='none',scale=40))
        if not tk.loadData(xml):
            raise ValueError('MusicXML 오류')

        html="""<!doctype html><meta charset=utf-8><style>@page{size:A4;margin:0}body{margin:0}
        section{position:relative;break-after:page}svg{display:block;width:210mm;height:296mm}
        .syl text{font-family:"Malgun Gothic","Noto Sans CJK KR",sans-serif}
        header{position:absolute;top:7mm;left:10mm;right:10mm;font:14px sans-serif;display:flex;justify-content:space-between}</style>"""
        for i in range(1,tk.getPageCount()+1):
            html+=f"<section><header><b>{escape(title[:30])}</b><span>{s['bpm']} BPM / {i}</span></header>{tk.renderToSVG(i)}</section>"
    if preview: return html
    script=Path(__file__).resolve().parents[1]/'scripts/print.mjs'
    return subprocess.run(['node',str(script)],input=html.encode(),stdout=subprocess.PIPE,check=True,timeout=90).stdout


