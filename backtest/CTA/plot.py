# -*- coding: utf-8 -*-
"""results/daily_returns.csv → results/equity.png (pip install matplotlib)"""
import os
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib import font_manager as fm

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'results')
KO = next((f.name for f in fm.fontManager.ttflist
           if any(k in f.name for k in ('Noto Sans CJK', 'NanumGothic', 'Malgun', 'AppleGothic'))), None)
if KO:
    plt.rcParams['font.family'] = KO
plt.rcParams['axes.unicode_minus'] = False
T = (lambda ko, en: ko) if KO else (lambda ko, en: en)
d = pd.read_csv(os.path.join(OUT, 'daily_returns.csv'), index_col=0, parse_dates=True)
SER = {'A': (T('A BTC만', 'A BTC only'), '#257de0'), 'B': (T('B 코어 5종', 'B Core 5'), '#f47230'),
       'C': (T('C 코어+HIP-3', 'C Core+HIP-3'), '#00b894'), 'BTC_hold': (T('BTC 보유', 'BTC hold'), '#9c9c9c')}


def panel(ax, x, title, log):
    eq = (1 + x).cumprod()
    for k in x:
        ax.plot(eq.index, eq[k], color=SER[k][1], lw=2, label=SER[k][0])
    if log:
        ax.set_yscale('log')
        t = [0.25, 0.5, 1, 2, 4]
        ax.set_yticks(t, [f'{v:g}x' for v in t]); ax.minorticks_off()
    else:
        ax.yaxis.set_major_formatter(lambda v, _: f'{v:.1f}x')
    # 끝 라벨: 겹치면 벌린다
    lo, hi = ax.get_ylim(); tr = ax.transData; h = ax.get_window_extent().height
    pos = sorted((tr.transform((0, eq[k].iloc[-1]))[1], k) for k in x)
    last = -1e9
    for y, k in pos:
        y = max(y, last + 0.055 * h); last = y
        ax.annotate(f'{SER[k][0]}  {eq[k].iloc[-1]:.2f}x', (1.01, (y - ax.get_window_extent().y0) / h),
                    xycoords='axes fraction', va='center', fontsize=9, color='#191919')
    ax.set_title(title, loc='left', fontsize=11, color='#191919')
    ax.grid(axis='y', color='#e6e6e6', lw=.8); ax.set_axisbelow(True)
    ax.tick_params(colors='#666666', length=0, labelsize=9)
    for s in ('top', 'right', 'left'):
        ax.spines[s].set_visible(False)
    ax.legend(frameon=False, fontsize=9, loc='upper left', ncols=len(x.columns), labelcolor='#666666')


fig, ax = plt.subplots(2, 1, figsize=(10, 8), facecolor='white')
fig.subplots_adjust(right=.82, left=.07, top=.94, bottom=.06, hspace=.28)
fig.canvas.draw()
panel(ax[0], d[['A', 'B', 'BTC_hold']], T('전체 기간 2018~2026, 비용·펀딩 차감 (로그축)', 'Full period, net of costs and funding (log scale)'), True)
panel(ax[1], d.loc['2026-01-02':, ['A', 'B', 'C', 'BTC_hold']], T('HIP-3 편입 가능 구간, 2026년', 'HIP-3 window, 2026'), False)
fig.savefig(os.path.join(OUT, 'equity.png'), dpi=200)
