import attrs
import cattrs
import collections
import hydra
import json
import logging
import random
import shutil
from hydra.core.config_store import ConfigStore

from lib import llms
from lib.benchmark.lakes import AnnotatedTable, load_annotated_tables
from lib.benchmark.queries import (
    annotate_queries,
    check_queries,
    execute_golden_queries,
    filter_golden_queries,
    sql_to_queries,
    summarize_warnings,
)
from lib.eval import DifficultyTag, QueryResultPair
from lib.util import get_benchmark_path, get_data_path

logger = logging.getLogger(__name__)

SEP = "\n\n" + "=" * 50 + "\n\n"


@attrs.define
class Config:
    dataset_name: str = "idealisticsqlbench"
    limit_indices: str = ""
    num_dev_queries: int = 50
    num_test_queries: int = 100

    n_jobs: int = 40
    llm_budget: int = 100
    llm_model: str = "gpt-5.4-2026-03-05"
    llm_seed: int = 921602812555
    llm_reasoning_effort: str = "medium"


ConfigStore.instance().store(name="config", node=Config)


@hydra.main(version_base=None, config_name="config")
def main(cfg: Config) -> None:
    llms.BUDGET = cfg.llm_budget

    limit_indices = None
    if cfg.limit_indices != "":
        limit_indices = []
        for a, b in [tuple(int(idx) for idx in pair.split("-")) for pair in cfg.limit_indices.split("a")]:
            for i in range(a, b):
                limit_indices.append(i)
        limit_indices = limit_indices
        logger.info(f"limiting indices to: {limit_indices}")

    tables_path = get_benchmark_path() / "clean_lake_schemas.jsonl"
    tables = load_annotated_tables(tables_path)
    random.Random(424051712679).shuffle(tables)  # we don't want any biases caused by table position
    lake_path = get_benchmark_path() / "clean_lake.duckdb"

    sql_path = get_benchmark_path() / "generated_queries.sql"
    sql = sql_path.read_text(encoding="utf-8")
    queries, removed = sql_to_queries(sql, limit_indices)

    random.Random(413455157).shuffle(queries)  # we don't want any biases caused by human annotator

    queries, failures = execute_golden_queries(lake_path, tables, queries)
    queries, discards = filter_golden_queries(lake_path, queries)

    queries = check_queries(
        queries,
        cfg.llm_model,
        cfg.llm_seed,
        cfg.llm_reasoning_effort,
        cfg.n_jobs,
    )

    summarized_warnings = summarize_warnings(
        queries,
        cfg.llm_model,
        cfg.llm_seed,
        cfg.llm_reasoning_effort,
    )

    queries = annotate_queries(
        queries,
        cfg.llm_model,
        cfg.llm_seed,
        cfg.llm_reasoning_effort,
        cfg.n_jobs,
    )

    logger.info("statistics:")
    logger.info(f"number of discarded queries:{json.dumps(dict(removed + discards + failures))}")
    logger.info(f"number of remaining queries: {len(queries)}")
    logger.info(
        f"result table columns: {json.dumps(dict(sorted(collections.Counter(len(q.result_df.columns) for q in queries).items())))}"
    )
    logger.info(
        f"result table rows: {json.dumps(dict(sorted(collections.Counter(len(q.result_df.index) for q in queries).items())))}"
    )
    logger.info(
        f"required tables per query: {json.dumps(dict(sorted(collections.Counter(len(q.required_tables) for q in queries).items())))}"
    )
    logger.info(
        f"number of covered tables: {len(set(t.table.table_name if isinstance(t, AnnotatedTable) else t for query in queries for t in query.required_tables))}"
    )
    logger.info(
        f"query difficulty: {json.dumps(dict(sorted(collections.Counter(q.difficulty for q in queries).items())))}"
    )
    logger.info(
        f"difficulty tags: {json.dumps(dict(sorted(collections.Counter(t for q in queries for t in q.difficulty_tags).items())))}"
    )
    logger.info(
        f"warnings per query: {json.dumps(dict(sorted(collections.Counter(len(q.warnings) for q in queries).items())))}"
    )
    logger.info(f"summarized warnings:\n{'\n'.join(f'- ({c} cases) {sd}' for sd, c in summarized_warnings.items())}")

    pairs = []
    for query in queries:
        pairs.append(
            QueryResultPair(
                idealistic_query=query.idealistic_query,
                golden_query=query.golden_query,
                difficulty=query.difficulty,
                difficulty_tags=[DifficultyTag(tag) for tag in query.difficulty_tags],
                required_tables=[
                    t.table.table_name if isinstance(t, AnnotatedTable) else t for t in query.required_tables
                ],
                ignore_row_order=False,  # all result tables are ordered
            )
        )
    dev_pairs = pairs[: cfg.num_dev_queries]
    test_pairs = pairs[cfg.num_dev_queries: cfg.num_dev_queries + cfg.num_test_queries]

    if len(dev_pairs) != cfg.num_dev_queries:
        logger.warning(f"fewer dev pairs than planned: {len(dev_pairs)} < {cfg.num_dev_queries}")

    if len(test_pairs) != cfg.num_test_queries:
        logger.warning(f"fewer test pairs than planned: {len(test_pairs)} < {cfg.num_test_queries}")

    for partition, pairs in zip(("dev", "test"), (dev_pairs, test_pairs)):
        dataset_dir = get_data_path() / "datasets" / f"{cfg.dataset_name}-{partition}"
        if dataset_dir.is_dir():
            shutil.rmtree(dataset_dir)
        dataset_dir.mkdir(parents=True)

        shutil.copy(get_benchmark_path() / "clean_lake.duckdb", dataset_dir / "benchmark.duckdb")
        with open(dataset_dir / "benchmark.json", "w", encoding="utf-8") as file:
            json.dump([cattrs.unstructure(pair) for pair in pairs], file)

    logger.info(f"actual total openai spend: {llms.PROVIDERS['openai'].state.state['total_cost']:.4f}")

    logger.info("Done!")


if __name__ == "__main__":
    main()
