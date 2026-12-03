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
    run_prefix: str = "modelablations"


ConfigStore.instance().store(name="config", node=Config)


@hydra.main(version_base=None, config_name="config")
def main(cfg: Config) -> None:
    results = glob_hydra_runs(cfg.run_prefix)

    results["dataset"] = results["config"].apply(lambda c: c["dataset"])
    results["approach"] = results["config"].apply(lambda c: c["approach"])
    results["llm_model"] = results["config"].apply(lambda c: c["llm_model"])
    results.set_index(["dataset", "approach", "llm_model"], inplace=True)

    results_d = results["example_results"].apply(pd.DataFrame).apply(aggregate_scores)
    columns = results_d.columns
    results_d.columns.set_names(["score"])
    results = results_d
    results = results.reindex(columns=columns, level=0)

    results.sort_index(level=0, sort_remaining=False, axis=0, inplace=True)
    results.sort_index(level=1, sort_remaining=False, axis=0, inplace=True, key=lambda x: x.map(lambda a: IDX[a]))
    results.sort_index(level=2, sort_remaining=False, axis=0, inplace=True, key=lambda x: x.map(lambda a: IDX[a]))

    # columns (score) already sorted

    results.to_csv(get_results_path() / "model_ablations.csv")


if __name__ == "__main__":
    main()
