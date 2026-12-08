"""Places reached in each navigation tour, before and after the Nav2 timeout change (docs/experiments.md N1).

  .venv/bin/python experiments/plot_trials.py        # -> experiments/results/navigation/trials.png
"""
import json
import pathlib

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

NAV = pathlib.Path(__file__).parent / 'results' / 'navigation'
# folder, label, colour (validated categorical slots 1 and 2), marker so that identity never rests on colour
RUNS = (('trials', '20 ms timeout (first run)', '#257de0', 'o'), ('trials_1s', '1 s timeout (rerun)', '#f47230', 's'))
CONDITIONS = (('yielding', 'People give way'), ('non_yielding', 'People do not give way'))


def reached(folder: str, condition: str) -> list:
    """Places truly reached per tour, in seed order: Nav2 succeeded and the robot was within 0.5 m (N1)."""
    return [sum(g['success'] and g['final_error_m'] <= 0.5 for g in json.loads(p.read_text())['trials'])
            for p in sorted((NAV / folder).glob(f'{condition}_seed*.json'))]


def main() -> None:
    fig, axes = plt.subplots(1, 2, figsize=(8, 3.4), sharey=True)
    for ax, (condition, title) in zip(axes, CONDITIONS):
        for i, (folder, label, colour, marker) in enumerate(RUNS):
            values = reached(folder, condition)
            ax.plot([seed + (i - 0.5) * 0.28 for seed in range(len(values))], values, marker, color=colour,
                    markersize=9, linestyle='none', label=label)
        ax.set_title(title, fontsize=11, loc='left')
        ax.set_xticks(range(5), [str(s) for s in range(5)])
        ax.set_xlim(-0.5, 4.5)
        ax.set_ylim(-0.5, 9.5)
        ax.set_yticks(range(0, 10, 3))
        ax.set_xlabel('Tour (goal order seed)')
        ax.grid(axis='y', color='#e5e5e5')
        ax.set_axisbelow(True)
        ax.spines[['top', 'right']].set_visible(False)
    axes[0].set_ylabel('Places reached, of 9')
    fig.legend(*axes[0].get_legend_handles_labels(), loc='lower center', ncols=2, frameon=False)
    fig.tight_layout(rect=(0, 0.09, 1, 1))
    fig.savefig(NAV / 'trials.png', dpi=160)


if __name__ == '__main__':
    main()
