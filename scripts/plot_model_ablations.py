import attrs
import hydra
import logging
import math
import omegaconf
import pandas as pd
import statistics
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


ConfigStore.instance().store(name="config", node=Config)


@hydra.main(version_base=None, config_name="config")
def main(cfg: Config) -> None:
    results = pd.read_csv(get_results_path() / "model_ablations.csv", index_col=[0, 1, 2], header=[0])
    results = results.xs(cfg.dataset, level="dataset", axis=0, drop_level=True)

    prepare_plt()
    figure, axis = plt.subplots(1, 3, sharex=False, sharey=False)
    figure.subplots_adjust(wspace=0.6, hspace=0.35, left=0.09, top=0.9, bottom=0.28, right=0.99)

    for axis_ix, metric in enumerate(["cell_level_accuracy", "execution_accuracy", "query_cost"]):

        all_xticks = []
        model_xticks = []
        model_labels = []
        res = results[metric]
        for model_ix, model in enumerate(res.index.get_level_values("llm_model").unique()):
            res_model = res.xs(model, level="llm_model", axis=0, drop_level=True)
            xticks = [ix + model_ix * (len(res.index.get_level_values("approach").unique()) + 0.5) for ix in
                      range(1, len(res_model.index) + 1)]
            model_xticks.append(statistics.median(xticks))
            model_labels.append(TEXT[model])
            all_xticks += xticks
            axis[axis_ix].bar(
                x=xticks,
                height=res_model,
                width=0.8,
                edgecolor=COLOR_BLACK,
                linewidth=LINEWIDTH,
                color=res_model.index.map(lambda a: COLOR[a]),
                hatch=res_model.index.map(lambda a: HATCH[a]),
                label=res_model.index.map(lambda a: TEXT[a]) if axis_ix == 0 and model == "gpt-6-luna" else None,
            )
            for xtick, (approach, value) in zip(xticks, res_model.items()):
                axis[axis_ix].text(
                    x=xtick,
                    y=value + VALUE_PAD,
                    s=score(value),
                    color=COLOR[approach],
                    ha="center",
                    fontsize=FONT_SIZE_TINY,
                )

        axis[axis_ix].set_xlim((all_xticks[0] - 0.75, all_xticks[-1] + 0.75))
        axis[axis_ix].set_xticks(model_xticks, labels=model_labels, fontsize=FONT_SIZE - 1)
        if metric in ("execution_accuracy", "cell_level_accuracy"):
            make_score_yaxis(TEXT[metric], axis[axis_ix])
        else:
            plt.ylim((0, math.ceil(res.max())))
            plt.ylabel(TEXT[metric])
        axis[axis_ix].grid(axis="x")

    figure.legend(
        loc="lower center",
        bbox_to_anchor=(0.5, -0.075),
        ncol=len(results.index.get_level_values("approach").unique()),
    )

    save_plt(get_results_path() / "model_ablations.pdf")


if __name__ == "__main__":
    main()
