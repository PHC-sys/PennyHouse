# -*- coding: utf-8 -*-
"""
크립토 CTA 3종 비교: A) BTC만  B) 코어(당시 거래대금 상위 5)  C) 코어+HIP-3 비크립토
실행: python backtest/CTA/run.py   → backtest/CTA/results/
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data
import engine as E
from config import RULES, PASS, START

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'results')

VARIANTS = {   # 한 번에 하나씩만 바꾼다. 최적값을 고르는 용도가 아니라 견고성 확인용.
    '추세 10/30/90일': dict(lookbacks=(10, 30, 90)),
    '추세 30/90/180일': dict(lookbacks=(30, 90, 180)),
    '추세 40/120/240일': dict(lookbacks=(40, 120, 240)),
    '추세 20일만': dict(lookbacks=(20,)),
    '추세 120일만': dict(lookbacks=(120,)),
    '변동성 30일': dict(vol_window=30),
    '변동성 90일': dict(vol_window=90),
    '코어 3종': dict(n_core=3),
    '코어 8종': dict(n_core=8),
    '밴드 0%': dict(band=0.0),
    '밴드 40%': dict(band=0.4),
    '체결 1일 지연': dict(extra_lag=1),
    '비용 2배': dict(cost_mult=2.0),
    '롱 온리': dict(long_only=True),
}


def prep():
    px, dv = data.crypto()
    p, seg = E.clean_prices(px)
    ret = E.returns_of(p, seg)
    big = E.monthly_core(dv, p, 8, RULES['liq_window'], 120)   # 변형까지 포함한 후보
    cols = sorted(set(big.columns[big.any()]) | {'BTC'})
    fund = data.binance_funding(cols, p.index[-1])
    return dict(px=p[cols], seg=seg[cols], ret=ret[cols], dv=dv[cols], fund=fund)


def select_hip3(hp, hv, group, rules):
    """매월, 기초자산별로 직전 30일 거래대금 중앙값이 가장 큰 시장 1개. 기준 미달이면 제외."""
    adv = hv.rolling(30, min_periods=25).median().shift(1)
    age = hp.notna().cumsum().shift(1)
    ok = adv.where((adv >= rules['hip3_min_adv']) & (age > rules['hip3_min_hist']) & hp.notna())
    mem = pd.DataFrame(False, index=hp.index, columns=hp.columns)
    cur, last = [], None
    for d in hp.index:
        if (d.year, d.month) != last:
            row = ok.loc[d].dropna()
            cur = [s.idxmax() for _, s in row.groupby(pd.Series(group).reindex(row.index))] if len(row) else []
            last = (d.year, d.month)
        mem.loc[d, cur] = True
    return mem


def strategy(D, kind, rules, extra=None):
    """kind: 'btc' | 'core' | 'mix'. extra = (px, seg, ret, fund, member) — 비크립토 레그."""
    idx = D['px'].index
    if kind == 'btc':
        mem = pd.DataFrame(False, index=idx, columns=D['px'].columns)
        mem['BTC'] = D['px']['BTC'].notna()
    else:
        mem = E.monthly_core(D['dv'], D['px'], rules['n_core'], rules['liq_window'], 120)
    bud = mem.div(mem.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)
    keep = mem.columns[mem.any()]
    px, seg, ret, fund = (D[k][keep] for k in ('px', 'seg', 'ret', 'fund'))
    mem, bud, hip = mem[keep], bud[keep], ()
    if kind == 'mix':
        x, xs, xr, xf, xm = [v.reindex(idx) for v in extra]
        xm = xm.fillna(False).astype(bool)
        n = xm.sum(axis=1)
        xb = xm.div(n.replace(0, np.nan), axis=0).fillna(0.0) * rules['hip3_budget']
        bud = bud.mul(np.where(n > 0, 1 - rules['hip3_budget'], 1.0), axis=0)
        px, ret, fund = (pd.concat(t, axis=1, sort=False) for t in ((px, x), (ret, xr), (fund, xf)))
        seg = pd.concat([seg, xs.fillna(-1)], axis=1)
        mem, bud, hip = pd.concat([mem, xm], axis=1), pd.concat([bud, xb], axis=1), tuple(x.columns)
    w = E.target_weights(px, seg, ret, mem, bud, rules, hip)
    return E.simulate(w, ret, fund, rules, hip)


def _job(a):
    D, kind, rules, extra, start = a
    s, _ = strategy(D, kind, rules, extra)
    return s.ret.loc[start:]


def fmt(m):
    return (f"CAGR {m['cagr']*100:6.1f}% | 변동성 {m['vol']*100:5.1f}% | 샤프 {m['sharpe']:5.2f} | "
            f"MDD {m['mdd']*100:6.1f}% | 최장손실 {m['longest_dd_days']:4d}일")


def main():
    os.makedirs(OUT, exist_ok=True)
    D = prep()
    idx = D['px'].index
    end = idx[-1]
    print(f'데이터 {idx[0].date()} ~ {end.date()}, 평가 {START}~')

    hp, hv, hf, group = data.hip3()
    hc, hs = E.clean_prices(hp)
    X = (hc, hs, E.returns_of(hc, hs), hf.reindex(columns=hp.columns), select_hip3(hc, hv, group, RULES))
    pg = data.paxg()
    gc, gs = E.clean_prices(pg[['close']].rename(columns={'close': 'PAXG'}))
    gm = gc.notna() & (gc.notna().cumsum() > 120)
    G = (gc, gs, E.returns_of(gc, gs), gc * np.nan, gm)

    A, wa = strategy(D, 'btc', RULES)
    B, wb = strategy(D, 'core', RULES)
    C, wc = strategy(D, 'mix', RULES, X)
    P, wp = strategy(D, 'mix', RULES, G)
    btc = D['ret']['BTC']
    # 추세 없이 변동성만 맞춘 BTC 롱: 추세 신호의 기여를 분리하기 위한 대조군
    vt = (RULES['target_vol'] / (btc.rolling(60).std() * 365 ** .5)).clip(upper=2).to_frame('BTC')
    V, _ = E.simulate(vt.fillna(0), btc.to_frame(), D['fund'][['BTC']], RULES)

    res = {'data_end': str(end.date()), 'periods': {}, 'variants': {}}
    c0 = X[4].any(axis=1).idxmax() + pd.Timedelta('1D')
    g0 = gm['PAXG'].idxmax() + pd.Timedelta('1D')
    named = {'A BTC만': A, 'B 코어 5종': B}
    ref = {'BTC 보유': btc, 'BTC 변동성조절 롱': V.ret}
    periods = {
        '전체': (START, end, {**named}), '2018-2019': (START, '2019-12-31', {**named}),
        '2020-2022': ('2020-01-01', '2022-12-31', {**named}),
        '2023-현재': ('2023-01-01', end, {**named}),
        '2025': ('2025-01-01', '2025-12-31', {**named}), '2026': ('2026-01-01', end, {**named}),
        'HIP-3 가능 구간': (c0, end, {**named, 'C 코어+HIP-3': C}),
        '보조: 코어+금(PAXG)': (g0, end, {**named, '코어+PAXG': P}),
    }
    for nm, (a, b, strat) in periods.items():
        print(f'\n[{nm}] {pd.Timestamp(a).date()} ~ {pd.Timestamp(b).date()}')
        res['periods'][nm] = {'start': str(pd.Timestamp(a).date()), 'rows': {}}
        for k, s in {**{k: v.ret for k, v in strat.items()}, **ref}.items():
            m = E.metrics(s.loc[a:b]); res['periods'][nm]['rows'][k] = m
            print(f'  {k:14} {fmt(m)}')

    print('\n[샤프 차이, 블록 부트스트랩 5/50/95%]')
    pairs = {'B-A 전체': (A, B, START), 'C-B HIP-3 구간': (B, C, c0), 'C-A HIP-3 구간': (A, C, c0),
             '금-코어 보조': (B, P, g0)}
    res['diff'] = {}
    for k, (x, y, s) in pairs.items():
        ci = E.sharpe_diff_ci(x.ret.loc[s:], y.ret.loc[s:]); res['diff'][k] = ci
        print(f'  {k:16} ' + ' / '.join(f'{v:+.2f}' for v in ci))

    print('\n[손익 분해·연율]')
    res['attribution'] = {}
    for k, s, st in (('A', A, START), ('B', B, START), ('C', C, c0)):
        z = s.loc[st:]
        q = {c: float(z[c].mean() * 365) for c in ('price', 'funding', 'cost', 'turnover')}
        q['gross'] = float(z.gross.mean()); res['attribution'][k] = q
        print(f"  {k}: 가격 {q['price']*100:+.1f}% 펀딩 {q['funding']*100:+.1f}% 비용 {-q['cost']*100:.1f}%"
              f" | 연회전 {q['turnover']:.0f}배 평균총레버 {q['gross']:.2f}x")
    for k, w in (('A', wa), ('B', wb)):
        w = w.loc[START:]; f = D['fund'].reindex(index=w.index, columns=w.columns)
        cov = float((w.abs().where(f.notna())).sum().sum() / w.abs().sum().sum())
        res['attribution'][k]['funding_coverage'] = cov
        print(f'  {k} 펀딩 실데이터 비율(노셔널 기준) {cov*100:.0f}%')

    jobs, keys = [], []
    for v, kw in VARIANTS.items():
        for kind, ex, st in (('btc', None, START), ('core', None, START), ('mix', X, c0)):
            jobs.append((D, kind, {**RULES, **kw}, ex, st)); keys.append((v, kind))
    with ProcessPoolExecutor(max(1, min(4, (os.cpu_count() or 2)))) as ex:
        rs = list(ex.map(_job, jobs))
    print('\n[견고성: 샤프]  A / B / C(짧은 구간)')
    for (v, kind), r in zip(keys, rs):
        res['variants'].setdefault(v, {})[kind] = E.metrics(r)
    for v, d in res['variants'].items():
        print(f"  {v:16} {d['btc']['sharpe']:5.2f} / {d['core']['sharpe']:5.2f} / {d['mix']['sharpe']:5.2f}"
              f"   (B MDD {d['core']['mdd']*100:.0f}%)")

    full = res['periods']['전체']['rows']
    res['verdict'] = {}
    print('\n[합격 판정 — 전체 기간]')
    for k, kind in (('A BTC만', 'btc'), ('B 코어 5종', 'core')):
        m = full[k]
        share = np.mean([d[kind]['sharpe'] >= PASS['robust_sharpe'] for d in res['variants'].values()])
        chk = {'샤프≥0.7': m['sharpe'] >= PASS['min_sharpe'],
               'MDD≤BTC의 절반': m['mdd'] >= PASS['max_dd_vs_btc'] * full['BTC 보유']['mdd'],
               '변형 80%가 샤프≥0.5': share >= PASS['robust_share']}
        if kind == 'core':
            chk['BTC만보다 우수'] = m['sharpe'] > full['A BTC만']['sharpe']
        res['verdict'][k] = {a: bool(b) for a, b in chk.items()}
        print(f'  {k}: ' + ', '.join(f"{a} {'통과' if b else '실패'}" for a, b in chk.items()))

    hm = X[4].loc[c0:]
    res['hip3_markets'] = {c: int(hm[c].sum()) for c in hm if hm[c].any()}
    print('\nC 편입 시장(일수):', res['hip3_markets'])
    daily = pd.DataFrame({'A': A.ret, 'B': B.ret, 'C': C.ret, 'PAXG_mix': P.ret,
                          'BTC_hold': btc, 'BTC_voltarget': V.ret}).loc[START:]
    daily.to_csv(os.path.join(OUT, 'daily_returns.csv'), float_format='%.6f')
    json.dump(res, open(os.path.join(OUT, 'summary.json'), 'w'), ensure_ascii=False, indent=1, default=float)


if __name__ == '__main__':
    main()
