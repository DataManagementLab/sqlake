import attrs
import hydra
import logging
import omegaconf
import pandas as pd
from hydra.core.config_store import ConfigStore
from matplotlib import pyplot as plt

from lib.plot import (
    COLOR,
    GRADIENT,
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
    approach: str = "sqlake"  # plot this approach with a solid line
    llm_model: str = omegaconf.MISSING


ConfigStore.instance().store(name="config", node=Config)


@hydra.main(version_base=None, config_name="config")
def main(cfg: Config) -> None:
    results = pd.read_csv(get_results_path() / "retrieval_at_iteration.csv", index_col=[0, 1, 2], header=[0, 1])
    results = results.xs(cfg.dataset, level="dataset", axis=0, drop_level=True)
    results = results.xs(cfg.llm_model, level="llm_model", axis=0, drop_level=True)

    prepare_plt(height=1.15)
    figure, axis = plt.subplots(1, 4, sharex=False, sharey=False)
    figure.subplots_adjust(wspace=0.7, hspace=None, left=0.073, top=0.84, bottom=0.36, right=0.97)

    for score_ix, score_name in enumerate(results.columns.get_level_values(0).unique()):
        results_for_score = results.xs(score_name, axis=1)
        for approach_ix, (approach, results_approach) in enumerate(results_for_score.iterrows()):
            if approach == cfg.approach:
                axis[score_ix].plot(
                    results_approach.index.map(int),
                    results_approach,
                    color=GRADIENT[approach][1],
                    marker=MARKER[approach],
                    mew=1.25,
                    mfc=COLOR[approach],
                    mec=COLOR[approach],
                    label=TEXT[approach] if score_ix == 0 else None,
                )
            else:
                # we need to fill values for later iterations of non-iterative approaches
                results_approach = results_approach.fillna(results_approach.iloc[0])
                (line,) = axis[score_ix].plot(
                    results_approach.index.map(int),
                    results_approach,
                    color=GRADIENT[approach][1],
                    label=TEXT[approach] if score_ix == 0 else None,
                )
                if approach_ix % 2 == 0:
                    line.set_dashes([2.5, 2.5])
                else:
                    line.set_dashes([0, 2.5, 2.5, 0])
        max_x = max(int(it) for it in results_for_score.columns)
        axis[score_ix].set_xlim((1, max_x))
        xticks = [1, 1 + (max_x - 1) * 0.25, 1 + (max_x - 1) * 0.5, 1 + (max_x - 1) * 0.75, max_x]
        xtick_labels = [str(int(xt)) for ix, xt in enumerate(xticks)]
        axis[score_ix].set_xticks(xticks, labels=xtick_labels)
        axis[score_ix].set_xlabel(TEXT["rewriting_iteration"])
        make_score_yaxis(TEXT[score_name], axis[score_ix])
        axis[score_ix].yaxis.set_label_coords(-0.33, 0.5)

    figure.text(x=0.27, y=0.92, s="Required Tables Retrieved", ha="center", fontweight="semibold")
    figure.text(x=0.743, y=0.92, s="Required Tables Used In Translated Query", ha="center", fontweight="semibold")

    figure.legend(
        loc="lower center",
        bbox_to_anchor=(0.5, -0.04),
        ncol=len(results.index.unique()),
    )

    save_plt(get_results_path() / "retrieval_at_iteration.pdf")


if __name__ == "__main__":
    main()
