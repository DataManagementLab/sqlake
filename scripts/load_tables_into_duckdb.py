import attrs
import duckdb
import hydra
import logging
import pandas as pd
import pathlib
import tqdm
from hydra.core.config_store import ConfigStore

logger = logging.getLogger(__name__)


@attrs.define
class Config:
    input: pathlib.Path
    output: pathlib.Path


ConfigStore.instance().store(name="config", node=Config)


@hydra.main(version_base=None, config_name="config")
def main(cfg: Config) -> None:
    with duckdb.connect(database=cfg.output) as conn:
        for table_path in tqdm.tqdm(list(sorted(cfg.input.glob("*.csv"))), "load tables into duckdb"):
            df = pd.read_csv(table_path)  # noqa: F841
            conn.execute(f"CREATE TABLE \"{table_path.stem}\" AS SELECT * FROM df;")
        conn.commit()


if __name__ == "__main__":
    main()
