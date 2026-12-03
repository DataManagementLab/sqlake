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
    approach: str = "sqlake"  # only plot action calls for this approach
    llm_model: str = omegaconf.MISSING
    score: str = "execution_accuracy"


ConfigStore.instance().store(name="config", node=Config)


@hydra.main(version_base=None, config_name="config")
def main(cfg: Config) -> None:
    results = pd.read_csv(get_results_path() / "action_ablations.csv", index_col=[0, 1, 2, 3], header=0)
    results = results.loc[cfg.dataset, cfg.approach, cfg.llm_model]

    prepare_plt()
    plt.subplots_adjust(left=0.09, top=0.92, bottom=0.24, right=0.995)

    xticks = [1] + [x + 2.5 for x in range(len(results.index) - 1)]

    def determine_color(sqlake_disabled_action):
        if pd.isna(sqlake_disabled_action):
            return COLOR[cfg.approach]
        else:
            return COLOR[sqlake_disabled_action]

    def determine_hatch(sqlake_disabled_action):
        if pd.isna(sqlake_disabled_action) or sqlake_disabled_action == "ALL_ACTIONS_DISABLED":
            return HATCH[cfg.approach]
        else:
            return HATCH[sqlake_disabled_action]

    def determine_xtick_label(sqlake_disabled_action):
        if pd.isna(sqlake_disabled_action):
            return TEXT[cfg.approach]
        elif "only" in sqlake_disabled_action:
            sqlake_disabled_action = sqlake_disabled_action.replace("only", "").strip()
            return f"only\n{'\n'.join(TEXT[sqlake_disabled_action].split('_'))}"
        else:
            return f"w/out\n{'\n'.join(TEXT[sqlake_disabled_action].split('_'))}"

    plt.bar(
        x=xticks,
        height=results[cfg.score],
        width=0.55,
        edgecolor=COLOR_BLACK,
        linewidth=LINEWIDTH,
        color=results.index.map(determine_color),
        hatch=results.index.map(determine_hatch),
    )
    for xtick, (sqlake_disabled_action, value) in zip(xticks, results[cfg.score].items()):
        plt.text(
            x=xtick,
            y=value + VALUE_PAD,
            s=score(value),
            color=determine_color(sqlake_disabled_action),
            ha="center",
            fontsize=FONT_SIZE_TINY,
        )
    plt.xlim((xticks[0] - 0.75, xticks[-1] + 0.75))
    plt.xticks(xticks, labels=results.index.map(determine_xtick_label), fontsize=FONT_SIZE_TINY + 1)

    make_score_yaxis(TEXT[cfg.score])
    plt.grid(axis="x")

    save_plt(get_results_path() / "action_ablations.pdf")


if __name__ == "__main__":
    main()
