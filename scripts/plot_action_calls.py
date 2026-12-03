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
    FONT_SIZE,
    FONT_SIZE_TINY,
    HATCH,
    LINEWIDTH,
    TEXT,
    prepare_plt,
    save_plt,
    score,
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
    action_calls = pd.read_csv(get_results_path() / "action_calls.csv", index_col=[0, 1, 2], header=0)
    action_calls = action_calls.loc[cfg.dataset, cfg.approach, cfg.llm_model]

    action_calls_at_iteration = pd.read_csv(
        get_results_path() / "action_calls_at_iteration.csv", index_col=[0, 1, 2], header=[0, 1]
    )
    action_calls_at_iteration = action_calls_at_iteration.loc[cfg.dataset, cfg.approach, cfg.llm_model]
    ordered_index = action_calls_at_iteration.index.get_level_values(1).unique()  # keep order when unstacking
    action_calls_at_iteration = action_calls_at_iteration.unstack(level=0).reindex(index=ordered_index)
    action_calls_at_iteration = action_calls_at_iteration.map(lambda v: 0 if np.isnan(v) else v)

    prepare_plt()
    figure, axis = plt.subplots(1, 2, sharex=False, sharey=False, width_ratios=(1.5, 1))
    figure.subplots_adjust(wspace=0.28, hspace=None, left=0.08, top=0.95, bottom=0.28, right=0.995)

    xticks = list(range(1, len(action_calls.index) + 1))

    axis[0].bar(
        x=xticks,
        height=action_calls,
        width=0.65,
        edgecolor=COLOR_BLACK,
        linewidth=LINEWIDTH,
        color=action_calls.index.map(lambda ac: COLOR[ac]),
        hatch=action_calls.index.map(lambda ac: HATCH[ac]),
    )
    for xtick, (action, count) in zip(xticks, action_calls.items()):
        axis[0].text(
            x=xtick,
            y=count + 0.3,
            s=score(count),
            color=COLOR[action],
            ha="center",
            fontsize=FONT_SIZE_TINY,
        )
    axis[0].set_xlim((xticks[0] - 0.5, xticks[-1] + 0.5))
    axis[0].set_xticks(
        xticks,
        labels=action_calls.index.map(lambda a: "\n".join(TEXT[a].split("_"))),
        fontsize=FONT_SIZE - 1,
    )
    max_y = math.ceil(action_calls.max() * 1.1)
    axis[0].set_ylim((0, max_y))
    yticks = [0, max_y * 0.25, max_y * 0.5, max_y * 0.75, max_y]
    ytick_labels = [
        (str(round(yt)) if round(yt) == yt else str(yt)) if ix % 2 == 0 else "" for ix, yt in enumerate(yticks)
    ]
    axis[0].set_yticks(yticks, labels=ytick_labels)
    axis[0].set_ylabel(TEXT["calls_per_query"])
    axis[0].grid(axis="x")

    bottoms = np.zeros(len(action_calls_at_iteration.columns))
    for action, results_action in action_calls_at_iteration.iterrows():
        axis[1].bar(
            x=results_action.index.map(int),
            height=results_action,
            bottom=bottoms,
            width=0.65,
            edgecolor=COLOR_BLACK,
            linewidth=LINEWIDTH,
            color=COLOR[action],
            hatch=HATCH[action],
        )
        bottoms += np.array(results_action)
    max_x = max(int(it) for it in action_calls_at_iteration.columns)
    axis[1].set_xlim((0.5, max_x + 0.5))
    xticks = list(range(1, max_x + 1))
    xtick_labels = [str(round(xt)) for xt in xticks]
    axis[1].set_xticks(xticks, labels=xtick_labels)
    axis[1].set_xlabel(TEXT["rewriting_iteration"])
    max_y = math.ceil(action_calls_at_iteration.sum(axis=0).max() * 1.1)
    axis[1].set_ylim((0, max_y))
    yticks = [0, max_y * 0.25, max_y * 0.5, max_y * 0.75, max_y]
    ytick_labels = [
        (str(round(yt)) if round(yt) == yt else str(yt)) if ix % 2 == 0 else "" for ix, yt in enumerate(yticks)
    ]
    axis[1].set_yticks(yticks, labels=ytick_labels)
    axis[1].set_ylabel(TEXT["calls_per_iteration"])
    axis[1].grid(axis="x")

    save_plt(get_results_path() / "action_calls.pdf")


if __name__ == "__main__":
    main()
