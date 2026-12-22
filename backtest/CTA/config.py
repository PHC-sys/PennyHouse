# -*- coding: utf-8 -*-
"""크립토 CTA 백테스트 — 규칙·비용·합격선. 결과를 보기 전에 고정한 값."""

RULES = dict(
    lookbacks=(20, 60, 120),  # 추세 신호 = 각 기간 수익률 부호의 평균
    vol_window=60,            # 변동성·상관 추정 기간(일)
    target_vol=0.20,          # 연 변동성 목표
    max_gross=2.0,            # 총 레버리지 상한
    band=0.20,                # 목표 대비 이만큼 벗어나야 매매
    n_core=5,                 # 코어 종목 수 (매월 '그 당시' 거래대금 순)
    liq_window=90,            # 코어 유동성 측정 기간(중앙값)
    hip3_budget=0.30,         # C: 비크립토 위험 비중
    hip3_min_adv=10e6,        # C: 30일 중앙값 거래대금 하한($)
    hip3_min_hist=60,         # C: 최소 상장 일수
    extra_lag=0,              # 체결 추가 지연(일)
    cost_mult=1.0,
    long_only=False,
)

# 편도 비용 = 테이커 수수료 + 슬리피지 (가정치)
COST = {'major': 0.00045 + 0.0003, 'alt': 0.00045 + 0.0008, 'hip3': 0.0009 + 0.0010}
MAJORS = {'BTC', 'ETH'}

# 펀딩 실데이터가 없는 구간: 롱은 연 10.95% 지불, 숏은 수취 0 (양쪽 모두 불리하게)
FALLBACK_FUNDING_DAILY = 0.0003

START = '2018-01-01'

# 합격선
PASS = dict(min_sharpe=0.7, max_dd_vs_btc=0.5, robust_sharpe=0.5, robust_share=0.8)
