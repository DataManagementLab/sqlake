import attrs
import hydra
import logging
import pandas as pd
from hydra.core.config_store import ConfigStore

from lib.eval import aggregate_scores
from lib.plot import IDX
from lib.util import get_results_path, glob_hydra_runs

logger = logging.getLogger(__name__)


@attrs.define
class Config:
    run_prefix: str = "actionablations"
    approach: str = "sqlake"


ConfigStore.instance().store(name="config", node=Config)


@hydra.main(version_base=None, config_name="config")
def main(cfg: Config) -> None:
    results = glob_hydra_runs(cfg.run_prefix)

    results["dataset"] = results["config"].apply(lambda c: c["dataset"])
    results["approach"] = results["config"].apply(lambda c: c["approach"])
    results["llm_model"] = results["config"].apply(lambda c: c["llm_model"])
    results.set_index(["dataset", "approach", "llm_model"], inplace=True)

    results = results.xs(cfg.approach, level="approach", drop_level=False)

    def extract_disabled_action(c):
        if len(c["sqlake_disabled_actions"]) == 0:
            return None
        elif len(c["sqlake_disabled_actions"]) == 1:
            return c["sqlake_disabled_actions"][0]
        elif c["sqlake_disabled_actions"] == ["search_value", "find_union", "find_join_path", "execute_sql"]:
            return "search_table only"
        elif c["sqlake_disabled_actions"] == ["search_table", "search_value", "find_union", "find_join_path"]:
            return "execute_sql only"
        else:
            assert False

    results["sqlake_disabled_actions"] = results["config"].apply(
        extract_disabled_action
    )
    results.set_index("sqlake_disabled_actions", append=True, inplace=True)

    results = results["example_results"].apply(pd.DataFrame).apply(aggregate_scores)

    results.sort_index(
        key=lambda x: x.map(lambda a: IDX[a] if not pd.isna(a) else -1),
        level=3,
        sort_remaining=False,
        axis=0,
        inplace=True,
    )
    results.sort_index(
        key=lambda x: x.map(lambda a: IDX[a]),
        level=1,
        sort_remaining=False,
        axis=0,
        inplace=True,
    )
    results.sort_index(level=0, sort_remaining=False, axis=0, inplace=True)

    results.to_csv(get_results_path() / "action_ablations.csv")


if __name__ == "__main__":
    main()
