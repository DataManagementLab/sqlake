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
    run_prefix: str = "exacc"


ConfigStore.instance().store(name="config", node=Config)


@hydra.main(version_base=None, config_name="config")
def main(cfg: Config) -> None:
    results = glob_hydra_runs(cfg.run_prefix)

    results["dataset"] = results["config"].apply(lambda c: c["dataset"])
    results["approach"] = results["config"].apply(lambda c: c["approach"])
    results["llm_model"] = results["config"].apply(lambda c: c["llm_model"])
    results.set_index(["dataset", "approach", "llm_model"], inplace=True)

    results_difficulty = []
    for difficulty in ("all", "easy", "medium", "hard"):
        results_d = (
            results["example_results"]
            .apply(pd.DataFrame)
            .apply(lambda df: df[df["difficulty"] == difficulty] if difficulty != "all" else df)
            .apply(aggregate_scores)
        )
        columns = results_d.columns
        results_d.columns = pd.MultiIndex.from_product([results_d.columns, [difficulty]])
        results_d.columns.set_names(["score", "difficulty"], inplace=True)
        results_difficulty.append(results_d)

    results = pd.concat(results_difficulty, axis=1)
    results = results.reindex(columns=columns, level=0)

    results.sort_index(level=0, sort_remaining=False, axis=0, inplace=True)
    results.sort_index(level=1, sort_remaining=False, axis=0, inplace=True, key=lambda x: x.map(lambda a: IDX[a]))
    # columns (score, difficulty) already sorted

    results.to_csv(get_results_path() / "accuracy_by_difficulty.csv")


if __name__ == "__main__":
    main()
