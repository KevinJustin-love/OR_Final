"""Shared Matplotlib settings for the figures in the course report."""

from functools import cache

from matplotlib import font_manager
import matplotlib.pyplot as plt


BLUE = '#2c6895'
ORANGE = '#bb6d32'
GREEN = '#51765d'
GRAY = '#62686d'


@cache
def chinese_font():
    installed = {font.name for font in font_manager.fontManager.ttflist}
    return next((font for font in ('Microsoft YaHei', 'Noto Sans CJK SC', 'PingFang SC', 'SimHei')
                 if font in installed), None)


def chinese_labels():
    return chinese_font() is not None


def plot_style():
    font = chinese_font()
    return {
        'font.family': [font, 'DejaVu Sans'] if font else ['DejaVu Sans'],
        'font.size': 9,
        'axes.labelsize': 9,
        'axes.titlesize': 9,
        'axes.edgecolor': '#30363a',
        'axes.linewidth': .7,
        'axes.spines.top': False,
        'axes.spines.right': False,
        'axes.axisbelow': True,
        'xtick.labelsize': 8,
        'ytick.labelsize': 8,
        'xtick.major.size': 3,
        'ytick.major.size': 3,
        'xtick.major.width': .65,
        'ytick.major.width': .65,
        'grid.color': '#dbe1e5',
        'grid.linewidth': .6,
        'legend.frameon': False,
        'legend.fontsize': 8,
        'lines.linewidth': 1.2,
        'lines.markersize': 4,
        'figure.facecolor': 'white',
        'axes.facecolor': 'white',
        'savefig.facecolor': 'white',
        # Type 42 expects TrueType outlines. PingFang on macOS uses CFF.
        'pdf.fonttype': 3 if font == 'PingFang SC' else 42,
    }


def save_figure(figure, output_dir, name):
    figure.savefig(output_dir / f'{name}.pdf', metadata={'CreationDate': None})
    figure.savefig(output_dir / f'{name}.png', dpi=240)
    plt.close(figure)
