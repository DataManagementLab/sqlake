import attrs
import hydra
import logging
import pandas as pd
from hydra.core.config_store import ConfigStore

from lib.eval import retrieval_score_at_iteration
from lib.plot import IDX
from lib.util import get_results_path, glob_hydra_runs

logger = logging.getLogger(__name__)


@attrs.define
class Config:
    run_prefix: str = "exacc"
    approach: str = "sqlake"  # compute all values for this approach, only table recall/retrieval accuracy for others


ConfigStore.instance().store(name="config", node=Config)


@hydra.main(version_base=None, config_name="config")
def main(cfg: Config) -> None:
    results = glob_hydra_runs(cfg.run_prefix)

    results["dataset"] = results["config"].apply(lambda c: c["dataset"])
    results["approach"] = results["config"].apply(lambda c: c["approach"])
    results["llm_model"] = results["config"].apply(lambda c: c["llm_model"])
    results.set_index(["dataset", "approach", "llm_model"], inplace=True)

    all_results_at_iteration = []
    for score_name in (
            "retrieval_recall_at_iteration",
            "retrieval_accuracy_at_iteration",
            "used_tables_recall_at_iteration",
            "used_tables_accuracy_at_iteration",
    ):
        results_approach = results.copy()

        results_approach[score_name] = (
            results_approach["example_results"]
            .apply(pd.DataFrame)
            .apply(lambda df: retrieval_score_at_iteration(df, score_name))
        )

        idx = results_approach.index
        results_score = pd.json_normalize(results_approach[score_name])
        results_score.index = idx

        results_score.columns = pd.MultiIndex.from_product([[score_name], results_score.columns])
        all_results_at_iteration.append(results_score)

    results = pd.concat(all_results_at_iteration, axis=1, sort=False)

    results.sort_index(level=0, sort_remaining=False, axis=0, inplace=True)
    results.sort_index(level=1, sort_remaining=False, axis=0, inplace=True, key=lambda x: x.map(lambda a: IDX[a]))
    results.to_csv(get_results_path() / "retrieval_at_iteration.csv")


if __name__ == "__main__":
    main()
