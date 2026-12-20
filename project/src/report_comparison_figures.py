"""Plot comparisons from the report's archived numerical results."""

import csv
import json

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.ticker import MultipleLocator, PercentFormatter

from report_plot_style import BLUE, GRAY, ORANGE, chinese_labels, plot_style, save_figure


def plot_marginal_savings(study, output_dir):
    scenarios = study['scenarios']
    source_ids = [row['source_id'] for row in scenarios['A']['perturbations']]
    positions = np.arange(len(source_ids))
    chinese = chinese_labels()
    panel_titles = ('(a) 原始场景 A', '(b) 降容场景 B') if chinese else ('(a) Case A', '(b) Case B')
    savings_label = '节省费用（货币单位）' if chinese else 'Savings (cost units)'

    with plt.rc_context(plot_style()):
        figure, axes = plt.subplots(1, 2, sharey=True, figsize=(6.8, 2.8), layout='constrained')
        for axis, case, title, color, marker in zip(
            axes, ('A', 'B'), panel_titles, (BLUE, ORANGE), ('o', 's'), strict=True,
        ):
            by_source = {row['source_id']: row['observed_savings'] for row in scenarios[case]['perturbations']}
            savings = np.array([by_source[source] for source in source_ids])
            extent = max(float(np.ptp(savings)), .05)
            axis.set_xlim(min(savings) - .08 * extent, max(savings) + .47 * extent)
            axis.xaxis.set_major_locator(MultipleLocator(.1))
            axis.set(title=title, xlabel=savings_label)
            axis.grid(axis='x')
            axis.scatter(savings, positions, s=22, marker=marker, color=color, zorder=3)
            for amount, position in zip(savings, positions, strict=True):
                axis.annotate(f'{amount:.4f}', (amount, position), xytext=(6, 0),
                              textcoords='offset points', va='center', fontsize=7.6)

        axes[0].set_yticks(positions, source_ids)
        axes[0].set_ylim(len(positions) - .55, -.45)
        axes[1].tick_params(axis='y', left=False)
        save_figure(figure, output_dir, 'marginal_savings')


def plot_blind_test_by_problem(scores_path, output_dir):
    with scores_path.open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    counts = np.array([[int(row[f'q{item}']) for item in range(1, 5)] for row in rows])
    models = np.array([int(row['models']) for row in rows])
    if set(models) != {4} or np.any((counts < 0) | (counts > models[:, None])):
        raise ValueError('The split-question chart requires counts from zero to four models per question.')

    chinese = chinese_labels()
    topic_field = 'topic_zh' if chinese else 'topic_en'
    row_labels = [f"{row['paper']} {row[topic_field]}\n{total}/{4 * denominator}"
                  for row, total, denominator in zip(rows, counts.sum(axis=1), models, strict=True)]
    question_labels = [f'第 {i} 题' if chinese else f'Q{i}' for i in range(1, 5)]
    pass_label = '通过数' if chinese else 'Passes'
    cmap = ListedColormap(['#f4f6f9', '#e1ebf4', '#bad1e5', '#80a9cb', BLUE])

    with plt.rc_context(plot_style()):
        figure, axis = plt.subplots(figsize=(6.35, 2.55), layout='constrained')
        grid = axis.imshow(counts, cmap=cmap, norm=BoundaryNorm(np.arange(-.5, 5), cmap.N),
                           interpolation='nearest', aspect='auto')
        axis.set_xticks(np.arange(4), question_labels)
        axis.set_yticks(np.arange(len(rows)), row_labels)
        axis.set_xticks(np.arange(-.5, 4), minor=True)
        axis.set_yticks(np.arange(-.5, len(rows)), minor=True)
        axis.grid(which='minor', color='white', linewidth=1.25)
        axis.set_axisbelow(False)
        axis.tick_params(which='both', length=0)
        for spine in axis.spines.values():
            spine.set_visible(False)
        for (row, column), passed in np.ndenumerate(counts):
            axis.text(column, row, f'{passed}/{models[row]}', ha='center', va='center',
                      color='white' if passed == 4 else '#273645')
        scale = figure.colorbar(grid, ax=axis, ticks=np.arange(5), fraction=.045, pad=.035)
        scale.set_label(pass_label)
        scale.outline.set_visible(False)
        save_figure(figure, output_dir, 'advanced_split_scores')


def plot_reserve_pass_rates(results_path, output_dir):
    with results_path.open(encoding='utf-8-sig', newline='') as stream:
        records = list(csv.DictReader(stream))
    tasks = ('JD', 'JT', 'JP')
    by_task = [[row for row in records if row['task'] == task] for task in tasks]
    sample_sizes = np.array([len(rows) for rows in by_task])
    if np.any(sample_sizes == 0):
        raise ValueError('Each reservation case must have at least one recorded outcome.')

    chinese = chinese_labels()
    legend = ('C 模型与解', 'R 重算原矩阵', 'M 只交模型') if chinese else (
        'C  Model and solution', 'R  Reuse C matrix', 'M  Model only',
    )
    rate_label = '严格通过率' if chinese else 'Strict pass rate'
    positions = np.arange(len(tasks))

    with plt.rc_context(plot_style()):
        figure, axis = plt.subplots(figsize=(6.5, 2.75), layout='constrained')
        styles = ((BLUE, '#e3edf5', ''), (GRAY, '#f2f4f6', '...'), (ORANGE, '#f8ede4', '///'))
        width = .22
        for offset, method, label, style in zip((-1, 0, 1), 'CRM', legend, styles, strict=True):
            color, fill, hatch = style
            passes = np.array([sum(row[method] == 'correct' for row in rows) for rows in by_task])
            bars = axis.bar(positions + offset * width, passes / sample_sizes, width=width, label=label,
                            color=fill, edgecolor=color, hatch=hatch, linewidth=.75)
            axis.bar_label(bars, labels=[f'{passed}/{total}' for passed, total in zip(passes, sample_sizes)],
                           padding=3, fontsize=8)
        axis.set(ylim=(0, 1.13), ylabel=rate_label)
        axis.set_xticks(positions, tasks)
        axis.set_yticks(np.linspace(0, 1, 5))
        axis.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        axis.grid(axis='y')
        axis.legend(loc='lower center', bbox_to_anchor=(.5, 1), ncol=3)
        save_figure(figure, output_dir, 'reserve_pass_rates')


def _draw_pairs(axis, left, right, row_labels, legend_labels):
    positions = np.arange(len(row_labels))
    axis.hlines(positions, left, right, color=GRAY, linewidth=1.05, alpha=.65, zorder=2)
    axis.scatter(left, positions, marker='o', color=BLUE, s=25,
                 label=legend_labels[0], zorder=3)
    axis.scatter(right, positions, marker='s', facecolors='none', edgecolors=ORANGE,
                 linewidth=1.05, s=44, label=legend_labels[1], zorder=4)
    axis.set_yticks(positions, row_labels)
    axis.set_ylim(len(positions) - .5, -.5)
    axis.grid(axis='x')
    axis.legend(loc='lower center', bbox_to_anchor=(.5, 1.01), ncol=2)
    return positions


def plot_budget_followup(scores_path, output_dir):
    """Compare correct answers before and after the selective retest."""
    with scores_path.open(encoding='utf-8-sig', newline='') as stream:
        rows = list(csv.DictReader(stream))
    before = [int(row['correct_before']) for row in rows]
    after = [int(row['correct_after']) for row in rows]
    totals = [int(row['questions']) for row in rows]
    if not rows or any(not 0 <= first <= second <= total
                       for first, second, total in zip(before, after, totals, strict=True)):
        raise ValueError('Invalid correct-answer counts in the retest archive.')

    legend = ('补测前', '计入补测后') if chinese_labels() else ('Before retest', 'With retest')
    xlabel = '答对题数' if chinese_labels() else 'Correct answers'
    with plt.rc_context(plot_style()):
        figure, axis = plt.subplots(figsize=(6.4, 2.45), layout='constrained')
        positions = _draw_pairs(axis, before, after, [row['label'] for row in rows], legend)
        for y, first, second, total in zip(positions, before, after, totals, strict=True):
            if first == second:
                axis.annotate(f'{first}/{total}', (first, y), xytext=(8, 0),
                              textcoords='offset points', ha='left', va='center', fontsize=8)
            else:
                axis.annotate(f'{first}/{total}', (first, y), xytext=(-8, 0),
                              textcoords='offset points', ha='right', va='center', fontsize=8)
                axis.annotate(f'{second}/{total}', (second, y), xytext=(8, 0),
                              textcoords='offset points', ha='left', va='center', fontsize=8)
        lower = max(0, min(before) - 2)
        upper = max(totals)
        axis.set(xlim=(lower - .25, upper + 1.25), xlabel=xlabel)
        axis.set_xticks(range(lower, upper + 1))
        save_figure(figure, output_dir, 'output_budget_followup')


def plot_risk_repair_cost(cases_path, output_dir):
    """Compare the cost from each LP matrix with its independently checked cost."""
    archive = json.loads(cases_path.read_text(encoding='utf-8-sig'))
    case = next(row for row in archive['cases']
                if (row['model'], row['task'], row['method']) == ('Qwen Flash', 'JP', 'M'))
    by_rows = {tuple(row['corrected_row_numbers']): row for row in case['variants']}
    selected = [by_rows[rows] for rows in ((), (24, 25), (23, 24, 25))]
    matrix_cost = [row['matrix_objective'] for row in selected]
    checked_cost = [row['recomputed_business_cost'] for row in selected]
    if chinese_labels():
        labels = ('原答卷', '修正第 24、25 行', '修正全部三行')
        legend = ('模型计算费用', '业务回算费用')
        xlabel = '费用（货币单位）'
    else:
        labels = ('Original answer', 'Rows 24 and 25 fixed', 'All three rows fixed')
        legend = ('Matrix objective', 'Recomputed cost')
        xlabel = 'Cost (cost units)'

    with plt.rc_context(plot_style()):
        figure, axis = plt.subplots(figsize=(6.4, 2.3), layout='constrained')
        positions = _draw_pairs(axis, matrix_cost, checked_cost, labels, legend)
        for y, reported, checked in zip(positions, matrix_cost, checked_cost, strict=True):
            reported_text, checked_text = f'{reported:.2f}', f'{checked:.2f}'
            if reported_text != checked_text:
                axis.annotate(reported_text, (reported, y), xytext=(-8, 0),
                              textcoords='offset points', ha='right', va='center', fontsize=8)
            axis.annotate(checked_text, (checked, y), xytext=(8, 0),
                          textcoords='offset points', ha='left', va='center', fontsize=8)
        minimum = min(min(matrix_cost), min(checked_cost))
        maximum = max(max(matrix_cost), max(checked_cost))
        span = maximum - minimum
        axis.set(xlim=(minimum - .22 * span, maximum + .23 * span), xlabel=xlabel)
        axis.xaxis.set_major_locator(MultipleLocator(40))
        save_figure(figure, output_dir, 'risk_repair_cost')
