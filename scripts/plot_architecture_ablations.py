import attrs
import hydra
import logging
import math
import omegaconf
import pandas as pd
from hydra.core.config_store import ConfigStore
from matplotlib import pyplot as plt

from lib.plot import (
    COLOR,
    COLOR_4A,
    COLOR_7A,
    COLOR_11A,
    COLOR_BLACK,
    FONT_SIZE_TINY,
    GRADIENT,
    HATCH,
    LINEWIDTH,
    TEXT,
    VALUE_PAD,
    make_score_yaxis,
    prepare_plt,
    save_plt,
    score,
)
from lib.util import get_results_path

logger = logging.getLogger(__name__)


@attrs.define
class Config:
    dataset: str = omegaconf.MISSING
    approach: str = "sqlake"
    llm_model: str = omegaconf.MISSING


ConfigStore.instance().store(name="config", node=Config)


def idx_to_color(idx):
    (
        sqlake_disable_artifact_deduplication,
        sqlake_constructor_use_ledger,
        sqlake_max_feedback_iterations,
        sqlake_disabled_actions,
    ) = idx
    if sqlake_disable_artifact_deduplication:
        return COLOR_7A
    elif sqlake_constructor_use_ledger:
        return COLOR_11A
    elif sqlake_max_feedback_iterations == 1:
        return COLOR_4A
    elif sqlake_disabled_actions:
        return GRADIENT["sqlake"][3]
    else:
        return COLOR["sqlake"]


def idx_to_hatch(idx):
    (
        sqlake_disable_artifact_deduplication,
        sqlake_constructor_use_ledger,
        sqlake_max_feedback_iterations,
        sqlake_disabled_actions,
    ) = idx
    if sqlake_disable_artifact_deduplication:
        return "ooo"
    elif sqlake_constructor_use_ledger:
        return "/////"
    elif sqlake_max_feedback_iterations == 1:
        return "***"
    elif sqlake_disabled_actions:
        return "+++"
    else:
        return HATCH["sqlake"]


def idx_to_label(idx):
    (
        sqlake_disable_artifact_deduplication,
        sqlake_constructor_use_ledger,
        sqlake_max_feedback_iterations,
        sqlake_disabled_actions,
    ) = idx
    if sqlake_disable_artifact_deduplication:
        return f"{TEXT['sqlake']} (Without Artifact Deduplication)"
    elif sqlake_constructor_use_ledger:
        return f"{TEXT['sqlake']} (With Task Ledger)"
    elif sqlake_max_feedback_iterations == 1:
        return f"{TEXT['sqlake']} (Without Reviewer)"
    elif sqlake_disabled_actions:
        return f"{TEXT['sqlake']} (SQL only)"
    else:
        return TEXT["sqlake"]


def idx_to_idx(idx):
    (
        sqlake_disable_artifact_deduplication,
        sqlake_constructor_use_ledger,
        sqlake_max_feedback_iterations,
        sqlake_disabled_actions,
    ) = idx
    if sqlake_disable_artifact_deduplication:
        return 2
    elif sqlake_constructor_use_ledger:
        return 1
    elif sqlake_max_feedback_iterations == 1:
        return 3
    elif sqlake_disabled_actions:
        return 4
    else:
        return 0


@hydra.main(version_base=None, config_name="config")
def main(cfg: Config) -> None:
    results = pd.read_csv(
        get_results_path() / "architecture_ablations.csv", index_col=[0, 1, 2, 3, 4, 5, 6], header=[0]
    )
    results = results.xs(cfg.dataset, level="dataset", axis=0, drop_level=True)
    results = results.xs(cfg.approach, level="approach", axis=0, drop_level=True)
    results = results.xs(cfg.llm_model, level="llm_model", axis=0, drop_level=True)

    order = sorted(range(len(results)), key=lambda i: idx_to_idx(results.index[i]))
    results = results.iloc[order]

    prepare_plt(height=1.18)
    figure, axis = plt.subplots(1, 3, sharex=False, sharey=False)
    figure.subplots_adjust(wspace=0.6, hspace=0.35, left=0.09, top=0.89, bottom=0.38, right=0.995)

    for axis_ix, metric in enumerate(["cell_level_accuracy", "execution_accuracy", "query_cost"]):
        xticks = list(range(1, len(results.index) + 1))
        axis[axis_ix].bar(
            x=xticks,
            height=results[metric],
            width=0.8,
            edgecolor=COLOR_BLACK,
            linewidth=LINEWIDTH,
            color=results.index.map(idx_to_color),
            hatch=results.index.map(idx_to_hatch),
            label=results.index.map(idx_to_label) if axis_ix == 0 else None,
        )
        for xtick, (idx, value) in zip(xticks, results[metric].items()):
            axis[axis_ix].text(
                x=xtick,
                y=value + VALUE_PAD * (1 if metric != "query_cost" else 0.2),
                s=score(value) if metric != "query_cost" else f"{round(value, 3):0.3f}",
                color=idx_to_color(idx),
                ha="center",
                fontsize=FONT_SIZE_TINY,
            )

        axis[axis_ix].set_xlim((xticks[0] - 0.75, xticks[-1] + 0.75))
        axis[axis_ix].set_xticks([])
        if metric in ("execution_accuracy", "cell_level_accuracy"):
            make_score_yaxis(TEXT[metric], axis[axis_ix])
        else:
            plt.ylim((0, math.ceil(results[metric].max() * 10) / 10))
            plt.ylabel(TEXT[metric])
        axis[axis_ix].grid(axis="x")

    figure.legend(
        loc="lower center",
        bbox_to_anchor=(0.5, -0.055),
        ncol=len(results.index.unique()) // 2,
    )

    save_plt(get_results_path() / "architecture_ablations.pdf")


if __name__ == "__main__":
    main()
