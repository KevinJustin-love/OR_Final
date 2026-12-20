"""Draw the course-case figures from the original run records."""

import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator, PercentFormatter
import numpy as np

from report_plot_style import BLUE, GRAY, ORANGE, chinese_labels, plot_style, save_figure


def plot_convergence(solutions, output_dir):
    """Compare the full direct and CG Newton iteration traces."""
    if chinese_labels():
        headings = ('(a) 对偶间隙', '(b) 中心邻域')
        y_labels = ('间隙（费用单位）', '邻域比值')
        x_label = '外层步数'
        method_labels = ('直接法', 'CG')
        limit_labels = ('停机阈值', '邻域上限')
    else:
        headings = ('(a) Duality gap', '(b) Central neighborhood')
        y_labels = ('Gap (cost units)', 'Neighborhood ratio')
        x_label = 'Outer iteration'
        method_labels = ('Direct', 'CG')
        limit_labels = ('Stopping tolerance', 'Neighborhood limit')

    with plt.rc_context(plot_style()):
        fig, axes = plt.subplots(1, 2, figsize=(6.9, 2.55), layout='constrained')
        for method, label, color, linestyle, marker, offset in zip(
            ('ipm', 'cg'), method_labels, (BLUE, ORANGE), ('-', '--'), ('o', 's'), (0, 87),
        ):
            trace = solutions['A', method]['trace']
            iterations = [point['iteration'] for point in trace]
            for ax, field in zip(axes, ('gap', 'neighborhood')):
                values = [point[field] for point in trace]
                ax.semilogy(iterations, values, color=color, linestyle=linestyle,
                            marker=marker, markerfacecolor='white', markeredgewidth=.85,
                            markersize=3.1, markevery=(offset, 175), label=label)

        for ax, heading, ylabel, limit, label, anchor in zip(
            axes, headings, y_labels, (1e-6, .25), limit_labels, (.65, .98),
        ):
            ax.set(xlabel=x_label, ylabel=ylabel)
            ax.set_title(heading, loc='left')
            ax.axhline(limit, color=GRAY, linestyle=':', linewidth=.95, zorder=1)
            ax.annotate(label, (anchor, limit), xycoords=('axes fraction', 'data'),
                        xytext=(0, 3), textcoords='offset points', ha='right', color=GRAY,
                        fontsize=8)
            ax.xaxis.set_major_locator(MaxNLocator(5, integer=True))
            ax.grid()
        axes[0].legend(loc='lower left')
        axes[1].set_ylim(top=.65)
        save_figure(fig, output_dir, 'convergence')


def plot_cost_comparison(a, b, output_dir):
    """Compare cost components and their observed increases from A to B."""
    keys = ('withdrawal', 'transfer', 'shortfall')
    costs_a = np.array([a['cost'][key] for key in keys])
    costs_b = np.array([b['cost'][key] for key in keys])
    increments = costs_b - costs_a
    positions = np.arange(len(keys))
    if chinese_labels():
        labels = ('取水费', '输水费', '缺水罚金')
        headings = ('(a) 分项费用', '(b) B 相对 A 的增量')
        x_labels = ('费用单位', '费用单位')
    else:
        labels = ('Withdrawal', 'Transport', 'Shortfall penalty')
        headings = ('(a) Cost by component', '(b) Increase from A to B')
        x_labels = ('Cost units', 'Cost units')

    with plt.rc_context(plot_style()):
        fig, axes = plt.subplots(1, 2, figsize=(6.8, 2.3), sharey=True, layout='constrained',
                                 width_ratios=(1.4, 1))
        comparison, change = axes
        comparison.hlines(positions, costs_a, costs_b, color=GRAY, linewidth=1, zorder=2)
        comparison.scatter(costs_a, positions, marker='o', color=BLUE, s=25, zorder=3, label='A')
        comparison.scatter(costs_b, positions, marker='s', facecolor='white', edgecolor=ORANGE,
                           linewidth=1.1, s=26, zorder=4, label='B')
        comparison.set_yticks(positions, labels)
        comparison.set_ylim(positions[-1] + .52, -.64)
        comparison.set_xlim(-.035 * max(costs_b), 1.10 * max(costs_b))
        comparison.legend(loc='upper center', ncols=2)

        change.axvline(0, color=GRAY, linewidth=.8)
        change.hlines(positions, 0, increments, color=ORANGE, linewidth=1, alpha=.55)
        change.scatter(increments, positions, color=ORANGE, edgecolor='white', linewidth=.4,
                       s=28, zorder=3)
        for increase, y in zip(increments, positions):
            change.annotate(f'{increase:+,.2f}', (increase, y), xytext=(5, 0),
                            textcoords='offset points', va='center', fontsize=8)
        change.set_xlim(min(0, min(increments)) - .035 * max(increments), 1.28 * max(increments))
        change.tick_params(axis='y', left=False)
        for ax, heading, xlabel in zip(axes, headings, x_labels):
            ax.set_title(heading, loc='left')
            ax.set_xlabel(xlabel)
            ax.xaxis.set_major_locator(MaxNLocator(5, integer=True))
            ax.grid(axis='x')
        save_figure(fig, output_dir, 'cost_comparison')


def plot_capacity_thresholds(study, output_dir):
    samples = study['samples']
    capacity = [row['capacity_ratio'] for row in samples]
    shortfall = [np.nan if row['minimum_shortfall_m3'] is None else row['minimum_shortfall_m3']
                 for row in samples]
    thresholds = [study['thresholds'][key] for key in ('minimum_service', 'all_demand')]
    scenario_b = study['scenario_b_check']
    point_b = (scenario_b['capacity_ratio'], scenario_b['minimum_shortfall_m3'])
    if chinese_labels():
        x_label, y_label, b_label = '容量保留比例', '最少缺水量（m³）', '场景 B'
        limit_labels = ('达到最低供水', '满足全部需求')
    else:
        x_label, y_label, b_label = 'Capacity retained', 'Minimum shortfall (m³)', 'Case B'
        limit_labels = ('Minimum service', 'Full demand')

    with plt.rc_context(plot_style()):
        fig, ax = plt.subplots(figsize=(6.35, 2.75), layout='constrained')
        ax.plot(capacity, shortfall, color=BLUE, linewidth=1.3, marker='o', markerfacecolor='white',
                markeredgewidth=.7, markersize=3.1, zorder=3)
        for limit, label in zip(thresholds, limit_labels):
            ax.axvline(limit, color=GRAY, linewidth=.8, linestyle=':', zorder=1)
            ax.annotate(f'{label}\n{limit:.2%}', (limit, .98), xycoords=('data', 'axes fraction'),
                        xytext=(4, 0), textcoords='offset points', va='top', fontsize=8, color=GRAY)
        ax.scatter(*point_b, marker='D', s=27, color=ORANGE, edgecolor='white', linewidth=.6,
                   zorder=4)
        ax.annotate(f'{b_label}  {point_b[0]:.0%}，{point_b[1]:.3f} m³' if chinese_labels()
                    else f'{b_label}  {point_b[0]:.0%}, {point_b[1]:.3f} m³', point_b,
                    xytext=(26, 22), textcoords='offset points', fontsize=9,
                    arrowprops={'arrowstyle': '-', 'color': ORANGE, 'linewidth': .8})
        maximum = np.nanmax(shortfall)
        ax.set(xlim=(capacity[0], capacity[-1] + .004), ylim=(-.035 * maximum, 1.21 * maximum),
               xlabel=x_label, ylabel=y_label)
        ax.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.grid(axis='y')
        save_figure(fig, output_dir, 'capacity_thresholds')


def plot_shortfall_distribution(study, output_dir):
    """Show the change in unmet demand for each user as a pair of observations."""
    baseline = study['baseline']['users']
    balanced_rates = {row['user_id']: row['shortfall_rate'] for row in study['balanced']['users']}
    users = [row['user_id'] for row in baseline]
    before = np.array([row['shortfall_rate'] for row in baseline])
    after = np.array([balanced_rates[user] for user in users])
    positions = np.arange(len(users))
    if chinese_labels():
        x_label, y_label = '用户编号', '缺水率'
        baseline_label, balanced_label = '最低费用方案', '均衡分配方案'
    else:
        x_label, y_label = 'User ID', 'Share of demand unmet'
        baseline_label, balanced_label = 'Lowest cost', 'Balanced allocation'

    with plt.rc_context(plot_style()):
        fig, ax = plt.subplots(figsize=(6.6, 2.55), layout='constrained')
        ax.vlines(positions, before, after, color=GRAY, alpha=.55, linewidth=.85, zorder=2)
        ax.scatter(positions, before, marker='o', color=BLUE, s=24, zorder=3,
                   label=baseline_label)
        ax.scatter(positions, after, marker='s', facecolor='white', edgecolor=ORANGE,
                   linewidth=1.02, s=24, zorder=4, label=balanced_label)
        maximum = max(np.max(before), np.max(after))
        for x, rate in zip(positions, before):
            if rate > 1e-8:
                ax.annotate(f'{rate:.2%}', (x, rate), xytext=(0, 5), textcoords='offset points',
                            color=BLUE, fontsize=8, ha='center')
        ax.set(xlabel=x_label, ylabel=y_label, ylim=(-.04 * maximum, 1.24 * maximum))
        ax.set_xticks(positions, users)
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.grid(axis='y')
        ax.legend(loc='upper left')
        save_figure(fig, output_dir, 'shortfall_distribution')
