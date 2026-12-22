# -*- coding: utf-8 -*-
"""
CTA 엔진. t일 종가까지의 정보로 비중 결정 → t+1일 수익률부터 적용(룩어헤드 없음).
비중은 보유 중 가격에 따라 drift하며, band를 벗어날 때만 매매한다.
"""
import numpy as np
import pandas as pd

from config import COST, MAJORS, FALLBACK_FUNDING_DAILY

ANN = 365


def clean_prices(px):
    """
    일별 그리드 정렬. 2일 이상 공백 뒤 거래 재개 = 다른 자산으로 간주
    (예: LUNAUSDT는 2022-05 붕괴 후 새 토큰이 같은 티커를 씀) → segment 번호를 올린다.
    """
    px = px.asfreq('D') if px.index.freq is None else px
    seg = pd.DataFrame(0, index=px.index, columns=px.columns)
    out = px.copy()
    for c in px:
        ok = px[c].dropna().index
        if len(ok) < 2:
            continue
        gap = pd.Series(ok, index=ok).diff().dt.days
        seg[c] = (gap > 2).astype(int).reindex(px.index).fillna(0).cumsum().astype(int)
        out[c] = px[c].ffill(limit=1)
    return out, seg


def returns_of(px, seg):
    r = px / px.shift(1) - 1
    return r.where(seg == seg.shift(1))


def trend_signal(px, seg, lookbacks, min_hist=None):
    """기간별 수익률 부호 평균. min_hist가 있으면 가능한 기간만 사용(짧은 이력용)."""
    parts = []
    for n in lookbacks:
        s = np.sign(px / px.shift(n) - 1)
        parts.append(s.where((seg == seg.shift(n)) & px.notna()))
    total = sum(p.fillna(0) for p in parts)
    count = sum(p.notna().astype(int) for p in parts)
    if min_hist is None:
        return (total / len(parts)).where(count == len(parts))
    need = sum(n <= min_hist for n in lookbacks)
    return (total / count.replace(0, np.nan)).where(count >= max(need, 1))


def monthly_core(dollar_vol, px, n, liq_window, min_hist):
    """매월 첫날, 직전까지의 거래대금 중앙값 상위 n개. '당시' 기준이라 생존편향 없음."""
    med = dollar_vol.rolling(liq_window, min_periods=liq_window).median().shift(1)
    hist = px.notna().rolling(min_hist + 1).sum().shift(1)
    med = med.where((hist >= min_hist) & px.notna())
    member = pd.DataFrame(False, index=px.index, columns=px.columns)
    cur, last = [], None
    for d in px.index:
        if (d.year, d.month) != last:
            row = med.loc[d].dropna()
            cur, last = list(row.nlargest(n).index), (d.year, d.month)
        member.loc[d, cur] = True
    return member


def target_weights(px, seg, ret, member, budget, rules, hip3=()):
    """
    위험기여를 budget대로 나누고, 상관을 반영해 포트폴리오를 목표 변동성에 맞춘다.
    신호 강도(1/3, 1)는 스케일 후 곱하므로 확신이 약하면 위험도 실제로 준다.
    """
    sig = trend_signal(px, seg, rules['lookbacks'])
    for c in hip3:
        sig[c] = trend_signal(px[[c]], seg[[c]], rules['lookbacks'], rules['hip3_min_hist'])[c]
    if rules['long_only']:
        sig = sig.clip(lower=0)
    w = pd.DataFrame(0.0, index=px.index, columns=px.columns)
    vw = rules['vol_window']
    R = ret.values
    S = sig.where(member).values
    B = budget.values
    for i in range(vw, len(px)):
        k = np.where(np.isfinite(S[i]) & (S[i] != 0) & (B[i] > 0))[0]
        if not len(k):
            continue
        win = pd.DataFrame(R[i - vw + 1:i + 1, k])
        sd = win.std(ddof=1, ).values
        good = (win.notna().sum().values >= vw * 0.8) & (sd > 0)
        k, win, sd = k[good], win.loc[:, good], sd[good]
        if not len(k):
            continue
        corr = np.nan_to_num(win.corr().values, nan=0.0)
        np.fill_diagonal(corr, 1.0)
        b = B[i, k]
        risk = np.sign(S[i, k]) * b
        port = np.sqrt(max(risk @ corr @ risk, 1e-12))
        # 상관 추정 오차로 인한 과도한 레버 방지: 분산효과 인정 상한 2.5배
        scale = min(1 / port, 2.5 / b.sum())
        x = scale * np.abs(S[i, k]) * risk * rules['target_vol'] / (sd * np.sqrt(ANN))
        gross = np.abs(x).sum()
        w.iloc[i, k] = x * min(1.0, rules['max_gross'] / gross)
    return w


def simulate(tgt, ret, funding, rules, hip3=(), costs=None):
    """
    일별 시뮬레이션. funding = 롱이 하루에 내는 요율(결측이면 보수적 가정).
    Returns: DataFrame[ret, price, funding, cost, gross, turnover], 보유비중 DataFrame
    """
    cols = list(tgt.columns)
    cost = np.array([COST['hip3'] if c in hip3 else
                     COST['major'] if c in MAJORS else COST['alt'] for c in cols])
    if costs is not None:            # 종목별 편도 비용 직접 지정
        cost = np.array([costs[c] for c in cols])
    cost = cost * rules['cost_mult']
    T = tgt.shift(1 + rules['extra_lag']).fillna(0).values
    R, F = ret.values, funding.reindex(index=tgt.index, columns=cols).values
    held = np.zeros(len(cols))
    rows, hist = [], []
    for i in range(len(tgt)):
        t = T[i]
        trade = (np.abs(t - held) > rules['band'] * np.abs(t)) | (np.sign(t) != np.sign(held))
        new = np.where(trade, t, held)
        dw = np.abs(new - held)
        c = float((dw * cost).sum())
        r = np.nan_to_num(R[i])
        f = F[i]
        f = np.where(np.isfinite(f), f, np.where(new > 0, FALLBACK_FUNDING_DAILY, 0.0))
        p, fu = float(new @ r), float(-(new * f).sum())
        net = max(p + fu - c, -1.0)
        rows.append((net, p, fu, c, np.abs(new).sum(), dw.sum()))
        hist.append(new)
        held = new * (1 + r) / (1 + net) if net > -1 else np.zeros(len(cols))
    out = pd.DataFrame(rows, index=tgt.index,
                       columns=['ret', 'price', 'funding', 'cost', 'gross', 'turnover'])
    return out, pd.DataFrame(hist, index=tgt.index, columns=cols)


def metrics(r):
    r = r.dropna()
    eq = (1 + r).cumprod()
    dd = eq / eq.cummax().clip(lower=1.0) - 1
    under = (dd < 0).astype(int)
    longest = under.groupby((under == 0).cumsum()).sum().max()
    sd = r.std()
    return dict(cagr=eq.iloc[-1] ** (ANN / len(r)) - 1, vol=sd * np.sqrt(ANN),
                sharpe=r.mean() / sd * np.sqrt(ANN) if sd > 0 else 0.0,
                mdd=dd.min(), longest_dd_days=int(longest), days=len(r))


def sharpe_diff_ci(a, b, n=2000, block=30, seed=7):
    """같은 날짜를 블록으로 묶어 재추출한 샤프 차이(b−a)의 90% 구간."""
    X = np.column_stack([a.values, b.values])
    rng, L = np.random.default_rng(seed), len(X)
    k = int(np.ceil(L / block))
    out = []
    for _ in range(n):
        st = rng.integers(0, L, k)
        ix = ((st[:, None] + np.arange(block)) % L).ravel()[:L]
        s = X[ix].mean(0) / X[ix].std(0) * np.sqrt(ANN)
        out.append(s[1] - s[0])
    return tuple(np.percentile(out, [5, 50, 95]))


def sharpe_ci(a, n=2000, block=30, seed=7):
    """단일 수익률의 샤프 90% 구간 (30일 블록 부트스트랩)."""
    x, rng = a.values, np.random.default_rng(seed)
    L, k = len(x), int(np.ceil(len(x) / block))
    out = []
    for _ in range(n):
        ix = ((rng.integers(0, L, k)[:, None] + np.arange(block)) % L).ravel()[:L]
        out.append(x[ix].mean() / x[ix].std() * np.sqrt(ANN))
    return tuple(np.percentile(out, [5, 50, 95]))
