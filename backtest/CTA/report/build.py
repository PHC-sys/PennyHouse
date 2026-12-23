# -*- coding: utf-8 -*-
"""data.json → 덱·북·재생 화면 HTML. PDF 변환은 pdf.js.
글꼴: CTA_FONT=/경로/PretendardVariable.woff2 (없으면 시스템 글꼴)"""
import json
import math
import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get('CTA_OUT', HERE)
D = json.load(open(os.path.join(HERE, 'data.json')))
M, H, V = D['M'], D['H'], D['var']
S, O, P = M['spot_perp'], M['spot_only'], M['perp']
F = os.environ.get('CTA_FONT', '')
FACE = f"@font-face{{font-family:PH;src:url('file://{F}') format('woff2');font-weight:100 900}}" if F else ''
FONT = 'PH,"Apple SD Gothic Neo","Malgun Gothic","Noto Sans KR",sans-serif'
f = pd.DataFrame({k: D[k] for k in ('px', 'rs', 'rp', 'fu', 'hs', 'hp', 'tg', 'sig', 'vol', 'ret', 'price', 'fund', 'costd', 'so', 'pp')},
                 index=pd.to_datetime(D['days'])).astype(float)
f['w'] = f.hs + f.hp
f['drift'] = ((f.hs * (1 + f.rs) + f.hp * (1 + f.rp)) / (1 + f.ret)).shift(1)
f['trade'] = np.where(f.costd > 0, f.w - f.drift, 0.0)
for a, b in (('ptg', 'tg'), ('psig', 'sig'), ('pvol', 'vol'), ('ppx', 'px')):
    f[a] = f[b].shift(1)
f['ptg'] = f.ptg.clip(upper=1)
for n in (20, 60, 120):
    f[f's{n}'] = np.sign(f.px / f.px.shift(n) - 1).shift(1)
A = f.loc[D['start']:].copy()
for k, r in (('eq', 'ret'), ('eqo', 'so'), ('eqp', 'pp'), ('eqb', 'rs')):
    A[k] = (1 + A[r]).cumprod()
HL0 = pd.Timestamp(D['hl0'])


def pc(v, n=1):
    s = f'{abs(v)*100:,.{n}f}'
    return ('' if float(s.replace(',', '')) == 0 else '−' if v < 0 else '+') + s + '%'


def sg(v, n=2):
    return f'{v:.{n}f}'.replace('-', '−')


def path(x, y):
    return 'M' + 'L'.join(f'{a:.1f},{b:.1f}' for a, b in zip(x, y))


def chart(df, series, ticks, w=1120, h=260, shade=None, vline=None, right=150, note=None):
    """로그 축 누적 배율. series=[(열, 이름, 색, 굵기, 점선)]"""
    L, T, B = 56, 14, 26
    lo = min(df[s[0]].min() for s in series); hi = max(df[s[0]].max() for s in series)
    lo, hi = min(lo, ticks[0]), max(hi, ticks[-1])
    t0, t1 = df.index[0].value, df.index[-1].value
    X = lambda t: L + (pd.Timestamp(t).value - t0) / (t1 - t0) * (w - L - right)
    Y = lambda v: T + (math.log(hi) - math.log(v)) / (math.log(hi) - math.log(lo)) * (h - T - B)
    o = [f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}">']
    if shade:
        o.append(f'<rect x="{X(shade[0]):.1f}" y="{T}" width="{X(shade[1])-X(shade[0]):.1f}" height="{h-T-B}" fill="#f4f4f6"/>'
                 f'<text x="{(X(shade[0])+X(shade[1]))/2:.0f}" y="{T+30}" text-anchor="middle">{shade[2]}</text>')
    for t in ticks:
        o.append(f'<line x1="{L}" x2="{w-right}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="#e4e4e7"/><text x="{L-8}" y="{Y(t)+4:.1f}" text-anchor="end">{t:g}×</text>')
    for y in range(df.index[0].year, df.index[-1].year + 1):
        d = pd.Timestamp(f'{y}-01-01')
        if d >= df.index[0]:
            o.append(f'<text x="{X(d):.0f}" y="{h-6}" text-anchor="middle">{y}</text>')
    if vline:
        o.append(f'<line x1="{X(vline[0]):.1f}" x2="{X(vline[0]):.1f}" y1="{T}" y2="{h-B}" stroke="#8e8e93" stroke-dasharray="2 3"/>'
                 f'<text x="{X(vline[0])+6:.0f}" y="{h-B-8}">{vline[1]}</text>')
    x = [X(t) for t in df.index]
    lab = []
    for c, name, col, lw, dash in series:
        y = [Y(v) for v in df[c]]
        o.append(f'<path d="{path(x, y)}" fill="none" stroke="{col}" stroke-width="{lw}"{" stroke-dasharray=" + chr(34) + "4 3" + chr(34) if dash else ""} stroke-linejoin="round"/>')
        lab.append([y[-1], y[-1], f'{name} {df[c].iloc[-1]:.2f}×', col])
    lab.sort()
    for i in range(1, len(lab)):
        lab[i][0] = max(lab[i][0], lab[i-1][0] + 16)
    over = lab[-1][0] - (h - B)
    if over > 0:
        lab[-1][0] -= over
        for i in range(len(lab) - 2, -1, -1):
            lab[i][0] = min(lab[i][0], lab[i+1][0] - 16)
    for y, y0, t, col in lab:
        o.append(f'<circle cx="{x[-1]:.1f}" cy="{y0:.1f}" r="3" fill="{col}"/><text x="{x[-1]+9:.1f}" y="{y+4:.1f}" class="lb" fill="{"#191919" if col=="#191919" else "#6e6e73"}">{t}</text>')
    return ''.join(o) + '</svg>'


def table(head, rows, cls='', w=None):
    col = ''.join(f'<col style="width:{x}">' for x in w) if w else ''
    return (f'<table class="{cls}"><colgroup>{col}</colgroup><tr>' + ''.join(f'<th>{x}</th>' for x in head) + '</tr>'
            + ''.join('<tr>' + ''.join(f'<td>{x}</td>' for x in r) + '</tr>' for r in rows) + '</table>')


def stats(items):
    return '<div class="st">' + ''.join(f'<div><b>{a}</b><i>{b}</i><s>{c}</s></div>' for a, b, c in items) + '</div>'


# ───────────────────────── 덱 ─────────────────────────
def deck():
    f_, h_, y_, n_ = S['full'], S['hl'], S['hyp'], S['hl_nov']
    pg = []

    def add(eye, title, body, note=''):
        pg.append(f'<section><div class="eye"><span>{eye}</span><span>{len(pg)}</span></div><h1>{title}</h1>{body}'
                  + (f'<p class="nt">주: {note}</p>' if note else '') + '<footer>PennyHouse · 내부 자료</footer></section>')
    pg.append(f'''<section class="cover"><p class="c0">PennyHouse · 2026년 12월</p><h1>비트코인 추세추종 전략</h1><h2>현물 롱 · 선물 숏 · 매일 1회 판단</h2>
<p class="c1">백테스트 결과. 보관 구간 검증은 아직 없음</p><p class="c2">가상 구간 2018.01–2023.05.10 · Hyperliquid 구간 2023.05.11–2026.12.21</p></section>''')
    SH = (D['start'], '2023-05-10', '가상 구간 · 선물 펀딩 실데이터 없음')
    main_ser = [('eqb', 'BTC 보유', '#c4c4c9', 1.4, 0), ('eq', '전략', '#191919', 2.2, 0)]
    src = '자료: PennyHouse 백테스트. 수수료·슬리피지·펀딩 차감 후.'
    add('Summary', '요약', stats([
        (sg(h_['sharpe']), 'HL 구간 샤프', f"2023.05–2026.12 · 합격선 0.70"),
        (sg(f_['sharpe']), '전체 샤프', '2018–2026 · 가상 구간 포함'),
        (pc(h_['cum'], 0), 'HL 구간 누적 수익', f"BTC 보유 {pc(H['hl']['cum'],0)}"),
        (pc(f_['mdd']), '최대 낙폭', f"BTC 보유 {pc(H['full']['mdd'])}")])
        + chart(A, main_ser, [.25, .5, 1, 2, 4, 8], h=250, shade=SH)
        + '''<ul class="two"><li>BTC 한 종목. 오르는 추세면 현물 매수, 내리는 추세면 무기한 선물 숏</li><li>연 변동성 20% 목표로 크기 조절. 평균 노출은 자본의 약 1/4</li>
<li>사전 합격선은 통과. 단 95% 신뢰구간이 0을 포함해 통계적 확증은 아님</li><li>향후: 페이퍼 운용 후 소액 실운용</li></ul>''',
        f'로그 축, 기초 = 1. {src}')
    add('Strategy', '전략 개요', '<div class="g2"><div>' + table(
        ['추세 점수', '시간 비중', '평균 포지션', 'BTC 연 수익', '전략 기여(연)'],
        [[{3: '<b>+3</b> 모두 상승', 1: '<b>+1</b> 2대 1 상승', -1: '<b>−1</b> 2대 1 하락', -3: '<b>−3</b> 모두 하락'}[s['score']], f"{s['share']*100:.0f}%", pc(s['w'], 0), pc(s['btc'], 0), f"<b>{pc(s['contrib'])}</b>"] for s in D['states']], 'num')
        + '<p class="nt">주: 2018–2026 전체. BTC 연 수익은 해당 점수인 날의 일평균 × 365. 기여는 일평균 합(비복리).</p></div><ul>'
        '<li>점수 = 20·60·120일 전보다 올랐으면 +1, 내렸으면 −1의 합</li>'
        f"<li>수익의 대부분은 세 신호가 모두 일치한 날(시간의 {(D['states'][0]['share']+D['states'][3]['share'])*100:.0f}%)에서 발생</li>"
        f"<li>신호가 엇갈린 날의 기여는 거의 0. 포지션을 1/3로 줄여 버티는 구간</li>"
        f"<li>월간 승률 {f_['win']}/{f_['months']} ({f_['win']/f_['months']*100:.0f}%). 자주 조금 잃고 가끔 크게 버는 구조</li></ul></div>")
    add('Process', '운용 절차 (매일 UTC 0시 = 한국 오전 9시)', table(['', '단계', '내용'], [
        ['1', '<b>가격</b>', 'BTC 일봉 종가 확정'],
        ['2', '<b>추세</b>', '20일, 60일, 120일 전 종가와 비교해 각각 +1 또는 −1, 평균'],
        ['3', '<b>변동성</b>', '최근 60일 일간 수익률 표준편차 × √365'],
        ['4', '<b>목표 비중</b>', '추세 평균 × 20% ÷ 변동성. 현물 롱은 자본의 100%까지(무차입), 숏은 200%까지'],
        ['5', '<b>매매 판단</b>', '보유 비중이 목표에서 20% 넘게 벗어나거나 방향이 바뀔 때만 매매'],
        ['6', '<b>체결</b>', '플러스면 현물(UBTC) 매수, 마이너스면 BTC 무기한 선물 숏. 방향 전환 시 양쪽 모두 매매'],
        ['7', '<b>기록</b>', '비중, 체결가, 펀딩, 비용 기록. 사람이 판단을 바꾸지 않음']], '', ['4%', '15%', '81%']),
        '비용 가정(편도): 현물 12bp(수수료 7 + 슬리피지 5), 선물 7.5bp(4.5 + 3). 종가에 바로 체결된다고 가정.')
    # 크기 그래프
    W, HH, L, T, B = 500, 330, 50, 34, 40
    X = lambda v: L + (v - .2) / 1.0 * (W - L - 70); Y = lambda q: T + (1 - q) * (HH - T - B)
    g = [f'<svg viewBox="0 0 {W} {HH}" width="{W}" height="{HH}"><text x="0" y="14" class="hd">변동성별 목표 포지션 크기</text>']
    for q in (0, .25, .5, .75, 1):
        g.append(f'<line x1="{L}" x2="{W-70}" y1="{Y(q)}" y2="{Y(q)}" stroke="#e4e4e7"/><text x="{L-8}" y="{Y(q)+4}" text-anchor="end">{q*100:.0f}%</text>')
    for v in (.2, .4, .6, .8, 1, 1.2):
        g.append(f'<text x="{X(v)}" y="{HH-18}" text-anchor="middle">{v*100:.0f}%</text>')
    vs = np.linspace(.2, 1.2, 60)
    for k, t, dash in ((1, '±3점', ''), (1/3, '±1점', '4 3')):
        g.append(f'<path d="{path([X(v) for v in vs], [Y(k*.2/v) for v in vs])}" fill="none" stroke="#191919" stroke-width="2.2" stroke-dasharray="{dash}"/><text x="{X(1.2)+8}" y="{Y(k*.2/1.2)+4}" class="lb" fill="#191919">{t}</text>')
    cv = A.vol.iloc[-1]
    g.append(f'<text x="{(L+W-70)/2}" y="{HH-2}" text-anchor="middle">BTC 60일 연 변동성 (2026.12.21 현재 {cv*100:.0f}%)</text></svg>')
    add('Model', '신호와 크기', '<div class="g2"><div>' + table(['항목', '설정'], [
        ['신호 기간', '20 / 60 / 120일, 같은 비중'], ['신호 값', '−1, −1/3, +1/3, +1 (네 단계)'], ['변동성 기간', '60일'], ['변동성 목표', '연 20%'],
        ['매매 밴드', '목표 비중의 20%'], ['최적화', '없음. 결과를 보기 전에 한 번 정하고 유지'],
        ['보유 상한', f'롱 100%, 숏 200% (실제 최대 롱 {A.w.max()*100:.0f}%, 숏 {-A.w.min()*100:.0f}%)']], '', ['28%', '72%']) + '</div>' + ''.join(g) + '</div>',
        '변동성이 두 배가 되면 포지션은 절반. 위험을 일정하게 유지하는 것이 목적이며 방향 예측과 무관.')
    six = lambda m, hh, z: stats([(sg(m['sharpe']), '샤프', f"BTC 보유 {sg(hh['sharpe'])}"), (pc(m['cagr']), '연 수익률(복리)', f"BTC 보유 {pc(hh['cagr'])}"),
                               (f"{m['vol']*100:.1f}%", '연 변동성', f"BTC 보유 {hh['vol']*100:.1f}%"), (pc(m['mdd']), '최대 낙폭', f"BTC 보유 {pc(hh['mdd'])}"),
                               (f"{m['longest_dd_days']}일", '최장 회복 기간', f"BTC 보유 {hh['longest_dd_days']:,}일"), (sg(m['corr']), 'BTC 상관계수', '일간')])
    add('Backtest', '전체 기간 성과 (2018.01–2026.12)', chart(A, [('eqb', 'BTC 보유', '#c4c4c9', 1.4, 0), ('eqo', '현물 롱만', '#8e8e93', 1.4, 1), ('eq', '전략', '#191919', 2.2, 0)], [.25, .5, 1, 2, 4, 8], h=330, shade=SH)
        + six(f_, H['full'], 'full'), f'로그 축, 기초 = 1. 가상 구간은 바이낸스 현물 가격 사용, 숏 펀딩 수취 0으로 가정. 점선은 하락 추세에 숏 대신 현금을 든 경우. {src}')
    # 연도별
    Wd, Hh = 1120, 330; ys = list(D['years']['s']); cap = 1.6; z0 = 215; sc = 170 / cap
    g = [f'<svg viewBox="0 0 {Wd} {Hh}" width="{Wd}" height="{Hh}"><line x1="0" x2="{Wd}" y1="{z0}" y2="{z0}" stroke="#191919"/>']
    for i, y in enumerate(ys):
        cx = 62 + i * 124
        for j, (k, col, dash) in enumerate((('s', '#191919', 0), ('o', 'none', 1), ('b', '#d2d2d7', 0))):
            v = D['years'][k][y]; vv = min(v, cap); hh = abs(vv) * sc; x = cx - 44 + j * 30; top = z0 - hh if v >= 0 else z0
            g.append(f'<rect x="{x}" y="{top:.1f}" width="25" height="{max(hh,.5):.1f}" fill="{col}"' + (' stroke="#191919" stroke-dasharray="3 2"' if dash else '') + '/>')
            if v > cap:
                g.append(f'<path d="M{x-2},{top+14}l29,-7" stroke="#fff" stroke-width="4"/>')
            g.append(f'<text x="{x+12}" y="{top-6 if v>=0 else z0+hh+14:.1f}" text-anchor="middle" class="{"bn" if k=="s" else "sn"}">{pc(v,0)}</text>')
        g.append(f'<text x="{cx}" y="{Hh-4}" text-anchor="middle">{y}</text>')
    lx = 62 + 5 * 124 - 62 + 44
    g.append('</svg>')
    add('Backtest', '연도별 수익률', ''.join(g) + '<p class="lg"><i style="background:#191919"></i>전략 <i style="border:1px dashed #191919"></i>현물 롱만 <i style="background:#d2d2d7"></i>BTC 보유</p>',
        f"2020년 BTC 막대는 잘라서 표시. HL 구간은 2023.05.11부터. 2026년은 12월 21일까지. 2026년 전략 수익은 거의 전부 숏에서 발생(현물 롱만 {pc(D['years']['o']['2026'],1)}). {src}")
    dz = lambda m: ' / '.join(sg(m['dsr'][k]) for k in ('10', '20', '80'))
    ci = lambda m: f"{sg(m['ci'][0])} – {sg(m['ci'][1])}"
    add('Statistics', '통계 검정', table(['검정', 'HL 구간', '전체 기간', '비고'], [
        ['평균 수익률 t값', f"<b>{sg(h_['t'])}</b> 유의하지 않음 (5%)", f"<b>{sg(f_['t'])}</b> 유의", '3.6년 / 9.0년. 기준 1.96'],
        ['샤프 95% 신뢰구간', f"<b>{ci(h_)}</b> 0 포함", f"<b>{ci(f_)}</b>", '30일 블록 부트스트랩 5,000회'],
        ['PSR (샤프 > 0)', f"<b>{sg(h_['psr'],3)}</b>", f"<b>{f_['psr']:.4f}</b>", '기준 0.95. 왜도·첨도 반영, 자기상관 미반영'],
        ['월간 승률', f"<b>{h_['win']}/{h_['months']}</b> p {h_['win_p']:.2f}", f"<b>{f_['win']}/{f_['months']}</b> p {f_['win_p']:.2f}", '절반 이하. 추세추종의 일반적 특징'],
        ['BTC 대비 알파', f"<b>연 {h_['alpha']*100:.1f}%</b> (t {sg(h_['alpha_t'])})", f"<b>연 {f_['alpha']*100:.1f}%</b> (t {sg(f_['alpha_t'])})", f"베타 {sg(h_['beta'])} / {sg(f_['beta'])}. HAC 표준오차"],
        ['DSR (다중 시도 보정)', f"<b>{dz(h_)}</b>", f"<b>{dz(f_)}</b>", '유효 시도 수 10 / 20 / 80 가정. 기준 0.95']], '', ['20%', '27%', '25%', '28%']),
        '전체 기간에는 가상 구간 5.4년이 포함됨. 지금까지 시도는 변형 포함 약 80회. DSR의 시도 간 분산은 BTC 변형 14개로 추정해 실제보다 후할 수 있음.')
    add('Validation', '검증 상태', table(['항목', '상태', '내용'], [
        ['규칙 고정', '<b>완료</b>', f"코드 해시 config {D['sha']['config.py']} · engine {D['sha']['engine.py']} · spot_long {D['sha']['spot_long.py']}"],
        ['합격선 사전 설정', '<b>통과</b>', f"HL 구간 샤프 {sg(h_['sharpe'])} ≥ 0.70, 변형 11개 중 {sum(v['hl']['sharpe']>=.5 for v in V.values())}개가 0.5 이상 (기준 80%)"],
        ['미래 정보 차단', '<b>확인</b>', '미래 가격을 바꿔도 과거 비중이 변하지 않음을 자동 테스트로 확인'],
        ['독립 재계산', '<b>확인</b>', '재생 화면(별도 언어로 작성)이 종가만으로 신호·비중·자산을 다시 계산해 엔진과 일치'],
        ['보관 구간', '<b>없음</b>', '모든 기간의 결과를 이미 본 상태. 규칙을 고정한 2026.12.22 이후가 첫 보관 구간'],
        ['구조 변경 이력', '<b>1회</b>', '선물 롱이 합격선에 못 미친 것을 본 뒤 현물 롱으로 바꿈. 사후 선택의 여지 있음'],
        ['실제 체결', '<b>없음</b>', '페이퍼·실거래 기록 없음']], '', ['19%', '10%', '71%']),
        '같은 기간의 한국 주식 롱숏 전략은 별도 보관 구간 검증을 거쳤으므로, 두 전략의 샤프를 같은 신뢰도로 비교하면 안 됨.')
    Z = A.loc[D['hl0']:].copy()
    for k, r in (('eq', 'ret'), ('eqo', 'so'), ('eqb', 'rs'), ('eqp', 'pp')):
        Z[k] = (1 + Z[r]).cumprod()
    add('Hyperliquid', 'HL 구간 성과 (2023.05.11–2026.12.21)', chart(Z, [('eqb', 'BTC 보유', '#c4c4c9', 1.4, 0), ('eqo', '현물 롱만', '#8e8e93', 1.4, 1), ('eq', '전략', '#191919', 2.2, 0)], [1, 1.5, 2, 3, 4], h=330, vline=(D['dds']['hl'][0], '최대 낙폭 시작'))
        + six(h_, H['hl'], 'hl'), f"Hyperliquid 선물 가격·펀딩·수수료 사용. 현물(UBTC)은 2025.02 상장이라 현물 가격은 전 구간 바이낸스로 대체(겹치는 기간 일간 상관 0.9998). 최대 낙폭 {D['dds']['hl'][0].replace('-','.')}–{D['dds']['hl'][1].replace('-','.')}. {src}")
    rows = []
    for lab, k, fmt in (('샤프', 'sharpe', sg), ('연 수익률(복리)', 'cagr', pc), ('누적 수익률', 'cum', lambda v: pc(v, 0)), ('연 변동성', 'vol', lambda v: f'{v*100:.1f}%'), ('최대 낙폭', 'mdd', pc),
                        ('최장 회복 기간', 'longest_dd_days', lambda v: f'{v}일'), ('펀딩 손익(연)', 'funding', pc), ('거래비용(연)', 'cost', lambda v: pc(-v))):
        rows.append([lab] + [fmt(P['hl'][k]), f'<b>{fmt(h_[k])}</b>', fmt(O['hl'][k]), fmt(P['full'][k]), f'<b>{fmt(f_[k])}</b>', fmt(O['full'][k])])
    rows.append(['샤프, 2026.12 급락 제외'] + [sg(P['hl_nov']['sharpe']), f"<b>{sg(n_['sharpe'])}</b>", sg(O['hl_nov']['sharpe']), '—', '—', '—'])
    add('Execution', '실행 방식별 성과', table(['', 'HL · 선물/선물', 'HL · 현물/선물', 'HL · 현물 롱만', '전체 · 선물/선물', '전체 · 현물/선물', '전체 · 현물 롱만'], rows, 'num'),
        '앞이 롱, 뒤가 숏에 쓰는 상품. 채택안은 현물 롱/선물 숏. 현물 롱만은 샤프가 비슷하고 낙폭이 더 작아 숏의 필요성은 아직 결론 없음. 전체 기간의 펀딩은 HL 이력이 없는 구간에 보수적 가정(롱 연 10.95% 지불, 숏 수취 0) 적용.')
    vr = [['<b>기준 규칙</b>', f"<b>{sg(h_['sharpe'])}</b>", pc(h_['cagr']), pc(h_['mdd']), f"<b>{sg(f_['sharpe'])}</b>", pc(f_['cagr']), pc(f_['mdd'])]]
    vr += [[k, sg(v['hl']['sharpe']), pc(v['hl']['cagr']), pc(v['hl']['mdd']), sg(v['full']['sharpe']), pc(v['full']['cagr']), pc(v['full']['mdd'])] for k, v in V.items()]
    med = lambda z: np.median([v[z]['sharpe'] for v in V.values()])
    add('Robustness', '규칙을 바꿔도 유지되는가', table(['변형', 'HL 샤프', 'HL 연 수익', 'HL 최대 낙폭', '전체 샤프', '전체 연 수익', '전체 최대 낙폭'], vr, 'num tight'),
        f"변형 샤프 중앙값 HL {sg(med('hl'))}, 전체 {sg(med('full'))}. 120일 신호만 쓰면 가장 약하고, 체결이 하루 늦으면 HL 샤프가 {sg(V['체결 1일 지연']['hl']['sharpe'])}로 하락.")
    big = Z.ret.nlargest(10)
    add('Risk', '위험 요인', table(['항목', '내용'], [
        ['표본 부족', f"HL 구간 3.6년, t값 {sg(h_['t'])}. 실제 실력이 0일 가능성을 배제하지 못함"],
        ['소수의 날에 의존', f"HL 구간 최고 10일을 빼면 연 수익 {pc(h_['cagr'])} → {pc((1+Z.ret.drop(big.index)).prod()**(365/len(Z))-1)}. 2026년 12월 급락을 빼면 샤프 {sg(n_['sharpe'])}"],
        ['급반전', '일봉으로 하루 한 번 판단. 추세가 꺾이는 날의 손실은 그대로 맞음. 장중 청산은 반영 안 됨'],
        ['횡보장', f"2024.03–2024.10에 {pc(h_['mdd'])}. 방향 없는 장에서 반복 손실"],
        ['숏 청산', '선물 숏은 급등 시 청산 위험. 담보 여유와 강제 축소 규칙이 아직 없음'],
        ['현물 토큰', 'UBTC는 브릿지·수탁 구조에 의존. 해킹, 상환 중단 위험 미반영'],
        ['거래소', '자금 전부를 Hyperliquid 한 곳에 둠. 장애·규제·프로토콜 사고 위험'],
        ['거래 비용', f"비용이 가정의 두 배면 HL 샤프 {sg(V['비용 2배']['hl']['sharpe'])}. 급락장 슬리피지는 더 클 수 있음"]], '', ['17%', '83%']))
    add('Next', '향후 계획 (제안)', table(['단계', '내용', '기준'], [
        ['1. 페이퍼 운용', '3개월. 매일 신호와 가상 체결 기록. 현물 롱/선물 숏과 현물 롱만 두 버전 병행', '신호 불일치 0회, 체결 비용이 가정 이내'],
        ['2. 소액 실운용', '잃어도 되는 금액으로 시작. 기록이 쌓이는 만큼만 증액', '누적 손실 −30% 시 중단'],
        ['3. 보관 구간 판정', '2026.12.22 이후 기록만으로 평가. 수익성 판단에는 몇 년 필요', '규칙 변경 없이 유지'],
        ['추가 검증', '숏 담보·청산 규칙, 장중 급락 슬리피지, UBTC 위험, 주식 롱숏 전략과의 결합 효과', '규칙과 별도로 수행']], '', ['17%', '55%', '28%']),
        '페이퍼 3개월은 체결과 코드 확인용이며 수익성을 증명하는 기간이 아님.')
    css = FACE + f'''@page{{size:1280px 720px;margin:0}}*{{box-sizing:border-box}}body{{margin:0;font-family:{FONT};color:#191919;-webkit-print-color-adjust:exact}}
section{{width:1280px;height:720px;padding:62px 80px 0;position:relative;page-break-after:always;overflow:hidden}}section:last-child{{page-break-after:auto}}
.eye{{display:flex;justify-content:space-between;font-size:13px;color:#6e6e73}}h1{{font-size:32px;margin:8px 0 26px;letter-spacing:-.02em}}footer{{position:absolute;left:80px;bottom:26px;font-size:12px;color:#a1a1a6}}
.cover{{padding-top:200px}}.c0{{color:#6e6e73;font-size:17px;margin:0}}.cover h1{{font-size:78px;margin:10px 0 18px;letter-spacing:-.03em}}.cover h2{{font-size:42px;color:#8e8e93;font-weight:600;margin:0 0 34px;letter-spacing:-.02em}}.c1{{font-size:20px}}.c2{{position:absolute;bottom:50px;color:#6e6e73;font-size:14px}}
.st{{display:flex;gap:18px;margin:0 0 16px}}.st div{{flex:1}}.st b{{display:block;font-size:44px;line-height:1.15;font-weight:600;letter-spacing:-.03em}}.st i{{display:block;font-style:normal;font-weight:600;font-size:15px;margin-top:4px}}.st s{{text-decoration:none;color:#6e6e73;font-size:12.5px}}
svg+.st{{margin-top:14px}}svg+.st b{{font-size:28px}}svg+.st i{{font-size:13.5px}}
svg{{display:block}}svg text{{font:12px {FONT};fill:#6e6e73}}svg text.lb{{font-weight:600;font-size:12.5px}}svg text.hd{{font-size:15px;font-weight:600;fill:#191919}}svg text.bn{{font-weight:700;fill:#191919;font-size:12px}}svg text.sn{{font-size:10px}}
ul{{margin:6px 0 0;padding-left:18px;font-size:16px;line-height:1.55}}li{{margin-bottom:12px}}ul.two{{columns:2;column-gap:40px;margin-top:14px}}ul.two li{{break-inside:avoid;margin-bottom:8px;font-size:15px}}
table{{border-collapse:collapse;width:100%;font-size:15.5px}}th{{text-align:left;font-weight:400;font-size:13px;color:#6e6e73;padding:0 10px 9px 0;border-bottom:1px solid #d2d2d7}}td{{padding:11.5px 10px 11.5px 0;border-bottom:1px solid #e4e4e7;vertical-align:top;line-height:1.4}}
.num td:not(:first-child),.num th:not(:first-child){{text-align:right}}.tight td{{padding-top:7.5px;padding-bottom:7.5px}}.nt{{font-size:12px;color:#6e6e73;margin:14px 0 0;line-height:1.5}}
.g2{{display:grid;grid-template-columns:580px 1fr;gap:44px}}.lg{{font-size:13px;color:#444;margin:12px 0 0}}.lg i{{display:inline-block;width:12px;height:12px;margin:0 6px 0 14px;vertical-align:-2px}}.lg i:first-child{{margin-left:0}}'''
    return f'<!DOCTYPE html><html lang="ko"><meta charset="utf-8"><title>비트코인 추세추종 전략</title><style>{css}</style><body>{"".join(pg)}</body></html>'


# ───────────────────────── 북 ─────────────────────────
def wcol(v):
    a = min(1, abs(v) / .6)
    c = (37, 99, 235) if v > 0 else (220, 38, 38)
    return '#f4f4f6' if abs(v) < 1e-9 else 'rgb(' + ','.join(str(round(246 + (x - 246) * (0.12 + .88 * a))) for x in c) + ')'


def book():
    pg = []
    G = list(A.groupby([A.index.year, A.index.month]))

    def add(sec, right, body, note=''):
        pg.append(f'<section><div class="eye"><span>{sec}</span><span>{right}</span></div>{body}' + (f'<p class="nt">{note}</p>' if note else '') + '</section>')
    nt = int((A.trade != 0).sum())
    pg.append('<section class="cover"><p class="c0">PennyHouse · 2026년 12월</p><h1>비트코인 추세추종 전략</h1><h2>일별 신호와 포지션</h2>' + table(['', ''], [
        ['대상', f"2018-01-01 – 2026-12-21, {len(G)}개월 {len(A):,}일. 매매 {nt}회"],
        ['구성', '1. 월별 요약표  2. 일별 포지션 히트맵과 월 수익률표  3. 월별 일지 (한 달 한 쪽)'],
        ['비중', '자본 대비 %. 플러스는 현물(BTC) 매수, 마이너스는 무기한 선물 숏. 나머지는 현금(이자 0)'],
        ['가상 구간', '2018-01 – 2023-05-10. 바이낸스 현물 가격 사용, 숏 펀딩 수취 0 가정. 회색으로 표시'],
        ['HL 구간', '2023-05-11 이후. 선물 가격·펀딩은 Hyperliquid, 현물 가격은 바이낸스'],
        ['수익률', '수수료·슬리피지·펀딩 차감 후. 모두 백테스트이며 실제 체결이 아님']], 'cv', ['14%', '86%']) + '</section>')
    rows = []
    for (y, m), g in G:
        hl = g.index[-1] >= HL0
        rows.append((not hl, [f'{y}-{m:02d}', 'HL' if g.index[0] >= HL0 else '가상→HL' if hl else '가상', pc(g.w.mean(), 0), pc(g.w.iloc[-1], 0), f"{(g.w>0).sum()} / {(g.w<0).sum()}", str(int((g.trade != 0).sum())),
                              pc((1 + g.rs).prod() - 1), pc(g.price.sum(), 2), pc(g.fund.sum(), 2), pc(-g.costd.sum(), 2), f"<b>{pc((1+g.ret).prod()-1, 2)}</b>", f'{g['eq'].iloc[-1]:.2f}×']))
    n = 36
    for i in range(0, len(rows), n):
        add('1. 월별 요약', f'{i//n+1} / {-(-len(rows)//n)}', '<table class="num s"><tr>' + ''.join(f'<th>{x}</th>' for x in ['월', '구간', '평균 비중', '월말 비중', '롱 / 숏 일수', '매매', 'BTC', '가격 손익', '펀딩', '비용', '전략 월 수익', '누적'])
            + '</tr>' + ''.join(f'<tr class="{"hy" if h else ""}">' + ''.join(f'<td>{x}</td>' for x in r) + '</tr>' for h, r in rows[i:i+n]) + '</table>', '주: 가격 손익·펀딩·비용은 일별 합계라 복리인 월 수익과 조금 다를 수 있음. 2026-12는 21일까지.')
    # 히트맵
    cw, rh, L = 2.66, 46, 48
    s = [f'<svg viewBox="0 0 1043 {9*rh+30}" width="1043" height="{9*rh+30}">']
    for m in range(12):
        x = L + (pd.Timestamp(2024, m + 1, 1).dayofyear - 1) * cw
        s.append(f'<text x="{x:.0f}" y="12">{m+1}월</text>')
    for i, y in enumerate(range(2018, 2027)):
        g = A.loc[str(y)]
        s.append(f'<text x="0" y="{20+i*rh+26}" class="b">{y}</text>')
        for d, v in g.w.items():
            x = L + (pd.Timestamp(2024, d.month, d.day).dayofyear - 1) * cw
            s.append(f'<rect x="{x:.2f}" y="{20+i*rh}" width="{cw+.15:.2f}" height="{rh-7}" fill="{wcol(v)}"/>')
    k = ''.join(f'<i style="background:{wcol(v)}"></i>{pc(v,0)} ' for v in (.6, .4, .2, .1, -.1, -.2, -.4, -.6))
    add('2. 일별 포지션', '파랑 = 현물 롱, 빨강 = 선물 숏', ''.join(s) + f'</svg><p class="lg">{k} 자본 대비 비중. ±60% 이상은 같은 색</p>', '주: 색이 진한 구간이 추세가 뚜렷하고 변동성이 낮은 때. 색이 자주 바뀌는 구간이 횡보장.')
    cell = {(y, m): (1 + g.ret).prod() - 1 for (y, m), g in G}
    c2 = lambda v: 'background:' + ('#f4f4f6' if v == 0 else 'rgb(' + ','.join(str(round(250 + (x - 250) * min(1, abs(v) / .12) * .75)) for x in ((37, 125, 224) if v > 0 else (244, 114, 48))) + ')')
    t = '<table class="cal"><tr><th></th>' + ''.join(f'<th>{m}월</th>' for m in range(1, 13)) + '<th>전략</th><th>현물 롱만</th><th>BTC</th></tr>'
    for y in range(2018, 2027):
        t += f'<tr><td><b>{y}</b></td>' + ''.join(f'<td style="{c2(cell[(y,m)])}">{pc(cell[(y,m)])}</td>' for m in range(1, 13)) + f"<td><b>{pc(D['years']['s'][str(y)])}</b></td><td>{pc(D['years']['o'][str(y)])}</td><td>{pc(D['years']['b'][str(y)])}</td></tr>"
    q = pd.Series(cell)
    add('2. 월 수익률표', '파랑 = 이익, 주황 = 손실', t + '</table>' + f"<p class='big'>이익 난 달 {int((q>0).sum())} / {len(q)} · 이익 난 달 평균 {pc(q[q>0].mean())} · 손실 난 달 평균 {pc(q[q<0].mean())} · 최고 {pc(q.max())} ({q.idxmax()[0]}-{q.idxmax()[1]:02d}) · 최악 {pc(q.min())} ({q.idxmin()[0]}-{q.idxmin()[1]:02d})</p>",
        '주: 2023-05-10까지는 가상 구간. 2026-12는 21일까지.')
    ar = lambda v: '<u class="u">▲</u>' if v > 0 else '<u class="d">▼</u>'
    for (y, m), g in G:
        hl = g.index[0] >= HL0; mixed = not hl and g.index[-1] >= HL0
        tb = '<table class="num j"><tr>' + ''.join(f'<th>{x}</th>' for x in ['날짜', '전일 종가 $', '20', '60', '120일', '변동성', '목표', '보유', '매매', 'BTC', '전략', '누적']) + '</tr>'
        for d, r in g.iterrows():
            tb += (f'<tr class="{"tr" if r.trade else ""}"><td>{d:%m-%d}</td><td>{r.ppx:,.0f}</td><td>{ar(r.s20)}</td><td>{ar(r.s60)}</td><td>{ar(r.s120)}</td><td>{r.pvol*100:.0f}%</td><td>{pc(r.ptg)}</td>'
                   f'<td style="background:{wcol(r.w)};{"color:#fff" if abs(r.w)>.42 else ""}">{pc(r.w)}</td><td>{("매수 " if r.trade>0 else "매도 ")+f"{abs(r.trade)*100:.1f}%" if r.trade else ""}</td><td>{pc(r.rs)}</td><td><b>{pc(r.ret,2)}</b></td><td>{r["eq"]:.3f}×</td></tr>')
        tb += '</table>'
        # 오른쪽: 가격 150일 + 자산
        W, Hh, l, tp, bt = 318, 210, 44, 12, 20
        w = f.loc[g.index[0] - pd.Timedelta('121D'):g.index[-1]]
        lo, hi = w.px.min() * .98, w.px.max() * 1.02
        X = lambda i: l + i / (len(w) - 1) * (W - l - 4); Yp = lambda v: tp + (hi - v) / (hi - lo) * (Hh - tp - bt)
        a0 = len(w) - len(g); sv = [f'<svg viewBox="0 0 {W} {Hh}" width="{W}" height="{Hh}"><rect x="{X(a0):.1f}" y="{tp}" width="{W-4-X(a0):.1f}" height="{Hh-tp-bt}" fill="#f4f4f6"/>']
        for v in np.linspace(lo, hi, 4)[1:3]:
            sv.append(f'<line x1="{l}" x2="{W-4}" y1="{Yp(v):.1f}" y2="{Yp(v):.1f}" stroke="#e4e4e7"/><text x="{l-5}" y="{Yp(v)+4:.1f}" text-anchor="end">{v/1000:.1f}k</text>')
        sv.append(f'<path d="{path([X(i) for i in range(len(w))], [Yp(v) for v in w.px])}" fill="none" stroke="#191919" stroke-width="1.5"/>')
        for i, (d, r) in enumerate(w.iterrows()):
            if i >= a0 and r.trade:
                yy = Yp(r.ppx); q1 = 5 if r.trade > 0 else -5
                sv.append(f'<path d="M{X(i-1):.1f},{yy:.1f}l-4,{q1*1.6}h8z" fill="{"#2563eb" if r.trade>0 else "#dc2626"}"/>')
        sv.append(f'<text x="{l}" y="{Hh-4}">{w.index[0]:%Y-%m-%d}</text><text x="{W-4}" y="{Hh-4}" text-anchor="end">{w.index[-1]:%m-%d}</text></svg>')
        mr = (1 + g.ret).prod() - 1
        kv = [('전략 월 수익', f'<b>{pc(mr,2)}</b>'), ('BTC', pc((1 + g.rs).prod() - 1)), ('현물 롱만', pc((1 + g.so).prod() - 1, 2)), ('가격 손익', pc(g.price.sum(), 2)), ('펀딩', pc(g.fund.sum(), 2)), ('비용', pc(-g.costd.sum(), 2)),
              ('매매 횟수', f'{int((g.trade!=0).sum())}회'), ('월말 비중', pc(g.w.iloc[-1])), ('월말 낙폭', pc(min(0, g['eq'].iloc[-1] / max(1, A['eq'].loc[:g.index[-1]].max()) - 1)))]
        add('3. 월별 일지', f'{y}-{m:02d}', f'<div class="mh"><h1>{y}년 {m}월</h1><em class="{"" if hl else "h"}">{"HL 구간" if hl else "가상 구간 → 11일부터 HL 구간" if mixed else "가상 구간"}</em></div><div class="mg"><div>{tb}</div><div><p class="t">BTC 가격 (최근 120일 + 이번 달)</p>{"".join(sv)}<p class="lg2"><u class="u">▲</u> 매수 <u class="d">▼</u> 매도 (체결 시점 = 전일 종가)</p>'
            + '<table class="kv">' + ''.join(f'<tr><td>{a}</td><td>{b}</td></tr>' for a, b in kv) + '</table></div></div>',
            '주: 왼쪽부터 전일 종가까지의 정보 → 그날 비중 → 그날 결과 순서. 20·60·120일은 그만큼 전보다 올랐으면 ▲. 매매한 날은 굵은 줄. 날짜는 UTC(한국 오전 9시 시작).')
    css = FACE + f'''@page{{size:1123px 794px;margin:0}}*{{box-sizing:border-box}}body{{margin:0;font-family:{FONT};color:#191919;font-variant-numeric:tabular-nums;-webkit-print-color-adjust:exact}}
section{{width:1123px;height:793px;padding:26px 40px 0;position:relative;page-break-after:always;overflow:hidden}}section:last-child{{page-break-after:auto}}.eye{{display:flex;justify-content:space-between;font-size:11px;color:#6e6e73;margin-bottom:8px}}
.cover{{padding:140px 75px 0}}.c0{{color:#6e6e73;margin:0;font-size:14px}}.cover h1{{font-size:44px;margin:6px 0 8px;letter-spacing:-.03em}}.cover h2{{font-size:28px;color:#8e8e93;margin:0 0 30px}}
table{{border-collapse:collapse;width:100%}}th{{font-weight:400;color:#6e6e73;text-align:left}}td{{border-bottom:1px solid #ececef}}.num td:not(:first-child),.num th:not(:first-child){{text-align:right}}
.cv{{font-size:14px}}.cv td{{padding:9px 0}}.cv td:first-child{{color:#6e6e73}}.cv tr:first-child{{display:none}}.s{{font-size:11.5px}}.s td,.s th{{padding:1.9px 6px}}.s th{{border-bottom:1.5px solid #191919}}.hy td{{background:#f6f6f8;color:#6e6e73}}
.j{{font-size:11px}}.j td,.j th{{padding:2.65px 5px;white-space:nowrap}}.j th{{border-bottom:1.5px solid #191919;font-size:10.5px}}.j .tr td{{font-weight:700}}u{{text-decoration:none;font-size:9px}}.u{{color:#2563eb}}.d{{color:#dc2626}}
.mh{{display:flex;align-items:center;gap:12px;margin-bottom:8px}}.mh h1{{font-size:21px;margin:0}}.mh em{{font-style:normal;font-size:11px;border:1px solid #191919;border-radius:10px;padding:1px 9px}}.mh em.h{{border-color:#c4c4c9;color:#6e6e73}}
.mg{{display:grid;grid-template-columns:1fr 318px;gap:26px}}.t{{font-size:12px;font-weight:600;margin:2px 0 4px}}.kv{{font-size:12.5px;margin-top:10px}}.kv td{{padding:5px 0}}.kv td:first-child{{color:#6e6e73}}.kv td:last-child{{text-align:right}}
.nt{{position:absolute;bottom:16px;left:40px;right:40px;font-size:10.5px;color:#6e6e73;margin:0}}.lg,.lg2{{font-size:11.5px;color:#6e6e73;margin:10px 0 0}}.lg2{{margin:2px 0}}.lg i{{display:inline-block;width:16px;height:11px;margin:0 4px 0 10px;vertical-align:-1px}}
svg{{display:block}}svg text{{font:10.5px {FONT};fill:#6e6e73}}svg text.b{{font-weight:600;font-size:12px;fill:#191919}}.cal{{font-size:12.5px;margin-top:14px}}.cal td,.cal th{{text-align:right;padding:12px 8px;border:2px solid #fff}}.big{{font-size:14px;margin-top:22px}}'''
    return f'<!DOCTYPE html><html lang="ko"><meta charset="utf-8"><title>일별 신호와 포지션</title><style>{css}</style><body>{"".join(pg)}</body></html>'


def replay():
    ev = [('2018-12-15', '2018년 약세장 저점'), ('2020-03-12', '코로나 폭락'), ('2021-05-19', '중국 규제 급락'), ('2022-05-09', '테라·루나 붕괴'), ('2022-11-08', 'FTX 사태'), (D['hl0'], 'Hyperliquid 실데이터 시작'),
          ('2024-01-11', '미국 현물 ETF 거래 시작'), (D['dds']['hl'][0], '전략 최대 낙폭 시작'), (D['dds']['hl'][1], '전략 최대 낙폭 바닥'), ('2024-11-06', '미국 대선 직후'), (str(A.eqb.idxmax().date()), 'BTC 종가 최고점')]
    z = A.loc['2026'].rs
    ev += [(str(d.date()), f'2026년 급락 {pc(v,0)}') for d, v in z.nsmallest(3).items()] + [(str(d.date()), f'2026년 급등 {pc(v,0)}') for d, v in z.nlargest(1).items()]
    ev = [[a, f'{b} (BTC 당일 {pc(A.rs[a])})' if '급' not in b or '2026' not in b else b] for a, b in sorted(set(ev))]
    R = {k: D[k] for k in ('days', 'px', 'rp', 'fu', 'ret', 'so', 'rules', 'cost', 'start_i', 'hl_i', 'states')}
    R['ev'] = ev
    R['M'] = {z: {k: S[z][k] for k in ('cagr', 'vol', 'sharpe', 'mdd', 'win', 'months', 'ci', 't')} for z in ('full', 'hl', 'hyp', 'hl_nov')}
    R['O'] = {z: {k: O[z][k] for k in ('cagr', 'vol', 'sharpe', 'mdd')} for z in ('full', 'hl')}
    R['H'] = H
    t = open(os.path.join(HERE, 'replay_template.html')).read()
    return t.replace('/*DATA*/null', json.dumps(R, ensure_ascii=False, separators=(',', ':')))


if __name__ == '__main__':
    for n, fn in (('deck', deck), ('book', book), ('replay', replay)):
        p = os.path.join(OUT, f'btc_cta_{n}.html')
        open(p, 'w').write(fn()); print(p, os.path.getsize(p) // 1024, 'KB')
