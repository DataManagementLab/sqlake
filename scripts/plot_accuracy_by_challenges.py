import attrs
import hydra
import logging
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
    llm_model: str = omegaconf.MISSING


ConfigStore.instance().store(name="config", node=Config)


@hydra.main(version_base=None, config_name="config")
def main(cfg: Config) -> None:
    res_by_challenges = pd.read_csv(get_results_path() / "accuracy_by_challenges.csv", index_col=[0, 1, 2],
                                    header=[0, 1])
    res_by_challenges = res_by_challenges.xs(cfg.dataset, level="dataset", axis=0, drop_level=True)
    res_by_challenges = res_by_challenges.xs(cfg.llm_model, level="llm_model", axis=0, drop_level=True)

    res_by_tables = pd.read_csv(get_results_path() / "accuracy_by_required_tables.csv", index_col=[0, 1, 2],
                                header=[0, 1])
    res_by_tables = res_by_tables.xs(cfg.dataset, level="dataset", axis=0, drop_level=True)
    res_by_tables = res_by_tables.xs(cfg.llm_model, level="llm_model", axis=0, drop_level=True)

    prepare_plt(height=2.2)
    figure, axis = plt.subplots(2, 2, sharex=False, sharey=False)
    figure.subplots_adjust(wspace=0.15, hspace=0.65, left=0.08, top=0.96, bottom=0.2, right=0.995)

    for axis_ix, metric in enumerate(["cell_level_accuracy", "execution_accuracy"]):
        res_by_challenges_m = res_by_challenges[metric]
        for approach_ix, (approach, scores) in enumerate(res_by_challenges_m.iterrows()):
            xticks = [(approach_ix - 1) * 0.27 + ix for ix in range(1, len(scores.index) + 1)]
            axis[axis_ix, 1].bar(
                x=xticks,
                height=scores,
                width=0.22,
                edgecolor=COLOR_BLACK,
                linewidth=LINEWIDTH,
                color=COLOR[approach],
                hatch=HATCH[approach],
                label=TEXT[approach] if axis_ix == 0 else None,
            )
            for xtick, (idx, value) in zip(xticks, scores.items()):
                axis[axis_ix, 1].text(
                    x=xtick,
                    y=value + VALUE_PAD,
                    s=score(value),
                    color=COLOR[approach],
                    ha="center",
                    fontsize=FONT_SIZE_TINY - 1,
                )

            if approach_ix - 1 == 0:
                axis[axis_ix, 1].set_xticks(xticks, labels=scores.index)

        axis[axis_ix, 1].set_xlabel("Number of Query Challenges")
        axis[axis_ix, 1].xaxis.set_label_coords(0.5, -0.25)
        axis[axis_ix, 1].set_xlim((0.5, len(res_by_challenges_m.columns) + 0.5))
        make_score_yaxis(TEXT[metric], axis[axis_ix, 1], True)
        axis[axis_ix, 1].grid(axis="x")

        res_by_tables_m = res_by_tables[metric]
        for approach_ix, (approach, scores) in enumerate(res_by_tables_m.iterrows()):
            xticks = [(approach_ix - 1) * 0.27 + ix for ix in range(1, len(scores.index) + 1)]
            axis[axis_ix, 0].bar(
                x=xticks,
                height=scores,
                width=0.22,
                edgecolor=COLOR_BLACK,
                linewidth=LINEWIDTH,
                color=COLOR[approach],
                hatch=HATCH[approach],
                # label=TEXT[approach] if axis_ix == 0 else None,
            )
            for xtick, (idx, value) in zip(xticks, scores.items()):
                axis[axis_ix, 0].text(
                    x=xtick,
                    y=value + VALUE_PAD,
                    s=score(value),
                    color=COLOR[approach],
                    ha="center",
                    fontsize=FONT_SIZE_TINY - 1,
                )

            if approach_ix - 1 == 0:
                axis[axis_ix, 0].set_xticks(xticks, labels=scores.index)

        axis[axis_ix, 0].set_xlabel("Number of Required Tables")
        axis[axis_ix, 0].xaxis.set_label_coords(0.5, -0.25)
        axis[axis_ix, 0].set_xlim((0.5, len(res_by_tables_m.columns) + 0.5))
        make_score_yaxis(TEXT[metric], axis[axis_ix, 0])
        axis[axis_ix, 0].grid(axis="x")

    # figure.text(x=0.279, y=0.97, s="Number of Required Tables", ha="center", fontweight="semibold", fontsize=FONT_SIZE_LARGE)
    # figure.text(x=0.805, y=0.97, s="Number of Query Challenges", ha="center", fontweight="semibold", fontsize=FONT_SIZE_LARGE)

    figure.legend(
        loc="lower center",
        bbox_to_anchor=(0.5, -0.027),
        ncol=len(res_by_challenges.index.unique()),
    )

    save_plt(get_results_path() / "accuracy_by_challenges.pdf")


if __name__ == "__main__":
    main()
