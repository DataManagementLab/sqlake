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
    FONT_SIZE_LARGE,
    FONT_SIZE_SMALL,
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
    dataset_qcpdb: str = "dataset_qcpdb_eval"
    llm_model: str = omegaconf.MISSING


ConfigStore.instance().store(name="config", node=Config)


@hydra.main(version_base=None, config_name="config")
def main(cfg: Config) -> None:
    results = pd.read_csv(get_results_path() / "accuracy_by_difficulty.csv", index_col=[0, 1, 2], header=[0, 1])
    results = results.xs(cfg.dataset, level="dataset", axis=0, drop_level=True)
    results = results.xs(cfg.llm_model, level="llm_model", axis=0, drop_level=True)

    results_qcpdb = pd.read_csv(get_results_path() / "accuracy_on_qcpdb.csv", index_col=[0, 1, 2], header=[0])
    results_qcpdb = results_qcpdb.xs(cfg.dataset_qcpdb, level="dataset", axis=0, drop_level=True)
    results_qcpdb = results_qcpdb.xs(cfg.llm_model, level="llm_model", axis=0, drop_level=True)

    prepare_plt(height=2)
    figure, axis = plt.subplots(2, 2, sharex=False, sharey=False, width_ratios=[1.0, 4])
    figure.subplots_adjust(wspace=0.125, hspace=0.55, left=0.08, top=0.92, bottom=0.15, right=0.995)

    for axis_ix, metric in enumerate(["cell_level_accuracy", "execution_accuracy"]):
        res = results.xs(metric, level="score", axis=1, drop_level=True)
        all_xticks = []
        all_xtick_labels = []
        for difficulty_ix, difficulty in enumerate(res.columns):
            res_for_difficulty = res.xs(difficulty, axis=1)
            num_values = len(res_for_difficulty.index)
            partition_offset = 1 + difficulty_ix * (num_values + 0.5) + (0.5 if difficulty_ix > 0 else 0)
            xticks_partition = [partition_offset + ix for ix in range(num_values)]
            all_xticks += xticks_partition
            xtick_labels = [""] * num_values
            xtick_labels[num_values // 2] = TEXT[difficulty]
            all_xtick_labels += xtick_labels
            axis[axis_ix, 1].bar(
                x=xticks_partition,
                height=res_for_difficulty,
                width=0.85,
                edgecolor=COLOR_BLACK,
                linewidth=LINEWIDTH,
                color=res_for_difficulty.index.map(lambda a: COLOR[a]),
                hatch=res_for_difficulty.index.map(lambda a: HATCH[a]),
                label=res_for_difficulty.index.map(lambda a: TEXT[a]) if difficulty_ix == 0 and axis_ix == 0 else None,
            )
            for xtick, (approach, value) in zip(xticks_partition, res_for_difficulty.items()):
                axis[axis_ix, 1].text(
                    x=xtick,
                    y=value + VALUE_PAD,
                    s=score(value),
                    color=COLOR[approach],
                    ha="center",
                    fontsize=FONT_SIZE_TINY,
                )
        axis[axis_ix, 1].set_xlim((all_xticks[0] - 0.75, all_xticks[-1] + 0.75))
        axis[axis_ix, 1].set_xticks(all_xticks, labels=all_xtick_labels, fontsize=FONT_SIZE_SMALL)
        make_score_yaxis(TEXT[metric], axis[axis_ix, 1], True)
        axis[axis_ix, 1].grid(axis="x")

        res_qcpdb = results_qcpdb.xs(metric, axis=1, drop_level=True)
        num_values = len(res_qcpdb.index)
        xticks = list(range(num_values))
        xtick_labels = [""] * num_values
        xtick_labels[num_values // 2] = "All Queries"
        axis[axis_ix, 0].bar(
            x=xticks,
            height=res_qcpdb,
            width=0.85,
            edgecolor=COLOR_BLACK,
            linewidth=LINEWIDTH,
            color=res_qcpdb.index.map(lambda a: COLOR[a]),
            hatch=res_qcpdb.index.map(lambda a: HATCH[a]),
        )
        for xtick, (approach, value) in zip(xticks, res_qcpdb.items()):
            axis[axis_ix, 0].text(
                x=xtick,
                y=value + VALUE_PAD,
                s=score(value),
                color=COLOR[approach],
                ha="center",
                fontsize=FONT_SIZE_TINY,
            )
        axis[axis_ix, 0].set_xlim((xticks[0] - 1, xticks[-1] + 1))
        axis[axis_ix, 0].set_xticks(xticks, labels=xtick_labels, fontsize=FONT_SIZE_SMALL)
        make_score_yaxis(TEXT[metric], axis[axis_ix, 0])
        axis[axis_ix, 0].grid(axis="x")

    figure.text(x=0.1635, y=0.95, s="QCP-DB Dataset", ha="center", fontweight="semibold", fontsize=FONT_SIZE_LARGE)
    figure.text(x=0.655, y=0.95, s="IdealisticSQLBench", ha="center", fontweight="semibold", fontsize=FONT_SIZE_LARGE)
    figure.text(x=0.1635, y=0.475, s="QCP-DB Dataset", ha="center", fontweight="semibold", fontsize=FONT_SIZE_LARGE)
    figure.text(x=0.655, y=0.475, s="IdealisticSQLBench", ha="center", fontweight="semibold", fontsize=FONT_SIZE_LARGE)

    figure.legend(
        loc="lower center",
        bbox_to_anchor=(0.5, -0.03),
        ncol=len(results.index.unique()),
    )

    save_plt(get_results_path() / "accuracy_by_difficulty_with_qcpdb.pdf")


if __name__ == "__main__":
    main()
