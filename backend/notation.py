from html import escape
from threading import Lock
import subprocess, os, shutil, tempfile, re
import xml.etree.ElementTree as ET
from pathlib import Path
import verovio
from .sheets import KIT as DRUMS

lock=Lock()

def balanced_page_breaks(system_count, max_rows):
    """Evenly spread systems across the minimum readable page count."""
    if system_count <= 0:
        return set()
    pages=(system_count+max_rows-1)//max_rows
    base,extra=divmod(system_count,pages)
    return {i*base+min(i,extra) for i in range(1,pages)}

def musicxml(s,max_rows=None,interactive=False):
    beat=s.get('divisions',4)
    bar=s['meter']*beat
    types={beat*4:'whole',beat*2:'half',beat:'quarter',beat//2:'eighth',beat//4:'16th'}
    if beat==8: types[1]='32nd'
    dotted={beat*3:'half',beat*3//2:'quarter',beat*3//4:'eighth'}
    if beat==8: dotted[3]='16th'
    parts=[(i,p) for i,p in enumerate(s['parts']) if p['visible']]
    if not parts:
        raise ValueError('파트를 선택하세요')
    length=max((n['t']+n['d'] for _,p in parts for n in p['notes']),default=1)
    mode=s.get('mode')
    lyrics=mode=='lead' and any(n.get('lyric') for _,p in parts for n in p['notes'])
    per_line=4
    key=s.get('keyEstimate') if mode!='drums' else None
    fifths=key['fifths'] if key else 0
    signature=f'<key><fifths>{fifths}</fifths></key>' if key else ''
    length=max(length,s.get('length',1))
    system_ticks=bar*per_line
    rows=max_rows or (6 if mode=='piano' and len(parts)==2 else 8)
    page_breaks=balanced_page_breaks((length+system_ticks-1)//system_ticks,rows)
    marks={}
    previous=None
    for c in s.get('chords',[]):
        if c['label']!=previous or c['t']%bar==0:
            marks[c['t']]=c['label']
        previous=c['label']
    def duration(cursor,end,sounding=True):
        limit=min(end-cursor,bar-cursor%bar)
        if marks:
            limit=next((j for j in range(1,limit) if cursor+j in marks),limit)
        within=cursor%beat
        # A single syncopated eighth can span a weak beat inside a pair.
        # Keep the middle of 4/4, barlines, rests and longer syncopations clear.
        if (mode=='bass' and sounding and bar in (8,16) and cursor%8==3
                and end-cursor==limit==2):
            return 2
        # Expose beat boundaries for syncopations. Use one dotted
        # value for a complete subdivision instead of short ties.
        if within: limit=min(limit,beat-within)
        d=next(v for v in types if v<=limit and cursor%bar%v==0)
        if mode and limit in dotted and (not within or limit==beat-within):
            d=limit
        return d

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
        # Beam the actual printed fragments, including both sides of a tie.
        short={}
        for note in p['notes']:
            if note['p'] is None: continue
            pos=note['t']
            finish=pos+note['d']
            while pos<finish:
                span=duration(pos,finish)
                if span<beat and pos%beat+span<=beat: short[pos]=span
                pos+=span
        ends={t+d:d for t,d in short.items()}
        indexed=sorted(enumerate(p['notes']),key=lambda item:item[1]['t'])
        for index,n in indexed+[(-1,dict(t=((length+bar-1)//bar)*bar,d=0,p=None))]:
            if n['t']<cursor:
                raise ValueError('같은 파트에 겹치는 음표가 있습니다')
            for end,m in ((n['t'],None),(n['t']+n['d'],n['p'])):
                initial=cursor
                while cursor<end:
                    if cursor%bar==0:
                        xml+=f'<measure number="{cursor//bar+1}">'
                        if mode and cursor and cursor%system_ticks==0:
                            xml+='<print new-page="yes"/>' if cursor//system_ticks in page_breaks else '<print new-system="yes"/>'
                    if not cursor:
                        bass=mode=='bass' or (mode=='piano' and i==1) or (not mode and i==0)
                        sign,line=('F',4) if bass else ('G',2)
                        if mode=='drums': sign,line='percussion',3
                        clefxml=f'<sign>{sign}</sign><line>{line}</line>'
                        if mode in ('bass','guitar'): clefxml+='<clef-octave-change>-1</clef-octave-change>'
                        xml+=f'<attributes><divisions>{beat}</divisions>{signature}<time><beats>{bar//beat}</beats><beat-type>4</beat-type></time><clef>{clefxml}</clef></attributes>'
                    if i==parts[0][0] and cursor in marks:
                        xml+=f'<direction placement="above"><direction-type><words font-weight="bold" font-size="14">{escape(marks[cursor])}</words></direction-type></direction>'
                    within=cursor%beat
                    d=duration(cursor,end,m is not None)
                    target=f'event-{i}-{index}' if initial==n['t'] and end>initial else f'gap-{i}-{cursor}'
                    if mode and m is None and cursor%bar==0 and end-cursor>=bar and not any(cursor+j in marks for j in range(1,bar)):
                        ref=f' id="{target}-{cursor}-0-{bar}"' if interactive else ''
                        xml+=f'<note{ref}><rest measure="yes"/><duration>{bar}</duration></note></measure>'
                        cursor+=bar
                        continue
                    body='<rest/>'
                    ties=[]
                    if m is not None:
                        if cursor>initial: ties.append('stop')
                        if cursor+d<end: ties.append('start')
                    kind=types.get(d) or dotted[d]
                    beam=''
                    if mode and cursor in short and m is not None and short[cursor]==d:
                        left=ends.get(cursor) if within else None
                        right=short.get(cursor+d) if (cursor+d)%beat else None
                        if left or right:
                            for level in range(1,4):
                                bound=beat/(2**(level-1))
                                if d>=bound: break
                                prev=left and left<bound
                                after=right and right<bound
                                label=('continue' if prev and after else 'begin' if after else
                                       'end' if prev else 'forward hook' if right else 'backward hook')
                                beam+=f'<beam number="{level}">{label}</beam>'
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
                        ref=f' id="{target}-{cursor}-{k}-{d}"' if interactive else ''
                        xml+=f'<note{ref}>'+('<chord/>' if k else '')+f'{body}<duration>{d}</duration>'
                        xml+=''.join(f'<tie type="{t}"/>' for t in ties)+f'<type>{kind}</type>'
                        if d in dotted: xml+='<dot/>'
                        if mode=='drums' and pitch in (42,44,49,51,52,53,55,57,59): xml+='<notehead>x</notehead>'
                        if mode=='drums' and pitch==46: xml+='<notehead>circle-x</notehead>'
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

def staff_lines_fit(svg):
    """Check engraved staff positions against the 297-mm A4 page."""
    root=ET.fromstring(svg)
    for n in root.iter():
        if 'staff' not in n.get('class','').split():
            continue
        for p in n:
            m=re.match(r'M[-\d.]+ ([-\d.]+) L',p.get('d',''))
            if m and float(m[1])>26900: # 29700 - 1800 top - 1000 bottom
                return False
    return True


def render(s,title,preview=False):
    if s.get('mode')=='drums' and s.get('experimental'):
        title='Experimental drums / '+title
    if s.get('mode') in ('keysBP','keysMT'):
        title='Experimental '+('BP' if s['mode']=='keysBP' else 'YourMT3+')+' / '+s.get('source','')+' / '+title
    if s.get('mode')=='bass':
        title=('Bass review / ' if s.get('bassEngine')=='performance' else 'Bass FFT / ')+title
    if s.get('mode')=='piano':
        title='Piano arrangement / '+title
    if s.get('mode')=='guitar' and s.get('guitarDetected'):
        title='Combined guitar / '+title
    with lock:
        verovio.setDefaultResourcePath(str(Path(verovio.__file__).parent/"data"))
        tk=verovio.toolkit()
        if s.get('mode')=='lead' and Path('C:/Windows/Fonts/malgun.ttf').exists():
            family=tk.registerTextFontFile('C:/Windows/Fonts/malgun.ttf')
            if family: tk.setOptions(dict(fontText=family,lyricSize=3.2))
        max_rows=6 if s.get('mode')=='piano' and sum(bool(p.get('visible')) for p in s['parts'])==2 else 8
        xml=musicxml(s,max_rows,interactive=preview)
        if s.get('mode'): tk.setOptions(dict(breaks='encoded' if '<print ' in xml else 'auto',spacingSystem=7,mnumInterval=1))
        tk.setOptions(dict(pageWidth=2100,pageHeight=2970,pageMarginTop=180,pageMarginBottom=100,header='none',footer='none',scale=40,justifyVertically=bool(s.get('mode')),justificationMaxVertical=.85))
        if not tk.loadData(xml):
            raise ValueError('MusicXML 오류')

        pages=[tk.renderToSVG(i) for i in range(1,tk.getPageCount()+1)]
        while s.get('mode') and max_rows>1 and not all(staff_lines_fit(svg) for svg in pages):
            max_rows-=1
            if not tk.loadData(musicxml(s,max_rows,interactive=preview)):
                raise ValueError('MusicXML layout failed')
            pages=[tk.renderToSVG(i) for i in range(1,tk.getPageCount()+1)]
        html="""<!doctype html><meta charset=utf-8><style>@page{size:A4;margin:0}body{margin:0}
        section{position:relative;break-after:page}svg{display:block;width:210mm;height:296mm}
        .syl text{font-family:"Malgun Gothic","Noto Sans CJK KR",sans-serif}
        header{position:absolute;top:7mm;left:10mm;right:10mm;font:14px sans-serif;display:flex;justify-content:space-between}</style>"""
        for i,svg in enumerate(pages,1):
            html+=f"<section><header><b>{escape(title[:30])}</b><span>{s['bpm']} BPM / {i}</span></header>{svg}</section>"
    if preview: return html
    script=Path(__file__).resolve().parents[1]/'scripts/print.mjs'
    edge=edge_path()
    if not edge:
        data=subprocess.run(['node',str(script)],input=html.encode(),capture_output=True,check=True,timeout=90).stdout
    else:
        with tempfile.TemporaryDirectory(dir=script.parents[1]/'data',ignore_cleanup_errors=True) as folder:
            src=Path(folder)/'score.html'
            out=src.with_suffix('.pdf')
            src.write_text(html,encoding='utf8')
            subprocess.run([str(edge),'--headless=new','--no-default-browser-check','--disable-background-networking','--no-first-run',
                            '--no-pdf-header-footer','--user-data-dir='+str(src.parent/'profile'),
                            '--print-to-pdf='+str(out),src.as_uri()],capture_output=True,timeout=90,
                            check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            import time
            for _ in range(100):
                try:
                    data=out.read_bytes()
                    if b'%%EOF' in data[-64:]: break
                except (FileNotFoundError,PermissionError):
                    pass  # Edge can hold an exclusive handle during the last write.
                time.sleep(.1)
            else:
                raise TimeoutError('Edge did not finish writing the PDF')
            # Edge helper processes may briefly retain profile locks on Windows.
            for _ in range(15):
                try:
                    shutil.rmtree(src.parent/'profile')
                    break
                except FileNotFoundError:
                    break
                except OSError:
                    # Edge can still hold a file or recreate a temp subdirectory (WinError 145).
                    # A transient cleanup failure must not invalidate an already generated PDF.
                    time.sleep(.1)
    if not data.startswith(b'%PDF-') or b'%%EOF' not in data[-64:]: raise ValueError('Invalid PDF')
    return data


def edge_path():
    for key in ('ProgramFiles(x86)','ProgramFiles','LOCALAPPDATA'):
        if os.environ.get(key):
            path=Path(os.environ[key])/'Microsoft/Edge/Application/msedge.exe'
            if path.is_file(): return path


