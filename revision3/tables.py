"""Print the tables from verified comparisons. Keep diagnostics separate from real scores."""
import sys
from pathlib import Path
from .report import read
from quality.fixtures import PARTS


def f(value):
    return '—' if value is None else f'{value:.3f}'


def tables(report, old):
    engines = ['E1','E2','SW6','E4']
    results = {k:read(report/(k+'.json')) for k in engines}
    prior = {k:read(old/(k+'.json')) for k in ('E1','E2','E4')}
    for engine, r in results.items():
        if r['kind']!='synthetic':
            raise ValueError('synthetic table only')
        if engine in prior:
            def signature(report):
                return [(c['id'],c['hashes'],c['raw'],c['grid32']) for c in report['cases']]
            if signature(r)!=signature(prior[engine]):
                raise ValueError('rerun metrics changed: '+engine)
    print('# Revision 3 합성 진단 실측')
    print('\n[검증 조건과 명령](revision3.md) · 실곡 BLOCKED · 합성 믹스 후보 FAIL')
    print('\n## 합성 홀드아웃 4구간')
    print('\n|엔진|파트|정답|검출|시작 F1|종료 포함 F1|오귀속|미검출|FP|FN|기존 격자 F1|새 격자 F1|')
    print('|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|')
    for k,r in results.items():
        for part in PARTS:
            key = 'held-out/'+part+'/all'
            stats = r['groups'][key]
            raw = stats['raw']
            a = raw['onset']
            previous = prior[k]['groups'][key]['grid16']['onset']['f1'] if k in ('E1','E2') else None
            print('',k,part,a['reference'],a['predicted'],f(a['f1']),f(raw['offset']['f1']),
                  raw['wrong'],raw['missing'],a['fp'],a['fn'],f(previous),f(stats['grid32']['onset']['f1']),'',sep='|')
    print('\n동일 음높이와 시작 ±50 ms로 구간 안에서만 일대일 매칭한 뒤 건수를 합산했다. 종료 포함 기준은 최대(50 ms, 정답 길이의 20%)다. 오귀속은 상대 악기 검출과 매칭된 누락이며 미검출은 어느 쪽에도 없던 음이다. 둘의 합이 FN이다. 기존 격자는 R2의 16분음표 투영, 새 격자는 32분음표 투영이다. 사람의 수정 횟수는 전 조건 미측정이다.')
    print('\n## 음색별 원시 시작 F1')
    print('\n|구분|악기|음색|E1|E2|SW6|E4|')
    print('|---|---|---|---:|---:|---:|---:|')
    for key in results['E1']['groups']:
        print('',*key.split('/'),*(f(r['groups'][key]['raw']['onset']['f1']) for r in results.values()),'',sep='|')
    print('\n음색은 입력 구간의 합성 조건이다. 모델이 음색까지 맞혔다는 의미는 없다. all에는 해당 악기가 없는 구간에서 생긴 FP도 포함한다.')
    print('\n## 10구간 비용')
    print('\n|엔진|총 초|처리 초 / 음원 초|프로세스 최대 MiB|')
    print('|---|---:|---:|---:|')
    for k,r in results.items():
        print(f"|{k}|{r['elapsed']:.2f}|{r['elapsed']/150:.2f}|{r['peakBytes']/2**20:.1f}|")


if __name__=='__main__':
    tables(*map(Path,sys.argv[1:]))

