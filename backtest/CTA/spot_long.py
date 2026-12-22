# -*- coding: utf-8 -*-
"""
Hyperliquid 기준: 롱=현물(펀딩 없음), 숏=무기한 선물. 선물만 쓰는 버전과 비교.
사전 합격선: HL 펀딩 구간(2023-05-11~)에서 샤프 ≥ 0.7, 변형 80%가 ≥ 0.5.
실행: python backtest/CTA/spot_long.py
"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import data
import engine as E
from config import RULES, PASS, START

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'results')
PERP = 0.00045 + 0.0003     # 테이커 + 슬리피지
SPOT = 0.00070 + 0.0005     # 현물 테이커가 더 비싸고 호가도 얇다고 가정
HL0 = '2023-05-11'          # HL 펀딩 이력 시작
VARIANTS = {'추세 10/30/90일': dict(lookbacks=(10, 30, 90)), '추세 30/90/180일': dict(lookbacks=(30, 90, 180)),
            '추세 40/120/240일': dict(lookbacks=(40, 120, 240)), '추세 20일만': dict(lookbacks=(20,)),
            '추세 120일만': dict(lookbacks=(120,)), '변동성 30일': dict(vol_window=30),
            '변동성 90일': dict(vol_window=90), '밴드 0%': dict(band=0.0), '밴드 40%': dict(band=0.4),
            '체결 1일 지연': dict(extra_lag=1), '비용 2배': dict(cost_mult=2.0)}


def load(coins):
    px, _ = data.crypto()
    p, seg = E.clean_prices(px[coins])
    ret = E.returns_of(p, seg)                               # 신호·롱: 현물 가격
    hl = pd.DataFrame({c: data.hl_daily(c).close for c in coins}).reindex(p.index).pct_change(fill_method=None)
    pret = pd.concat([ret.loc[ret.index < HL0], hl.loc[HL0:]])  # 숏·선물롱: HL 선물 가격(이전 구간은 현물)
    fund = pd.DataFrame({c: data.hl_funding(c) for c in coins}).reindex(p.index)
    return p, seg, ret, pret, fund


def weights(L, rules):
    p, seg, ret, _, _ = L
    mem = p.notna()
    return E.target_weights(p, seg, ret, mem, mem.div(mem.sum(axis=1).replace(0, np.nan), axis=0).fillna(0), rules)


def perp_only(L, rules):
    w = weights(L, rules)
    return E.simulate(w, L[3], L[4], rules, costs={c: PERP for c in w})[0]


def spot_perp(L, rules, short=True, old_short_funding=False):
    """현물 롱은 무차입(합계 ≤ 자본). HL 펀딩 이전 구간의 숏은 펀딩 수취 0으로 가정."""
    w = weights(L, rules)
    lo = w.clip(lower=0)
    lo = lo.mul((1 / lo.sum(axis=1).replace(0, np.nan)).clip(upper=1).fillna(1), axis=0)
    sh = w.clip(upper=0) * (1.0 if short else 0.0)
    S = [f'{c}_현물' for c in w]
    lo.columns = S
    r = pd.concat([L[2].set_axis(S, axis=1), L[3]], axis=1)
    f = pd.concat([L[4].set_axis(S, axis=1) * 0, L[4]], axis=1).fillna(0.0)
    c = {**{s: SPOT for s in S}, **{x: PERP for x in w}}
    return E.simulate(pd.concat([lo, sh], axis=1), r, f, rules, costs=c)[0]


def line(k, s, a):
    z = s.loc[a:]; m = E.metrics(z.ret); y = {c: float(z[c].mean() * 365) for c in ('price', 'funding', 'cost')}
    print(f"  {k:20} CAGR {m['cagr']*100:5.1f}% 샤프 {m['sharpe']:5.2f} MDD {m['mdd']*100:6.1f}% 최장손실 {m['longest_dd_days']:4d}일"
          f" | 가격 {y['price']*100:+5.1f} 펀딩 {y['funding']*100:+5.1f} 비용 {-y['cost']*100:+5.1f}")
    return {**m, **y}


def main():
    res = {}
    for nm, coins in (('BTC', ['BTC']), ('BTC+ETH', ['BTC', 'ETH'])):
        L = load(coins)
        P, S, O = perp_only(L, RULES), spot_perp(L, RULES), spot_perp(L, RULES, short=False)
        hold = L[2].mean(axis=1)
        o = res[nm] = {'HL구간': {}, '전체': {}, '변형': {}}
        print(f'\n===== {nm} =====\n[HL 펀딩 구간 {HL0}~{L[0].index[-1].date()}]')
        for k, s in (('선물 롱/선물 숏', P), ('현물 롱/선물 숏', S), ('현물 롱만(숏 없음)', O)):
            o['HL구간'][k] = line(k, s, HL0)
        m = E.metrics(hold.loc[HL0:]); o['HL구간']['보유'] = m
        print(f"  {'보유(동일비중)':20} CAGR {m['cagr']*100:5.1f}% 샤프 {m['sharpe']:5.2f} MDD {m['mdd']*100:6.1f}%")
        ci = E.sharpe_diff_ci(P.ret.loc[HL0:], S.ret.loc[HL0:])
        ab = E.sharpe_ci(S.ret.loc[HL0:])
        o['차이CI'], o['절대CI'] = ci, ab
        print('  샤프 개선폭 5/50/95%: ' + ' / '.join(f'{v:+.2f}' for v in ci) + ' | 현물롱 절대 샤프: ' + ' / '.join(f'{v:+.2f}' for v in ab))
        print('  연도별 현물롱/선물숏:', {y: f'{((1+g).prod()-1)*100:+.0f}%' for y, g in S.ret.loc[HL0:].groupby(S.ret.loc[HL0:].index.year)})
        cut = slice(HL0, '2026-11-30')            # 2026-12 급락(숏 수익) 의존도 확인
        o['12월 제외'] = {k: E.metrics(s.ret.loc[cut]) for k, s in (('선물 롱/선물 숏', P), ('현물 롱/선물 숏', S), ('현물 롱만(숏 없음)', O))}
        print('  2026-12 제외:', {k: f"CAGR {m['cagr']*100:.1f}% 샤프 {m['sharpe']:.2f}" for k, m in o['12월 제외'].items()})
        print(f'[전체 {START}~, HL 이전 숏 펀딩 수취 0 가정]')
        for k, s in (('현물 롱/선물 숏', S), ('현물 롱만(숏 없음)', O)):
            o['전체'][k] = line(k, s, START)
        print('[변형 샤프: HL구간 / 전체]')
        for v, kw in VARIANTS.items():
            s = spot_perp(L, {**RULES, **kw})
            o['변형'][v] = [E.metrics(s.ret.loc[a:])['sharpe'] for a in (HL0, START)]
            print(f"  {v:16} {o['변형'][v][0]:5.2f} / {o['변형'][v][1]:5.2f}")
        q = np.array(list(o['변형'].values()))
        ok1 = o['HL구간']['현물 롱/선물 숏']['sharpe'] >= PASS['min_sharpe']
        ok2 = (q[:, 0] >= PASS['robust_sharpe']).mean() >= PASS['robust_share']
        o['판정'] = [bool(ok1), bool(ok2)]
        print(f"  변형 중앙값 {np.median(q[:,0]):.2f} / {np.median(q[:,1]):.2f} | 샤프≥0.7 {'통과' if ok1 else '실패'}, 견고성 {'통과' if ok2 else '실패'}")
    json.dump(res, open(os.path.join(OUT, 'spot_long.json'), 'w'), ensure_ascii=False, indent=1, default=float)


if __name__ == '__main__':
    main()
