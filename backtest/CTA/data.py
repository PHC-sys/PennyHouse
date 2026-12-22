# -*- coding: utf-8 -*-
"""
데이터: 크립토 = 바이낸스 현물 일봉(상장폐지 포함) + 바이낸스 선물 펀딩 아카이브,
비크립토 = Hyperliquid HIP-3 일봉 + 시간당 펀딩. 결과는 cache/에 저장(gitignore).
"""
import io
import os
import re
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'cache')
SPOT = 'https://data-api.binance.vision/api/v3'
ARCH = 'https://data.binance.vision/data/futures/um/monthly/fundingRate'
HL = 'https://api.hyperliquid.xyz/info'
S = requests.Session()

# 스테이블·법정화폐·금·래핑·레버리지 토큰은 추세추종 '코인'이 아님
NOT_COIN = set('''USDC BUSD TUSD USDP PAX USDS USDSB DAI SUSD UST USTC FDUSD USDE USD1 PYUSD XUSD
 BFUSD AEUR EURI EUR GBP AUD TRY BRL RUB NGN UAH BIDR IDRT BKRW BVND ZAR PLN RON ARS MXN COP CZK JPY
 PAXG XAUT WBTC WBETH BETH BNSOL WETH RLUSD U USDQ USDR KRW'''.split())

# 비크립토: (분류명, 티커 정규식). 같은 기초자산이 여러 dex에 있으면 당시 거래대금 큰 쪽 사용
HIP3 = {
    'GOLD': r'^(GOLD|XAU)$', 'SILVER': r'^(SILVER|XAG)$', 'COPPER': r'^COPPER$',
    'OIL': r'^(CL|OIL|USOIL|WTI|WTIOIL)$', 'BRENT': r'^(BRENT|BRENTOIL|UKOIL)$',
    'NATGAS': r'^(NATGAS|NG)$', 'SP500': r'^(SP500|US500|SPX|SPY)$',
    'NASDAQ': r'^(XYZ100|USTECH|US100|NDX|NAS100|QQQ)$',
}


def _get(url, params=None, method='GET', json=None, ok404=False):
    err = None
    for k in range(6):
        try:
            r = S.request(method, url, params=params, json=json, timeout=30)
            if r.status_code == 200:
                return r
            if ok404 and r.status_code == 404:
                return None
            err = f'HTTP {r.status_code}'
            if r.status_code in (403, 451):
                break
        except requests.RequestException as e:
            err = type(e).__name__
        time.sleep(1.5 * 2 ** k)
    raise RuntimeError(f'{url} 수집 실패: {err}')   # 조용히 빠뜨리지 않는다


def _cached(name, fn):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, name + '.pkl')
    if os.path.exists(p):
        return pd.read_pickle(p)
    v = fn()
    pd.to_pickle(v, p)
    return v


def _spot_klines(sym):
    rows, start = [], 0
    while True:
        b = _get(f'{SPOT}/klines', dict(symbol=sym, interval='1d', limit=1000, startTime=start)).json()
        rows += b
        if len(b) < 1000:
            break
        start = b[-1][0] + 1
    if not rows:
        return None
    df = pd.DataFrame(rows).iloc[:, [0, 4, 7]].astype(float)
    df.columns = ['t', 'close', 'dv']
    df.index = pd.to_datetime(df.pop('t'), unit='ms')
    return df[df.dv > 0]


def crypto():
    """→ (종가, 달러 거래대금). 거래 종료된 USDT 페어까지 전부. 진행 중인 오늘 봉 제외."""
    def f():
        info = _get(f'{SPOT}/exchangeInfo').json()['symbols']
        bases = {s['baseAsset'] for s in info}

        def leveraged(b):   # BTCUP/ETHBEAR 등. JUP·SYRUP처럼 우연히 끝나는 코인은 유지
            m = re.match(r'^(.+?)(UP|DOWN|BULL|BEAR)$', b)
            return bool(m) and m.group(1) in bases
        syms = [s['symbol'] for s in info if s['quoteAsset'] == 'USDT'
                and s['baseAsset'] not in NOT_COIN and not leveraged(s['baseAsset'])]
        print(f'  바이낸스 USDT 페어 {len(syms)}개 수집...')
        with ThreadPoolExecutor(6) as ex:
            got = {s[:-4]: d for s, d in zip(syms, ex.map(_spot_klines, syms)) if d is not None}
        px = pd.DataFrame({c: d.close for c, d in got.items()}).sort_index().asfreq('D')
        dv = pd.DataFrame({c: d.dv for c, d in got.items()}).sort_index().asfreq('D')
        today = pd.Timestamp.now('UTC').tz_localize(None).normalize()
        return px[px.index < today], dv[dv.index < today]
    return _cached('crypto', f)


def paxg():
    """보조 검증용: 금 토큰(PAXG) 현물 일봉."""
    def f():
        d = _spot_klines('PAXGUSDT')
        return d[d.index < pd.Timestamp.now('UTC').tz_localize(None).normalize()]
    return _cached('paxg', f)


def binance_funding(coins, end):
    """코인별 일일 펀딩 합계. 아카이브에 없는 날은 NaN(엔진이 보수적 가정 적용)."""
    months = [str(m) for m in pd.period_range('2020-01', end, freq='M')]

    def one(coin):
        def f():
            for name in (coin, '1000' + coin):
                def month(m):
                    r = _get(f'{ARCH}/{name}USDT/{name}USDT-fundingRate-{m}.zip', ok404=True)
                    if r is None:
                        return None
                    z = zipfile.ZipFile(io.BytesIO(r.content))
                    d = pd.read_csv(z.open(z.namelist()[0]))
                    t = pd.to_datetime(d.iloc[:, 0], unit='ms')
                    # t일 00:00 정산분은 전날 보유에 대한 것 → 1초 당겨 전날로 귀속
                    return pd.Series(d.iloc[:, -1].astype(float).values, index=t - pd.Timedelta('1min'))
                with ThreadPoolExecutor(8) as ex:
                    parts = [x for x in ex.map(month, months) if x is not None]
                if parts:
                    return pd.concat(parts).sort_index().resample('D').sum(min_count=1)
            return pd.Series(dtype=float, index=pd.DatetimeIndex([]))
        return _cached(f'funding_{coin}_{end:%Y%m}', f)
    return pd.DataFrame({c: one(c) for c in coins})


def _hl(body):
    return _get(HL, method='POST', json=body).json()


def hip3():
    """→ (종가, 달러 거래대금, 일일펀딩, 심볼→기초자산)."""
    def f():
        found = {}
        for d in _hl({'type': 'perpDexs'}):
            if not d:
                continue
            for u in _hl({'type': 'meta', 'dex': d['name']})['universe']:
                tick = u['name'].split(':')[-1].upper()
                for g, pat in HIP3.items():
                    if re.match(pat, tick):
                        found[u['name']] = g
        px, dv, fd = {}, {}, {}
        now = int(time.time() * 1000)
        t0 = int(pd.Timestamp('2025-09-01').timestamp() * 1000)
        today = pd.Timestamp.now('UTC').tz_localize(None).normalize()
        for s in found:
            c = _hl({'type': 'candleSnapshot', 'req': {'coin': s, 'interval': '1d',
                                                      'startTime': t0, 'endTime': now}})
            if not c:
                continue
            i = pd.to_datetime([x['t'] for x in c], unit='ms')
            cl = pd.Series([float(x['c']) for x in c], index=i)
            vo = pd.Series([float(x['v']) for x in c], index=i)
            keep = (vo > 0) & (i < today)
            px[s], dv[s] = cl[keep], (vo * cl)[keep]
            rows, st = [], c[0]['t']
            while True:
                b = _hl({'type': 'fundingHistory', 'coin': s, 'startTime': st, 'endTime': now})
                rows += b
                if len(b) < 500:
                    break
                st = b[-1]['time'] + 1
                time.sleep(0.15)
            if rows:
                x = pd.Series([float(r['fundingRate']) for r in rows],
                              index=pd.to_datetime([r['time'] for r in rows], unit='ms') - pd.Timedelta('1min'))
                fd[s] = x.resample('D').sum(min_count=1)
        return (pd.DataFrame(px).sort_index().asfreq('D'), pd.DataFrame(dv).sort_index().asfreq('D'),
                pd.DataFrame(fd), {s: g for s, g in found.items() if s in px})
    return _cached('hip3', f)


def hl_funding(coin, start='2023-05-01'):
    """Hyperliquid 시간당 펀딩 → 일 합계. 480시간씩 나눠 동시에 수집."""
    def f():
        t0, now = int(pd.Timestamp(start).timestamp() * 1000), int(time.time() * 1000)
        step = 480 * 3_600_000
        def part(a):
            return _hl({'type': 'fundingHistory', 'coin': coin, 'startTime': a, 'endTime': min(a + step - 1, now)})
        with ThreadPoolExecutor(4) as ex:
            rows = [r for b in ex.map(part, range(t0, now, step)) for r in b]
        x = pd.Series([float(r['fundingRate']) for r in rows],
                      index=pd.to_datetime([r['time'] for r in rows], unit='ms') - pd.Timedelta('1min'))
        return x[~x.index.duplicated()].resample('D').sum(min_count=1)
    return _cached(f'hlfund_{coin}', f)


def hl_daily(coin):
    """Hyperliquid 일봉 → DataFrame[close, dv]. 진행 중인 오늘 봉 제외."""
    def f():
        c = _hl({'type': 'candleSnapshot', 'req': {'coin': coin, 'interval': '1d', 'startTime': 0,
                                                  'endTime': int(time.time() * 1000)}})
        d = pd.DataFrame({'close': [float(x['c']) for x in c], 'v': [float(x['v']) for x in c]},
                         index=pd.to_datetime([x['t'] for x in c], unit='ms'))
        d['dv'] = d.close * d.pop('v')
        return d[d.index < pd.Timestamp.now('UTC').tz_localize(None).normalize()]
    return _cached('hlday_' + re.sub(r'\W', '_', coin), f)


def hl_spot_name(token):
    """현물 토큰명(UBTC 등) → USDC 페어의 캔들 조회용 이름."""
    m = _hl({'type': 'spotMeta'})
    ix = {t['name']: t['index'] for t in m['tokens']}
    return next(u['name'] for u in m['universe'] if u['tokens'] == [ix[token], ix['USDC']])
