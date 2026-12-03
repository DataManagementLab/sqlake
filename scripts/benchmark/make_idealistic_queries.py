import attrs
import collections
import hydra
import json
import logging
import random
from hydra.core.config_store import ConfigStore

from lib import llms
from lib.benchmark.lakes import AnnotatedTable, load_annotated_tables
from lib.benchmark.queries import (
    annotate_queries,
    check_queries,
    execute_golden_queries,
    filter_golden_queries,
    find_potentially_missing_tables_for_queries,
    make_golden_queries,
    make_idealistic_queries,
    make_information_needs,
    save_queries,
    summarize_warnings,
)
from lib.util import get_benchmark_path

logger = logging.getLogger(__name__)


@attrs.define
class Config:
    num_queries: int = 200

    n_jobs: int = 40
    llm_budget: int = 100
    llm_model: str = "gpt-5.4-2026-03-05"
    llm_seed: int = 921602812555
    llm_reasoning_effort: str = "medium"


ConfigStore.instance().store(name="config", node=Config)


@hydra.main(version_base=None, config_name="config")
def main(cfg: Config) -> None:
    llms.BUDGET = cfg.llm_budget

    tables_path = get_benchmark_path() / "clean_lake_schemas.jsonl"
    tables = load_annotated_tables(tables_path)

    random.Random(424051712679).shuffle(tables)  # we don't want any biases caused by table position
    lake_path = get_benchmark_path() / "clean_lake.duckdb"

    tables_by_key = collections.defaultdict(list)
    for table in tables:
        tables_by_key[table.key].append(table)

    logger.info(
        f"\n{'\n\n'.join(f'{key}:\n{"\n".join(f"- {table.table.table_name}" for table in tables)}' for key, tables in tables_by_key.items())}"
    )

    queries, duplicates = make_information_needs(
        lake_path,
        tables_by_key,
        cfg.num_queries,
        cfg.llm_model,
        cfg.llm_seed,
        cfg.llm_reasoning_effort,
    )
    random.Random(825571007021).shuffle(queries)  # we don't want any biases caused by query position

    logger.info("\n".join(f"{q.information_need} {sorted(set(t.key for t in q.required_tables))}" for q in queries))
    logger.info(f"{dict(sorted(collections.Counter(len(q.required_tables) for q in queries).items()))}")

    queries = make_golden_queries(
        lake_path,
        queries,
        cfg.llm_model,
        cfg.llm_seed,
        cfg.llm_reasoning_effort,
        cfg.n_jobs,
    )

    queries, failures = execute_golden_queries(lake_path, tables, queries)

    queries, discards = filter_golden_queries(lake_path, queries)

    queries = make_idealistic_queries(
        queries,
        cfg.llm_model,
        cfg.llm_seed,
        cfg.llm_reasoning_effort,
        cfg.n_jobs,
    )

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

    queries = find_potentially_missing_tables_for_queries(
        tables,
        queries,
        cfg.llm_model,
        cfg.llm_seed,
        cfg.llm_reasoning_effort,
        cfg.n_jobs,
    )

    queries = annotate_queries(
        queries,
        cfg.llm_model,
        cfg.llm_seed,
        cfg.llm_reasoning_effort,
        cfg.n_jobs,
    )

    logger.info("statistics:")
    logger.info(f"number of discarded queries:{json.dumps(dict(duplicates + discards + failures))}")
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

    logger.info(f"actual total openai spend: {llms.PROVIDERS['openai'].state.state['total_cost']:.4f}")

    queries_path = get_benchmark_path() / "generated_queries.jsonl"
    save_queries(queries_path, queries)

    logger.info("Done!")


if __name__ == "__main__":
    main()
