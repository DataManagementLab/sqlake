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

    buckets = [(1, 1), (2, 2), (3, 3), (4, 4), (5, 100)]
    bucket_names = [f"{left}-{right}" if left != right else f"{left}" for left, right in buckets[:-1]] + [
        f"≥{buckets[-1][0]}"]
    results_by_challenges = []
    for (left, right), name in zip(buckets, bucket_names, strict=True):
        results_n = (
            results["example_results"]
            .apply(pd.DataFrame)
            .apply(
                lambda df: df[(left <= df["difficulty_tags"].apply(len)) & (df["difficulty_tags"].apply(len) <= right)])
        )
        results_n = results_n.apply(aggregate_scores)
        columns = results_n.columns
        results_n.columns = pd.MultiIndex.from_product([results_n.columns, [name]])
        results_n.columns.set_names(["score", "num_challenges"], inplace=True)
        results_by_challenges.append(results_n)

    results = pd.concat(results_by_challenges, axis=1)
    results = results.reindex(columns=columns, level=0)

    results.sort_index(level=0, sort_remaining=False, axis=0, inplace=True)
    results.sort_index(level=1, sort_remaining=False, axis=0, inplace=True, key=lambda x: x.map(lambda a: IDX[a]))
    # columns (score, num challenges) already sorted

    results.to_csv(get_results_path() / "accuracy_by_challenges.csv")


if __name__ == "__main__":
    main()
