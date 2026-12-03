import attrs
import hydra
import logging
from hydra.core.config_store import ConfigStore

from lib.benchmark.queries import load_queries, queries_to_sql, sql_to_queries
from lib.util import get_benchmark_path

logger = logging.getLogger(__name__)


@attrs.define
class Config:
    pass


ConfigStore.instance().store(name="config", node=Config)


@hydra.main(version_base=None, config_name="config")
def main(cfg: Config) -> None:
    queries_path = get_benchmark_path() / "generated_queries.jsonl"
    queries = load_queries(queries_path)

    sql = queries_to_sql(queries)
    parsed_queries, _ = sql_to_queries(sql, None)
    for q, u in zip(queries, parsed_queries, strict=True):
        assert q.idealistic_query == u.idealistic_query
        assert q.golden_query == u.golden_query

    sql_path = get_benchmark_path() / "generated_queries.sql"
    sql_path.write_text(sql, encoding="utf-8")

    logger.info("Done!")


if __name__ == "__main__":
    main()
