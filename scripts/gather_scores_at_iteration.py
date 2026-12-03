import attrs
import hydra
import logging
import pandas as pd
from hydra.core.config_store import ConfigStore

from lib.eval import scores_at_iteration
from lib.plot import IDX
from lib.util import get_results_path, glob_hydra_runs

logger = logging.getLogger(__name__)


@attrs.define
class Config:
    run_prefix: str = "exacc"
    approach: str = "sqlake"  # only compute scores for this approach


ConfigStore.instance().store(name="config", node=Config)


@hydra.main(version_base=None, config_name="config")
def main(cfg: Config) -> None:
    results = glob_hydra_runs(cfg.run_prefix)

    results["dataset"] = results["config"].apply(lambda c: c["dataset"])
    results["approach"] = results["config"].apply(lambda c: c["approach"])
    results["llm_model"] = results["config"].apply(lambda c: c["llm_model"])
    results.set_index(["dataset", "approach", "llm_model"], inplace=True)

    results = results.xs(cfg.approach, level="approach", drop_level=False)

    results = results["example_results"].apply(pd.DataFrame).apply(scores_at_iteration)

    results.sort_index(level=0, sort_remaining=False, axis=0, inplace=True)
    results.sort_index(level=1, sort_remaining=False, axis=0, inplace=True, key=lambda x: x.map(lambda a: IDX[a]))
    # columns (score, iteration) already sorted

    results.to_csv(get_results_path() / "scores_at_iteration.csv")


if __name__ == "__main__":
    main()
