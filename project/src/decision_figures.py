"""Figures and numerical references for the fixed course networks A, B and C."""
import csv
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.path import Path as Curve
from matplotlib.patches import PathPatch, Rectangle
from matplotlib.ticker import PercentFormatter
import numpy as np

from lane_study import flow_map
from verification import costs_match, verify, OBJECTIVE_TOLERANCE

ROOT = Path(__file__).resolve().parents[1]
INK, TEAL, BLUE, ORANGE = '#17384b', '#086858', '#326794', '#ad451d'


def save(fig, directory, name):
    fig.savefig(directory/f'{name}.pdf', metadata={'CreationDate': None})
    fig.savefig(directory/f'{name}.png', dpi=250)
    plt.close(fig)


def read_rows(name):
    with (ROOT/'evidence'/name).open(encoding='utf-8', newline='') as stream:
        rows = list(csv.DictReader(stream))
    if not rows or not all(r['verified'] == 'True' for r in rows):
        raise ValueError(f'Unverified study: {name}')
    return rows


def layout(amount, height):
    # Node padding is independent of flow. Both panels use the same m³ scale.
    gap = (height - sum(amount)) / (len(amount)-1)
    return np.r_[0, np.cumsum(amount[:-1] + gap)]


def plot_network(out, zh):
    # The order is fixed across panels to reduce crossings and simplify comparison.
    sources = [f'src{i}' for i in (7, 6, 4, 3, 1, 2, 5)]
    users = [f'u{i:02d}' for i in (2, 7, 8, 12, 3, 1, 6, 9, 11, 4, 5, 10)]
    fig, axes = plt.subplots(1, 2, figsize=(8.85, 4.95))
    fig.subplots_adjust(wspace=.058)
    for ax, case, title in zip(axes, 'AB', ('原始容量', '保留 75% 容量') if zh else ('Full capacity', '75% capacity')):
        path = ROOT/f'outputs/{case}/solutions/highs_ds.csv'
        checked = verify(ROOT/('data' if case == 'A' else 'test_cases/B'), path)
        if not checked['passed']:
            raise ValueError(f'Invalid network input for {case}')
        flow = flow_map(path)
        src = {s['source_id']: s for s in checked['sources']}
        usr = {u['user_id']: u for u in checked['users']}
        if set(src) != set(sources) or set(usr) != set(users):
            raise ValueError('The figure layout is for the seven-source, twelve-user study')
        supply = np.array([src[s]['supply_m3'] for s in sources])
        demand = np.array([usr[u]['demand_m3'] for u in users])
        height = 14800
        left, right = layout(supply, height), layout(demand, height)
        pos_l, pos_r = left.copy(), right.copy()
        ax.set(xlim=(-.76, 1.87), ylim=(height+400, -1900))
        ax.axis('off')
        ax.text(-.71, -1510, f'{case}   {title}', fontsize=12, color=INK, va='center')
        ax.text(-.71, -640, '水源     利用率' if zh else 'Source    Use', color=INK, va='center', fontsize=9)
        ax.text(1.05, -640, '用户      供水 m³' if zh else 'User   Supply m³', color=INK, va='center', fontsize=9)
        for i, s in enumerate(sources):
            frac = src[s]['utilization']
            color = TEAL if frac >= 1-1e-7 else BLUE
            y = left[i]+supply[i]/2
            ax.text(-.71, y, s, color=INK, va='center')
            ax.text(-.06, y, f'{frac:.0%}' if frac >= 1-1e-7 else f'{frac:.1%}', color=color, va='center', ha='right')
            ax.add_patch(Rectangle((-.03, left[i]), .03, supply[i], color=color, lw=0))
            for j, u in enumerate(users):
                qty = flow.get((s, u), 0)
                if qty <= 0:
                    continue
                a, b = pos_l[i], pos_r[j]
                vertices = [(0,a), (.45,a), (.55,b), (1,b), (1,b+qty), (.55,b+qty),
                            (.45,a+qty), (0,a+qty), (0,a)]
                ribbon = Curve(vertices, [Curve.MOVETO]+[Curve.CURVE4]*3+[Curve.LINETO]+[Curve.CURVE4]*3+[Curve.CLOSEPOLY])
                ax.add_patch(PathPatch(ribbon, facecolor=color, alpha=.42, lw=0))
                pos_l[i] += qty
                pos_r[j] += qty
        for j, u in enumerate(users):
            entry = usr[u]
            qty = entry['supply_m3']
            y = right[j]+demand[j]/2
            ax.add_patch(Rectangle((1, right[j]), .03, qty, color=INK, lw=0))
            if entry['shortfall_m3'] > 1e-5:
                ax.add_patch(Rectangle((1, right[j]+qty), .03, entry['shortfall_m3'], color=ORANGE, lw=0))
                ax.plot(1.36, y, marker='v', color=ORANGE, ms=4)
            tds = entry['quality']['tds']
            if abs(tds['actual'] - tds['limit']) < 1e-5:
                ax.plot(1.36, y, marker='D', ms=4, color=INK)
            ax.text(1.065, y, u, va='center', color=INK)
            ax.text(1.81, y, f'{qty:.1f}', ha='right', va='center', color=INK)
        np.testing.assert_allclose(pos_l-left, supply, atol=1e-6, rtol=0)
        np.testing.assert_allclose(pos_r-right, [usr[u]['supply_m3'] for u in users], atol=1e-6, rtol=0)
    handles = [Rectangle((0,0),1,1, color=c) for c in (TEAL, BLUE)]
    handles += [plt.Line2D([], [], marker=m, ls='', color=c, ms=5) for m,c in [('D',INK),('v',ORANGE)]]
    labels = (['水源满负荷', '水源有余量', 'TDS 达上限', '用户缺水'] if zh else
              ['At capacity', 'Spare capacity', 'TDS at limit', 'Shortfall'])
    fig.legend(handles, labels, loc='lower center', ncol=4, frameon=False, bbox_to_anchor=(.5,-.006), handlelength=1.2)
    save(fig, out, 'allocation_network')


def plot_outages(rows, out, zh):
    fig, ax = plt.subplots(figsize=(6.5, 2.55), layout='constrained')
    top = rows[:6]
    costs = [float(r['delta_cost']) for r in top]
    labels = [f"{r['source_id']} → {r['user_id']}" + ('  (C)' if int(r['case_c']) else '') for r in top]
    bars = ax.barh(labels, costs, height=.6, color=[ORANGE if int(r['case_c']) else BLUE for r in top])
    ax.bar_label(bars, fmt='%.2f', padding=4, color=INK)
    ax.invert_yaxis()
    ax.set_xlim(0, max(costs)*1.16)
    ax.set_xlabel('相对场景 A 的费用增量（货币单位）' if zh else 'Additional cost relative to A (monetary units)')
    ax.grid(axis='x', alpha=.24)
    ax.set_axisbelow(True)
    save(fig, out, 'lane_outages')


def plot_frontier(rows, out, zh):
    rates = np.array([float(r['worst_rate']) for r in rows])
    extra = np.array([float(r['extra_cost']) for r in rows])
    fig, ax = plt.subplots(figsize=(6.6, 2.95), layout='constrained')
    ax.plot(rates, extra, color=TEAL, lw=1.5, marker='.', ms=3.1)
    ax.set(xlim=(.01, .102), ylim=(-.35, 16))
    ax.set_xticks(np.arange(.01, .101, .01))
    ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.set_xlabel('最高用户缺水率' if zh else 'Worst user shortfall rate')
    ax.set_ylabel('额外费用（货币单位）' if zh else 'Additional cost (monetary units)')
    ax.axhline(0, color=INK, lw=.65)
    ax.grid(alpha=.21)
    for i, offset in [(0,(12,-1)), (np.argmin(abs(rates-.03)), (10,13)),
                      (np.argmin(abs(rates-.05)), (12,14)), (-1,(-8,16))]:
        ax.plot(rates[i], extra[i], 'o', color=ORANGE, ms=5.5, mec='white', mew=.8)
        rate = f'{rates[i]:.2%}' if i == 0 else f'{rates[i]:.1%}'
        ax.annotate(f'{rate}   {extra[i]:.2f}', (rates[i], extra[i]), textcoords='offset points',
                    xytext=offset, ha='right' if i == -1 else 'left', va='center', color=INK,
                    arrowprops={'arrowstyle':'-', 'color':'#758896', 'lw':.7})
    save(fig, out, 'fairness_frontier')


def add_studies(out, font, replacements, cost_b):
    rows = read_rows('lane_outages.csv')
    points = read_rows('fairness_frontier.csv')
    with plt.rc_context({'savefig.bbox':'tight', 'font.size':9.5, 'font.family':['DejaVu Sans',font] if font else ['DejaVu Sans'],
                         'axes.spines.top':False, 'axes.spines.right':False, 'axes.edgecolor':'#9aaeb8',
                         'axes.labelcolor':INK, 'xtick.color':INK, 'ytick.color':INK}):
        plot_network(out, bool(font))
        plot_outages(rows, out, bool(font))
        plot_frontier(points, out, bool(font))
    a, c = [flow_map(ROOT/f'outputs/{case}/solutions/simplex.csv') for case in 'AC']
    rank, = [i+1 for i, row in enumerate(rows) if int(row['case_c'])]
    if not costs_match(float(rows[rank-1]['delta_cost']), float(replacements['C_DELTA'])):
        raise ValueError('Regenerate the outage study for the new case C')
    if not costs_match(float(points[-1]['cost_total']), cost_b):
        raise ValueError('Regenerate the fairness frontier for the new case B')
    increases = sum(float(row['delta_cost']) > OBJECTIVE_TOLERANCE for row in rows)
    cap_cost = {round(float(r['cap']), 9): float(r['extra_cost']) for r in points}
    replacements.update(
        C_FLOW=f"{a['src4','u06']:.1f}", C_RANK=str(rank),
        C_SRC1=f"{c['src1','u06']-a['src1','u06']:.1f}", C_SRC5=f"{c['src5','u06']-a['src5','u06']:.1f}",
        OUTAGES=str(len(rows)), AFFECTED=str(increases), UNCHANGED=str(len(rows)-increases),
        MAX_DELTA=f"{float(rows[0]['delta_cost']):.2f}", CAP_COUNT=str(len(points)),
        CAP_FIVE=f'{cap_cost[.05]:.2f}', CAP_THREE=f'{cap_cost[.03]:.2f}',
        CAP_PREMIUM=f"{float(points[0]['extra_cost'])-cap_cost[.05]:.2f}")
