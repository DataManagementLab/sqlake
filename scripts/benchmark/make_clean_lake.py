import attrs
import hydra
import logging
import pathlib
import random
from hydra.core.config_store import ConfigStore

from lib import llms
from lib.benchmark.lakes import (
    cluster_tables,
    dedup_clusters,
    extract_schemas_from_wikidbs,
    load_annotated_tables,
    load_schemas,
    load_tables_into_duckdb,
    make_annotated_tables,
    rank_clusters,
    rename_tables,
    save_annotated_tables,
    select_tables_for_clusters,
    sort_clusters_coherently,
)
from lib.util import get_benchmark_path

logger = logging.getLogger(__name__)


@attrs.define
class Config:
    wikidbs_dir: pathlib.Path = "/wikidbs"

    num_ranked_clusters: int = 200
    num_deduped_clusters: int = 50
    max_num_tables_per_cluster: int = 7

    n_jobs: int = 10
    llm_budget: int = 50
    llm_model: str = "gpt-5.4-2026-03-05"
    llm_seed: int = 921602812555
    llm_reasoning_effort: str = "medium"


ConfigStore.instance().store(name="config", node=Config)


@hydra.main(version_base=None, config_name="config")
def main(cfg: Config) -> None:
    llms.BUDGET = cfg.llm_budget
    schemas_path = get_benchmark_path() / "wikidbs_schemas.jsonl"
    if not schemas_path.is_file():
        extract_schemas_from_wikidbs(schemas_path, cfg.wikidbs_dir)

    tables_path = get_benchmark_path() / "clean_lake_schemas.jsonl"
    if not tables_path.is_file():
        schemas = load_schemas(schemas_path)
        tables = make_annotated_tables(schemas)
        clusters = cluster_tables(tables)
        clusters = rank_clusters(
            clusters, cfg.num_ranked_clusters, cfg.llm_model, cfg.llm_seed, cfg.llm_reasoning_effort
        )
        clusters = sort_clusters_coherently(
            clusters,
            cfg.llm_model,
            cfg.llm_seed,
            cfg.llm_reasoning_effort,
        )
        clusters = dedup_clusters(
            clusters, cfg.num_deduped_clusters, cfg.llm_model, cfg.llm_seed, cfg.llm_reasoning_effort
        )
        tables = select_tables_for_clusters(
            clusters, cfg.max_num_tables_per_cluster, cfg.llm_model, cfg.llm_seed, cfg.llm_reasoning_effort, cfg.n_jobs
        )

        tables = rename_tables(tables, cfg.llm_model, cfg.llm_seed, cfg.llm_reasoning_effort)
        random.Random(422321285390).shuffle(tables)
        logger.info(f"created {len(tables)} tables")
        save_annotated_tables(tables_path, tables)

    lake_path = get_benchmark_path() / "clean_lake.duckdb"
    if not lake_path.is_file():
        tables = load_annotated_tables(tables_path)
        load_tables_into_duckdb(cfg.wikidbs_dir, lake_path, tables)

    logger.info("Done!")


if __name__ == "__main__":
    main()
