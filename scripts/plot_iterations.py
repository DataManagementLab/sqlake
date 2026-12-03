import attrs
import hydra
import logging
import math
import numpy as np
import omegaconf
import pandas as pd
from hydra.core.config_store import ConfigStore
from matplotlib import pyplot as plt

from lib.plot import (
    COLOR,
    COLOR_BLACK,
    FONT_SIZE_TINY,
    HATCH,
    LINEWIDTH,
    MARKER,
    TEXT,
    make_score_yaxis,
    prepare_plt,
    save_plt,
)
from lib.util import get_results_path

logger = logging.getLogger(__name__)


@attrs.define
class Config:
    dataset: str = omegaconf.MISSING
    approach: str = "sqlake"  # only plot action calls for this approach
    llm_model: str = omegaconf.MISSING


ConfigStore.instance().store(name="config", node=Config)


@hydra.main(version_base=None, config_name="config")
def main(cfg: Config) -> None:
    num_iterations = pd.read_csv(get_results_path() / "num_iterations.csv", index_col=[0, 1, 2], header=0)
    num_iterations = num_iterations.loc[cfg.dataset, cfg.approach, cfg.llm_model]

    scores_at_iteration = pd.read_csv(get_results_path() / "scores_at_iteration.csv", index_col=[0, 1, 2],
                                      header=[0, 1])
    scores_at_iteration = scores_at_iteration.loc[cfg.dataset, cfg.approach, cfg.llm_model]

    prepare_plt()
    figure, axis = plt.subplots(1, 3, sharex=False, sharey=False)
    figure.subplots_adjust(wspace=0.55, hspace=None, left=0.072, top=0.874, bottom=0.25, right=0.987)

    axis[0].bar(
        x=num_iterations.index.map(int),
        height=num_iterations,
        width=0.65,
        edgecolor=COLOR_BLACK,
        linewidth=LINEWIDTH,
        color=COLOR[cfg.approach],
        hatch=HATCH[cfg.approach],
    )
    for xtick, count in num_iterations.items():
        axis[0].text(
            x=int(xtick),
            y=count + 2,
            s=str(int(count if not np.isnan(count) else 0)),
            color=COLOR[cfg.approach],
            ha="center",
            fontsize=FONT_SIZE_TINY,
        )

    xticks = list(range(1, num_iterations.index.map(int).max() + 1))
    axis[0].set_xlim((xticks[0] - 0.5, xticks[-1] + 0.5))
    axis[0].set_xticks(xticks, labels=[str(xtick) for xtick in xticks])
    axis[0].set_xlabel(TEXT["num_iterations"])
    axis[0].xaxis.set_label_coords(0.5, -0.25)
    max_y = math.ceil(num_iterations.max() * 1.2 / 10) * 10
    axis[0].set_ylim((0, max_y))
    yticks = [0, max_y * 0.25, max_y * 0.5, max_y * 0.75, max_y]
    ytick_labels = [
        (str(round(yt)) if round(yt) == yt else str(yt)) if ix % 2 == 0 else "" for ix, yt in enumerate(yticks)
    ]
    axis[0].set_yticks(yticks, labels=ytick_labels)
    axis[0].set_ylabel(TEXT["num_queries"])
    axis[0].grid(axis="x")

    axis[0].legend(
        loc="lower center",
        bbox_to_anchor=(0.42, -0.75),
        ncol=2,
    )

    for axis_ix, score in enumerate(["cell_level_accuracy", "execution_accuracy"], start=1):
        score_at_iteration = scores_at_iteration[score]
        score_at_iteration.index = [int(idx) + 1 for idx in score_at_iteration.index]  # iterations counting from 0

        axis[axis_ix].plot(
            score_at_iteration.index,  # iteration starts counting from 0
            score_at_iteration,
            color=COLOR[cfg.approach],
            marker=MARKER[cfg.approach],
            mew=1.25,
            mfc=COLOR[cfg.approach],
            mec=COLOR[cfg.approach],
        )
        max_x = max(int(it) for it in score_at_iteration.index)
        axis[axis_ix].set_xlim((1, max_x))
        xticks = [1, 1 + (max_x - 1) * 0.25, 1 + (max_x - 1) * 0.5, 1 + (max_x - 1) * 0.75, max_x]
        xtick_labels = [str(int(xt)) for ix, xt in enumerate(xticks)]
        axis[axis_ix].set_xticks(xticks, labels=xtick_labels)
        axis[axis_ix].set_xlabel(TEXT["rewriting_iteration"])
        axis[axis_ix].xaxis.set_label_coords(0.5, -0.25)
        make_score_yaxis(TEXT[score], axis[axis_ix])

    save_plt(get_results_path() / "iterations.pdf")


if __name__ == "__main__":
    main()
