# -*- coding: utf-8 -*-
"""BTC 추세추종(현물 롱/선물 숏) 보고 자료용 숫자를 한 번에 계산 → report/data.json
덱·북·재생 화면은 모두 이 파일 하나만 읽는다(숫자 불일치 방지)."""
import hashlib
import json
import math
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
CTA = os.path.dirname(HERE)
sys.path.insert(0, CTA)
import engine as E
import spot_long as SL
from config import RULES, START

END = '2026-12-21'
HL0 = SL.HL0
N = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))


def ppf(p):
    lo, hi = -10.0, 10.0
    for _ in range(80):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if N(m) < p else (lo, m)
    return lo


def binom_p(k, n):
    return sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n


def hac_ols(y, x, lag=10):
    X = np.column_stack([np.ones(len(x)), x])
    XtX = np.linalg.inv(X.T @ X)
    b = XtX @ X.T @ y
    u = (y - X @ b)[:, None] * X
    S = u.T @ u
    for k in range(1, lag + 1):
        g = u[k:].T @ u[:-k]
        S += (1 - k / (lag + 1)) * (g + g.T)
    se = np.sqrt(np.diag(XtX @ S @ XtX))
    return b, b / se


def boot(x, n=5000, block=30, seed=7):
    x, rng, out = x.values, np.random.default_rng(seed), []
    L, k = len(x), -(-len(x) // block)
    for _ in range(n):
        z = x[((rng.integers(0, L, k)[:, None] + np.arange(block)) % L).ravel()[:L]]
        out.append(z.mean() / z.std() * np.sqrt(365))
    return [float(v) for v in np.percentile(out, [2.5, 97.5])]


def psr(x, sr0=0.0):
    """Bailey & López de Prado: 진짜 샤프 > sr0(일 단위)일 확률."""
    s = x.mean() / x.std()
    v = 1 - x.skew() * s + (x.kurt() + 2) / 4 * s * s
    return N((s - sr0) * math.sqrt(len(x) - 1) / math.sqrt(v))


def dsr(x, sd_trials, n):
    g = 0.5772156649
    e = sd_trials * ((1 - g) * ppf(1 - 1 / n) + g * ppf(1 - 1 / (n * math.e)))
    return psr(x, e / math.sqrt(365))


def full(s, btc):
    r = s.ret
    m = E.metrics(r)
    mo = (1 + r).groupby([r.index.year, r.index.month]).prod() - 1
    b, t = hac_ols(r.values, btc.loc[r.index].values)
    m.update(cum=float((1 + r).prod() - 1), t=float(r.mean() / r.std() * math.sqrt(len(r))), ci=boot(r), psr=psr(r),
             win=int((mo > 0).sum()), months=len(mo), win_p=binom_p(int((mo > 0).sum()), len(mo)),
             alpha=float(b[0] * 365), alpha_t=float(t[0]), beta=float(b[1]), corr=float(r.corr(btc.loc[r.index])),
             price=float(s.price.mean() * 365), funding=float(s.funding.mean() * 365), cost=float(s.cost.mean() * 365),
             gross=float(s.gross.mean()), turnover=float(s.turnover.mean() * 365))
    return m


def main():
    L = SL.load(['BTC'])
    L = tuple(x.loc[:END] for x in L)
    px, seg, ret, pret, fund = L
    runs = {'spot_perp': SL.spot_perp(L, RULES), 'spot_only': SL.spot_perp(L, RULES, short=False), 'perp': SL.perp_only(L, RULES)}
    # 보유 비중(현물/선물)까지 필요하므로 같은 입력으로 한 번 더
    w = SL.weights(L, RULES).BTC
    tgt = pd.DataFrame({'s': w.clip(0, 1), 'p': w.clip(upper=0)})
    rr = pd.DataFrame({'s': ret.BTC, 'p': pret.BTC})
    ff = pd.DataFrame({'s': 0.0, 'p': fund.BTC.fillna(0.0)})
    sim, hold = E.simulate(tgt, rr, ff, RULES, costs={'s': SL.SPOT, 'p': SL.PERP})
    assert abs(sim.ret - runs['spot_perp'].ret).max() < 1e-12
    btc = ret.BTC
    seg_ = {'full': (START, END), 'hyp': (START, '2023-05-10'), 'hl': (HL0, END), 'hl_nov': (HL0, '2026-11-30')}
    M = {k: {z: full(s.loc[a:b], btc) for z, (a, b) in seg_.items()} for k, s in runs.items()}
    H = {z: {**E.metrics(btc.loc[a:b]), 'cum': float((1 + btc.loc[a:b]).prod() - 1)} for z, (a, b) in seg_.items()}
    # 변형 + 다중시도 보정
    var = {}
    for k, kw in SL.VARIANTS.items():
        s = SL.spot_perp(L, {**RULES, **kw}).ret
        var[k] = {z: {q: E.metrics(s.loc[a:b])[q] for q in ('sharpe', 'cagr', 'mdd')} for z, (a, b) in seg_.items()}
    allsh = {z: [v[z]['sharpe'] for v in var.values()] + [M[k][z]['sharpe'] for k in runs] for z in seg_}
    for z, (a, b) in seg_.items():
        M['spot_perp'][z]['dsr'] = {n: dsr(runs['spot_perp'].ret.loc[a:b], float(np.std(allsh[z], ddof=1)), n) for n in (10, 20, 80)}
    # 최대낙폭 구간
    def ddspan(r):
        eq = (1 + r).cumprod(); d = eq / eq.cummax() - 1; lo = d.idxmin(); pk = eq.loc[:lo].idxmax()
        rec = eq.loc[lo:][eq.loc[lo:] >= eq[pk]]
        return [str(pk.date()), str(lo.date()), str(rec.index[0].date()) if len(rec) else None]
    sp = runs['spot_perp'].ret
    dds = {z: ddspan(sp.loc[a:b]) for z, (a, b) in seg_.items()}
    # 신호 상태별
    sig = E.trend_signal(px, seg, RULES['lookbacks']).BTC
    vol = btc.rolling(RULES['vol_window']).std() * np.sqrt(365)
    sg = sig.shift(1).loc[START:]
    states = []
    for v in (1, 1 / 3, -1 / 3, -1):
        i = sg.index[(sg - v).abs() < .01]
        states.append(dict(score=round(v * 3), share=len(i) / len(sg), w=float(hold.loc[i].sum(axis=1).mean()),
                           btc=float(btc.loc[i].mean() * 365), contrib=float(sp.loc[i].mean() * len(i) / len(sg) * 365),
                           up=float((sp.loc[i] > 0).mean())))
    other = 1 - sum(s['share'] for s in states)
    yr = lambda r: {int(y): float((1 + g).prod() - 1) for y, g in r.loc[START:].groupby(r.loc[START:].index.year)}
    rnd = lambda s, n=8: [None if not np.isfinite(x) else round(float(x), n) for x in s]
    d = px.index
    files = ['config.py', 'engine.py', 'spot_long.py']
    out = dict(
        end=END, start=START, hl0=HL0, start_i=int(d.get_loc(pd.Timestamp(START))), hl_i=int(d.get_loc(pd.Timestamp(HL0))),
        rules={k: (list(v) if isinstance(v, tuple) else v) for k, v in RULES.items()}, cost={'spot': SL.SPOT, 'perp': SL.PERP},
        days=[str(x.date()) for x in d], px=rnd(px.BTC, 2), rs=rnd(btc, 10), rp=rnd(pret.BTC, 10), fu=rnd(fund.BTC, 10), hs=rnd(hold.s), hp=rnd(hold.p),
        tg=rnd(w), sig=rnd(sig, 4), vol=rnd(vol, 6),
        ret=rnd(sim.ret, 10), price=rnd(sim.price, 10), fund=rnd(sim.funding, 10), costd=rnd(sim.cost, 10), so=rnd(runs['spot_only'].ret, 10), pp=rnd(runs['perp'].ret, 10),
        M=M, H=H, var=var, dds=dds, states=states, other=other,
        years={'s': yr(sp), 'o': yr(runs['spot_only'].ret), 'b': yr(btc)},
        sha={f: hashlib.sha256(open(os.path.join(CTA, f), 'rb').read()).hexdigest()[:12] for f in files})
    json.dump(out, open(os.path.join(HERE, 'data.json'), 'w'), ensure_ascii=False, separators=(',', ':'), default=float)
    show = {k: {z: {q: (np.round(v, 3).tolist() if not isinstance(v, dict) else v) for q, v in m.items()} for z, m in x.items()} for k, x in M.items()}
    print(json.dumps(show, ensure_ascii=False, indent=0).replace('\n', ' '))
    print('H', H); print(dds); print(states, other); print(out['years']); print({k: round(v['hl']['sharpe'], 2) for k, v in var.items()})
    tr = (hold.diff().abs() > 0) & False
    print('거래일수/회전', M['spot_perp']['full']['turnover'])


if __name__ == '__main__':
    main()
