import attrs
import cattrs
import hydra
import json
import logging
import omegaconf
from hydra.core.config_store import ConfigStore

from lib.eval import QueryResultPair
from lib.util import get_data_path

logger = logging.getLogger(__name__)


@attrs.define
class Config:
    dataset: str = omegaconf.MISSING


ConfigStore.instance().store(name="config", node=Config)


@hydra.main(version_base=None, config_name="config")
def main(cfg: Config) -> None:
    dataset_path = get_data_path().joinpath("datasets").joinpath(cfg.dataset)
    lake_path = dataset_path / "benchmark.duckdb"
    with open(lake_path.parent / f"{lake_path.stem}.json", "r", encoding="utf-8") as file:
        examples = json.load(file)
        examples = [cattrs.structure(ex, QueryResultPair) for ex in examples]

    parts = []
    for ex_ix, ex in enumerate(examples, start=1):
        parts.append(f"# Query #{ex_ix}")
        parts.append("## Idealistic Query")
        parts.append(f"```sql\n{ex.idealistic_query}\n```")
        parts.append("## Executable Golden Query")
        parts.append(f"```sql\n{ex.golden_query}\n```")
        parts.append("## Challenge Tags")
        parts.append(", ".join(f"`{tag}`" for tag in ex.difficulty_tags))
        parts.append("## Difficulty")
        parts.append(f"`{ex.difficulty}`")

    markdown = "\n\n".join(parts)

    with open(lake_path.parent / f"{lake_path.stem}.md", "w", encoding="utf-8") as file:
        file.write(markdown)

    logger.info("Done!")


if __name__ == "__main__":
    main()
