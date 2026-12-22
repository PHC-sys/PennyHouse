# -*- coding: utf-8 -*-
"""엔진 검증. 실행: python backtest/CTA/test_engine.py"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine as E
from config import RULES, COST

IDX = pd.date_range('2020-01-01', periods=900, freq='D')
rng = np.random.default_rng(0)


def world(drift=0.0, n=3, sd=0.03):
    r = rng.normal(drift, sd, (900, n))
    return pd.DataFrame(100 * np.cumprod(1 + r, 0), index=IDX, columns=['BTC', 'ETH', 'X'][:n])


def run(px, **kw):
    rules = {**RULES, **kw}
    p, seg = E.clean_prices(px)
    ret = E.returns_of(p, seg)
    m = p.notna()
    w = E.target_weights(p, seg, ret, m, m / m.shape[1], rules)
    return w, ret, rules


def test_no_lookahead():
    px = world()
    w1, *_ = run(px)
    px2 = px.copy()
    px2.iloc[600:] *= rng.uniform(0.5, 2, (300, 3))
    w2, *_ = run(px2)
    assert np.allclose(w1.iloc[:600], w2.iloc[:600])
    # 체결은 결정 다음 날부터
    w = pd.DataFrame(0.0, index=IDX[:4], columns=['BTC']); w.iloc[1] = 1.0
    r = pd.DataFrame([0.1] * 4, index=IDX[:4], columns=['BTC'])
    s, h = E.simulate(w, r, r * 0, RULES)
    assert h['BTC'].tolist() == [0, 0, 1, 0]


def test_accounting():
    w = pd.DataFrame(1.0, index=IDX[:3], columns=['BTC'])
    r = pd.DataFrame([0, 0.10, 0.0], index=IDX[:3], columns=['BTC'])
    f = pd.DataFrame(0.001, index=IDX[:3], columns=['BTC'])
    s, _ = E.simulate(w, r, f, RULES)
    assert abs(s.ret.iloc[1] - (0.10 - 0.001 - COST['major'])) < 1e-12
    s2, _ = E.simulate(-w, r, f, RULES)           # 숏은 펀딩 수취
    assert abs(s2.funding.iloc[1] - 0.001) < 1e-12
    s3, _ = E.simulate(-w, r, f * np.nan, RULES)  # 결측이면 숏 수취 0
    assert s3.funding.iloc[1] == 0
    assert np.allclose(s.ret, s.price + s.funding - s.cost)


def test_vol_target_and_cap():
    w, ret, rules = run(world(0.004))
    s, h = E.simulate(w, ret, ret * 0, rules)
    v = s.ret.iloc[300:].std() * 365 ** .5
    assert 0.13 < v < 0.27, v
    assert w.abs().sum(axis=1).max() <= rules['max_gross'] + 1e-9


def test_trend_and_noise():
    up, ret, rules = run(world(0.006))
    assert E.metrics(E.simulate(up, ret, ret * 0, rules)[0].ret)['sharpe'] > 1
    dn, ret, rules = run(world(-0.006))
    assert E.metrics(E.simulate(dn, ret, ret * 0, rules)[0].ret)['sharpe'] > 1
    sh = []
    for _ in range(12):
        w, ret, rules = run(world(0))
        sh.append(E.metrics(E.simulate(w, ret, ret * 0, rules)[0].ret)['sharpe'])
    assert abs(np.mean(sh)) < 0.6, sh             # 랜덤워크에서 수익이 나면 버그


def test_ticker_reuse():
    px = world(n=1)
    px.iloc[400:420] = np.nan
    px.iloc[420:] *= 1e5
    p, seg = E.clean_prices(px)
    r = E.returns_of(p, seg)['BTC']
    assert r.max() < 1                            # 재상장 점프가 수익으로 잡히면 안 됨
    sig = E.trend_signal(p, seg, (20, 60, 120))['BTC']
    assert sig.iloc[420:539].isna().all() and sig.iloc[541:].notna().any()


def test_universe_point_in_time():
    px = world()
    dv = pd.DataFrame({'BTC': 9.0, 'ETH': 5.0, 'X': 1.0}, index=IDX)
    dv.loc[IDX[500]:, 'X'] = 99.0
    m = E.monthly_core(dv, px, 2, 90, 120)
    assert not m['X'].iloc[:500].any() and m['X'].iloc[-1]
    assert (m.sum(axis=1) <= 2).all()


if __name__ == '__main__':
    for k, v in list(globals().items()):
        if k.startswith('test_'):
            v(); print('PASS', k)
