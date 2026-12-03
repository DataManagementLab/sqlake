import os
import pandas as pd
import statistics

os.environ["ANONYMIZED_TELEMETRY"] = "false"

import json
import logging
import random
import time

import cattrs
import hydra
import pqdm.threads
import tqdm
from hydra.core.config_store import ConfigStore

from lib import llms
from lib.approaches.base import BaseApproach
from lib.approaches.retriever_reader import RetrieverReader
from lib.approaches.retriever_rewriter import RetrieverRewriter
from lib.approaches.sqlake.sqlake import SQLake
from lib.config import RunConfig
from lib.eval import QueryResultPair, aggregate_scores, compute_metrics, failure_analysis
from lib.lake import DataLake
from lib.util import get_data_path, get_run_path, save_hydra

logger = logging.getLogger(__name__)

ConfigStore.instance().store(name="config", node=RunConfig)


def make_approach(cfg: RunConfig) -> BaseApproach:
    match cfg.approach:
        case "reader":
            return RetrieverReader(cfg)
        case "rewriter":
            return RetrieverRewriter(cfg)
        case "sqlake":
            return SQLake(cfg)
        case _:
            raise ValueError(f"unknown approach: {cfg.approach}")


def process_lake(lake_path, golden_lake_path, cfg, lake_idx, total_lakes) -> list[dict]:
    with open(lake_path.parent / f"{lake_path.stem}.json", "r", encoding="utf-8") as file:
        examples = json.load(file)
        examples = [cattrs.structure(ex, QueryResultPair) for ex in examples]

    subset_ids = list(range(len(examples)))
    random.Random(131962327744).shuffle(subset_ids)
    subset_ids = subset_ids[cfg.start_idx: cfg.end_idx]
    if cfg.difficulty_tags_filter:
        subset_ids = [ix for ix in subset_ids if set(cfg.difficulty_tags_filter) & set(examples[ix].difficulty_tags)]
    subset_examples = [examples[idx] for idx in subset_ids]

    logger.info(
        "\n"
        + "#" * 120
        + f"\n# loading & preparing for lake {lake_path} (lake {lake_idx}/{total_lakes} with {len(subset_examples)} examples)"
        + "\n"
        + "#" * 120
    )
    data_lake = DataLake(lake_path)
    approach = make_approach(cfg)

    prepare_trace = {}
    approach.prepare(data_lake, prepare_trace)

    logger.info(
        "\n"
        + "#" * 120
        + f"\n# querying examples for lake {lake_path} (lake {lake_idx}/{total_lakes} with {len(subset_examples)} examples)"
        + "\n"
        + "#" * 120
    )

    golden_lake = DataLake(golden_lake_path)

    results = []
    for example_idx, example in zip(subset_ids, subset_examples):
        result = evaluate_example(example_idx, example, data_lake, golden_lake, approach, cfg)
        result["prepare_trace"] = prepare_trace
        results.append(result)
    return results


@hydra.main(version_base=None, config_name="config")
def main(cfg: RunConfig) -> None:
    run_path = get_run_path(cfg.exp_name)

    llms.BUDGET = cfg.llm_budget
    llms.OPENAI_SERVICE_TIER = cfg.llm_openai_service_tier

    dataset_path = get_data_path().joinpath("datasets").joinpath(cfg.dataset)
    datalake_paths = list(sorted(dataset_path.glob("*.duckdb")))[cfg.start_lake_idx: cfg.end_lake_idx]
    golden_datalake_paths = [path.parent / f"{path.name}{cfg.golden_database_suffix}" for path in datalake_paths]

    lake_args = [
        (path, golden_path, cfg, idx, len(datalake_paths))
        for idx, (path, golden_path) in enumerate(zip(datalake_paths, golden_datalake_paths), start=1)
    ]

    if cfg.n_jobs is not None and len(datalake_paths) > 1:
        # Multiple lakes: parallelise at the lake level.
        nested = pqdm.threads.pqdm(
            lake_args,
            process_lake,
            argument_type="args",
            n_jobs=cfg.n_jobs,
            exception_behaviour="immediate",
        )
        example_results = [r for lake_results in nested for r in lake_results]
    else:
        # Single lake (or sequential): use per-example parallelism if n_jobs is set.
        example_results = []
        for lake_path, golden_lake_path, cfg, lake_idx, total_lakes in lake_args:
            with open(lake_path.parent / f"{lake_path.stem}.json", "r", encoding="utf-8") as file:
                examples = json.load(file)
                examples = [cattrs.structure(ex, QueryResultPair) for ex in examples]

            subset_ids = list(range(len(examples)))
            random.Random(131962327744).shuffle(subset_ids)
            subset_ids = subset_ids[cfg.start_idx: cfg.end_idx]
            if cfg.difficulty_tags_filter:
                subset_ids = [
                    ix for ix in subset_ids if set(cfg.difficulty_tags_filter) & set(examples[ix].difficulty_tags)
                ]
            subset_examples = [examples[idx] for idx in subset_ids]

            logger.info(
                "\n"
                + "#" * 120
                + f"\n# loading & preparing for lake {lake_path} (lake {lake_idx}/{total_lakes} with {len(subset_examples)} examples)"
                + "\n"
                + "#" * 120
            )
            data_lake = DataLake(lake_path)
            approach = make_approach(cfg)

            prepare_trace = {}
            approach.prepare(data_lake, prepare_trace)

            logger.info(
                "\n"
                + "#" * 120
                + f"\n# querying examples for lake {lake_path} (lake {lake_idx}/{total_lakes} with {len(subset_examples)} examples)"
                + "\n"
                + "#" * 120
            )

            golden_lake = DataLake(golden_lake_path)

            examples_data = [
                (example_idx, example, data_lake, golden_lake, approach, cfg)
                for example_idx, example in zip(subset_ids, subset_examples)
            ]
            if cfg.n_jobs is None:
                for args in tqdm.tqdm(examples_data, "evaluating examples"):
                    result = evaluate_example(*args)
                    result["prepare_trace"] = prepare_trace
                    example_results.append(result)
            else:
                lake_results = pqdm.threads.pqdm(
                    examples_data,
                    evaluate_example,
                    argument_type="args",
                    n_jobs=cfg.n_jobs,
                    exception_behaviour="immediate",
                )
                for result in lake_results:
                    result["prepare_trace"] = prepare_trace
                example_results.extend(lake_results)

    if cfg.do_failure_analysis:
        pred_queries = []
        gold_queries = []
        dfs_pred = []
        dfs_gold = []
        for er in example_results:
            if er["execution_accuracy"] < 1.0:
                pred_queries.append(er["pred_query"])
                gold_queries.append(er["gold_query"])
                dfs_pred.append(er["df_pred"])
                dfs_gold.append(er["df_gold"])
        categorized_failures, total_failures = failure_analysis(pred_queries, gold_queries, dfs_pred, dfs_gold, cfg)
        categorized_failures.to_csv(run_path / "failure_categories.csv", index=False)
        with open(run_path / "num_total_failures.txt", "w", encoding="utf-8") as file:
            file.write(str(total_failures))

    for er in example_results:
        for key in ("pred_query", "gold_query", "df_pred", "df_gold"):
            del er[key]

    logger.info(f"results:\n{aggregate_scores(pd.DataFrame(example_results))}")

    if "num_tables_in_scratchpad" in example_results[0]["query_trace"]:
        num_tables_in_scratchpad = []
        for er in example_results:
            if "num_tables_in_scratchpad" in er["query_trace"].keys():
                num_tables_in_scratchpad.append(er["query_trace"]["num_tables_in_scratchpad"])
        mean_tables_in_scratchpad = statistics.mean(num_tables_in_scratchpad)
        logger.info(f"mean number of tables in scratchpad: {mean_tables_in_scratchpad}")

    with open(run_path / "example_results.jsonl", "a", encoding="utf-8") as file:
        for example_result in example_results:
            file.write(json.dumps(example_result) + "\n")

    logger.info(f"actual total openai spend: {llms.PROVIDERS['openai'].state.state['total_cost']:.4f}")

    save_hydra(run_path)


def evaluate_example(
        example_idx: int,
        example: QueryResultPair,
        data_lake: DataLake,
        golden_lake: DataLake,
        approach: BaseApproach,
        cfg: RunConfig,
) -> dict:
    tags = [tag.value for tag in example.difficulty_tags]
    logger.info(f"{cfg.approach}: idx={example_idx} difficulty={example.difficulty} tags={tags}")

    golden_table = golden_lake.duckdb_conn.execute(example.golden_query).df()

    query_trace = {}
    tick = time.perf_counter()
    try:
        predicted_table, predicted_query = approach.query(example.idealistic_query, query_trace, example)
    except Exception as e:
        logger.exception(
            f"{approach.__class__} failed to query example {example_idx}, use empty result table and query: {e}"
        )
        predicted_table = pd.DataFrame()
        predicted_query = ""
        if cfg.stop_on_failure:
            exit(1)
    tack = time.perf_counter()

    metrics = compute_metrics(predicted_table, golden_table, example.ignore_row_order)

    if metrics["execution_accuracy"] < 1.0 and cfg.show_failures:
        logger.info(
            f"\nidealistic query:\n\n{example.idealistic_query}\n\ngolden query:\n\n{example.golden_query}\n\n"
            f"predicted query:\n\n{predicted_query}\n\ngolden table:\n\n{golden_table}\n\n"
            f"predicted table:\n\n{predicted_table}"
        )

    example_result = {
        "lake": str(data_lake.path),
        "num_tables": len(data_lake.tables),
        "required_tables": example.required_tables,
        "example_idx": example_idx,
        "difficulty": example.difficulty,
        "difficulty_tags": example.difficulty_tags,
        "query_cost": sum(llms.cost(query_trace.pop("responses"), silent=True)),
        "query_latency": tack - tick,
        "query_trace": query_trace,
        "pred_query": predicted_query,
        "gold_query": example.golden_query,
        "df_pred": predicted_table,
        "df_gold": golden_table,
        **metrics,
    }

    if "history" in query_trace.keys():
        history_metrics = []
        for he in query_trace.pop("history").entries:  # pop because they are not JSON serializable
            rq_df = he.result_df if he.result_df is not None else pd.DataFrame()
            rq_metrics = compute_metrics(rq_df, golden_table, example.ignore_row_order)
            history_metrics.append(
                {
                    "iteration": he.iteration,
                    "sql": he.rewritten_query,
                    **rq_metrics,
                }
            )
        example_result["history_metrics"] = history_metrics

    logger.info(
        f"{cfg.approach}: execution_accuracy={example_result['execution_accuracy']:.2f} "
        f"cell_level_accuracy={example_result['cell_level_accuracy']:.2f} "
        f"query_cost={example_result['query_cost']:.4f} query_latency={example_result['query_latency']:.4f} "
        f"retrieval_recall={max(example_result['query_trace']['retrieval_recall_at_iteration'], default=0.0):.4f} "
        f"used_recall={max(example_result['query_trace'].get('used_tables_recall_at_iteration', []), default=0.0):.4f} num_data_lake_tables={len(data_lake.tables)}"
    )

    return example_result


if __name__ == "__main__":
    main()
