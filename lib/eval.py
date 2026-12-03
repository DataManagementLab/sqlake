import attrs
import collections
import csv
import enum
import functools
import itertools
import logging
import numpy as np
import pandas as pd
import scipy
import statistics
import typing
from pydantic import BaseModel, ValidationError

from lib import llms
from lib.config import RunConfig
from lib.lake import build_df_preview

logger = logging.getLogger(__name__)


@functools.total_ordering
class DifficultyTag(enum.StrEnum):
    # benchmark
    MISNAMING = "misnaming"
    COLUMN_MISMATCH = "column_mismatch"
    HORIZONTAL_TABLE_MISMATCH = "horizontal_table_mismatch"
    VERTICAL_TABLE_MISMATCH = "vertical_table_mismatch"
    INCORRECT_FILTER_CONDITION = "incorrect_filter_condition"
    MISSING_COMPUTATION = "missing_computation"
    DUPLICATES = "duplicates"
    NOISY_DATA = "noisy_data"

    # other (older) datasets
    MULTIPLE_REPRESENTATIONS = "multiple_representations"
    DATA_TYPE_CONVERSIONS = "data_type_conversions"
    FORMATTING_ISSUES = "formatting_issues"
    SCHEMA_MISNAMING_TABLE = "schema.misnaming.table"
    SCHEMA_MISNAMING_COLUMN = "schema.misnaming.column"
    SCHEMA_MISNAMING_COLUMN_JOIN_KEY = "schema.misnaming.column.join_key"

    SCHEMA_MISMATCH_COLUMN_1_TO_N = "schema.mismatch.column.1_to_n"
    SCHEMA_MISMATCH_COLUMN_N_TO_1 = "schema.mismatch.column.n_to_1"
    SCHEMA_MISMATCH_TABLE_BY_COLUMN_1_TO_N = "schema.mismatch.table.by_column.1_to_n"
    SCHEMA_MISMATCH_TABLE_BY_COLUMN_N_TO_1 = "schema.mismatch.table.by_column.n_to_1"
    SCHEMA_MISMATCH_TABLE_BY_ROW_1_TO_N = "schema.mismatch.table.by_row.1_to_n"
    SCHEMA_MISMATCH_TABLE_BY_ROW_N_TO_1 = "schema.mismatch.table.by_row.n_to_1"

    DATA_INCORRECTLY_EXPECTED_FILTER_CONDITION = "data.incorrectly_expected.filter_condition"

    DATA_MULTIPLE_FORMATTINGS_ACROSS_TABLES = "data.multiple_formattings.across_tables"
    DATA_MULTIPLE_FORMATTINGS_WITHIN_TABLE = "data.multiple_formattings.within_table"
    DATA_MULTIPLE_REPRESENTATIONS_ACROSS_TABLES = "data.multiple_representations.across_tables"
    DATA_MULTIPLE_REPRESENTATIONS_WITHIN_TABLE = "data.multiple_representations.within_table"

    def __lt__(self, other):
        order = list(self.__class__)
        return order.index(self) < order.index(other)


@attrs.define
class QueryResultPair:
    idealistic_query: str
    golden_query: str
    difficulty: str
    difficulty_tags: list[DifficultyTag]
    required_tables: list[str]
    ignore_row_order: bool


def retrieval_recall(selected_tables: list[str], required_tables: list[str]) -> float:
    selected_tables_set = set(selected_tables)
    required_tables_set = set(required_tables)

    found = required_tables_set.intersection(selected_tables_set)
    missing = required_tables_set.difference(selected_tables_set)
    recall = len(found) / len(required_tables_set)

    if logger.level <= logging.DEBUG:
        logger.debug(f"retrieved tables: [recall={recall}]")
        for ix, sel_table in enumerate(selected_tables, start=1):
            logger.debug(f"{ix}: {sel_table}{' [REQUIRED]' if sel_table in required_tables_set else ''}")

        if len(missing) > 0:
            logger.debug(f"missing required tables: {', '.join(sorted(missing))}")

    return recall


def retrieval_accuracy(recall: float) -> float:
    if recall == 1.0:
        return 1.0
    else:
        return 0.0


def compute_metrics(df_pred: pd.DataFrame, df_gold: pd.DataFrame, ignore_row_order: bool) -> dict[str, typing.Any]:
    df_pred = df_pred.map(canonicalize_value)
    df_gold = df_gold.map(canonicalize_value)

    columns_off = len(df_pred.columns) - len(df_gold.columns)
    abs_columns_off = abs(columns_off)
    rows_off = len(df_pred.index) - len(df_gold.index)
    abs_rows_off = abs(rows_off)

    execution_accuracy = compute_execution_accuracy(df_pred, df_gold, ignore_row_order)
    cell_level_accuracy = compute_cell_level_accuracy(df_pred, df_gold, ignore_row_order)

    # pred_cols = df_pred.transpose().values.tolist()
    # gold_cols = df_gold.transpose().values.tolist()
    # col_p, col_r, col_f1 = compute_vectorwise_scores(pred_cols, gold_cols)

    # pred_rows = df_pred.values.tolist()
    # gold_rows = df_gold.values.tolist()
    # row_p, row_r, row_f1 = compute_vectorwise_scores(pred_rows, gold_rows)

    return {
        "columns_off": columns_off,
        "rows_off": rows_off,
        "abs_columns_off": abs_columns_off,
        "abs_rows_off": abs_rows_off,
        # "column_precision": col_p,
        # "column_recall": col_r,
        # "column_f1_score": col_f1,
        # "row_precision": row_p,
        # "row_recall": row_r,
        # "row_f1_score": row_f1,
        "execution_accuracy": execution_accuracy,
        "cell_level_accuracy": cell_level_accuracy,
    }


def canonicalize_value(v: typing.Any) -> typing.Any:
    if pd.isna(v):
        return 0
    else:
        return v


# based on https://github.com/xlang-ai/Spider2/blob/01a4c67c1e3f6ab9032716b050a927abbb245f65/spider2-lite/evaluation_suite/evaluate.py
def compute_execution_accuracy(df_pred: pd.DataFrame, df_gold: pd.DataFrame, ignore_row_order: bool) -> float:
    if len(df_pred.columns) != len(df_gold.columns):
        return 0.0

    if len(df_pred.index) != len(df_gold.index):
        return 0.0

    pred_cols = df_pred.transpose().values.tolist()
    gold_cols = df_gold.transpose().values.tolist()

    for col_pred, col_gold in zip(pred_cols, gold_cols, strict=True):
        if not column_equal(col_pred, col_gold, ignore_row_order):
            return 0.0

    return 1.0


def column_equal(col_pred: list[typing.Any], col_gold: list[typing.Any], ignore_row_order: bool) -> bool:
    if ignore_row_order:
        # technically, this breaks up row alignment
        col_pred = list(sorted(col_pred, key=lambda x: (x is None, str(x), isinstance(x, (int, float)))))
        col_gold = list(sorted(col_gold, key=lambda x: (x is None, str(x), isinstance(x, (int, float)))))

    for a, b in zip(col_pred, col_gold, strict=True):
        if a != b:
            return False
    return True


def compute_cell_level_accuracy(df_pred: pd.DataFrame, df_gold: pd.DataFrame, ignore_row_order: bool) -> float:
    if len(df_pred.columns) != len(df_gold.columns):
        return 0.0
    elif len(df_pred.columns) == 0:
        return 1.0

    if len(df_pred.index) == 0 and len(df_gold.index) == 0:
        return 1.0
    elif len(df_pred.index) == 0 or len(df_gold.index) == 0:
        return 0.0

    pred_rows = df_pred.values.tolist()
    gold_rows = df_gold.values.tolist()

    row_accs = np.zeros((len(df_pred), len(df_gold)))
    for (ix_pred, row_pred), (ix_gold, row_gold) in itertools.product(enumerate(pred_rows), enumerate(gold_rows)):
        cell_accs = [1 if v_pred == v_gold else 0 for v_pred, v_gold in zip(row_pred, row_gold, strict=True)]
        row_acc = statistics.mean(cell_accs)
        row_accs[ix_pred, ix_gold] = row_acc

    if ignore_row_order:
        n = max(row_accs.shape)
        row_accs = np.pad(
            row_accs, ((0, n - row_accs.shape[0]), (0, n - row_accs.shape[1])), mode="constant", constant_values=0.0
        )
        rows, cols = scipy.optimize.linear_sum_assignment(row_accs, maximize=True)
        return float(row_accs[rows, cols].sum()) / row_accs.shape[0]
    else:
        if row_accs.shape[1] < row_accs.shape[0]:
            row_accs = row_accs.T
        divisor = max(row_accs.shape[0], row_accs.shape[1])

        # We need to pad left and right because there may be missing AND spurious rows
        row_accs = np.pad(
            row_accs, ((0, 0), (row_accs.shape[1] - 1, row_accs.shape[1] - 1)), mode="constant", constant_values=0.0
        )

        D = np.full((row_accs.shape[0] + 1, row_accs.shape[1] + 1), -np.inf)
        D[0, :] = 0.0
        for i in range(1, row_accs.shape[0] + 1):
            for j in range(i, row_accs.shape[1] + 1):
                D[i, j] = max(D[i, j - 1], D[i - 1, j - 1] + row_accs[i - 1, j - 1])
        return float(D[row_accs.shape[0], row_accs.shape[1]]) / divisor


def compute_vectorwise_scores(
        pred_vectors: list[list[str]], gold_vectors: list[list[str]]
) -> tuple[float, float, float]:
    if len(pred_vectors) == 0 and len(gold_vectors) == 0:
        return 1.0, 1.0, 1.0

    # compute scores for all combinations of predicted and gold vectors
    precisions_m = np.zeros((len(pred_vectors), len(gold_vectors)))
    recalls_m = np.zeros((len(pred_vectors), len(gold_vectors)))
    f1_scores_m = np.zeros((len(pred_vectors), len(gold_vectors)))
    for (ix_pred, col_pred), (ix_gold, col_gold) in itertools.product(enumerate(pred_vectors), enumerate(gold_vectors)):
        precision, recall, f1_score = compute_vector_scores(col_pred, col_gold)
        precisions_m[ix_pred, ix_gold] = precision
        recalls_m[ix_pred, ix_gold] = recall
        f1_scores_m[ix_pred, ix_gold] = f1_score

    # select "matches" based on f1 scores (greedy algorithm, not always optimal)
    precisions = []
    recalls = []
    f1_scores = []
    for _ in range(min(len(pred_vectors), len(gold_vectors))):
        ix_pred, ix_gold = np.unravel_index(f1_scores_m.argmax(), f1_scores_m.shape)
        precisions.append(float(precisions_m[ix_pred, ix_gold]))
        recalls.append(float(recalls_m[ix_pred, ix_gold]))
        f1_scores.append(float(f1_scores_m[ix_pred, ix_gold]))
        f1_scores_m[ix_pred, :] = 0
        f1_scores_m[:, ix_gold] = 0

    # consider "unmatched" predicted and gold vectors
    if len(pred_vectors) > len(gold_vectors):
        precisions += [0.0] * (len(pred_vectors) - len(gold_vectors))
        recalls += [0.0] * (len(pred_vectors) - len(gold_vectors))
        f1_scores += [0.0] * (len(pred_vectors) - len(gold_vectors))
    elif len(gold_vectors) > len(pred_vectors):
        precisions += [0.0] * (len(gold_vectors) - len(pred_vectors))
        recalls += [0.0] * (len(gold_vectors) - len(pred_vectors))
        f1_scores += [0.0] * (len(gold_vectors) - len(pred_vectors))

    return statistics.mean(precisions), statistics.mean(recalls), statistics.mean(f1_scores)


def compute_vector_scores(pred: list[str], gold: list[str]) -> tuple[float, float, float]:
    pred_count = collections.Counter(pred)
    gold_count = collections.Counter(gold)

    tp, fp, fn = 0, 0, 0
    for v, gold_c in gold_count.items():
        pred_c = pred_count[v]
        correct = min(gold_c, pred_c)
        pred_count[v] -= correct
        gold_count[v] -= correct
        tp += correct

    fp = pred_count.total()
    fn = gold_count.total()

    if tp + fp == 0:
        precision = 1.0
    else:
        precision = tp / (tp + fp)

    if tp + fn == 0:
        recall = 1.0
    else:
        recall = tp / (tp + fn)

    if precision + recall == 0:
        f1_score = 0.0
    else:
        f1_score = 2 * (precision * recall) / (precision + recall)

    return precision, recall, f1_score


SCORES = [
    "columns_off",
    "rows_off",
    "abs_columns_off",
    "abs_rows_off",
    # "column_recall",
    # "column_precision",
    # "column_f1_score",
    # "row_recall",
    # "row_precision",
    # "row_f1_score",
    "execution_accuracy",
    "cell_level_accuracy",
    "query_cost",
    "query_latency",
]


def aggregate_scores(example_results: pd.DataFrame) -> pd.Series:  # index: score
    res = example_results[example_results.columns.intersection(SCORES)]  # not all results may be present
    res = res.mean(axis=0)
    res["n"] = len(example_results.index)
    res.index.set_names(["score"], inplace=True)
    return res


def scores_at_iteration(example_results: pd.DataFrame) -> pd.Series:  # index: score, iteration
    # failed execution has no history metrics
    res = example_results["history_metrics"].apply(
        lambda hm: pd.Series({m["iteration"]: m for m in hm} if not isinstance(hm, float) else {})
    )
    res = res.ffill(axis=1)
    res = res.dropna()
    res = res.apply(lambda col: aggregate_scores(pd.DataFrame(col.tolist())))
    res = res.T.unstack()
    res.index.set_names(["score", "iteration"], inplace=True)
    return res


def num_iterations(example_results: pd.DataFrame) -> pd.Series:  # index: iteration
    def get_final_iteration(qt):
        if "final_iteration" not in qt.keys():
            # failed execution has no final iteration
            logger.warning("final_iteration not in query trace")
            return np.nan
        return qt["final_iteration"]

    res = example_results["query_trace"].apply(get_final_iteration)
    res = res.dropna().map(int)
    res = collections.Counter(res.to_list())
    res = pd.Series({it + 1: num for it, num in sorted(res.items())})  # iteration starts counting from 0
    res.index.set_names(["iteration"], inplace=True)
    return res


def action_calls_at_iteration(example_results: pd.DataFrame) -> pd.DataFrame:
    action_calls = example_results["query_trace"].apply(lambda qt: count_action_calls_in_iteration(qt["action_calls"]))
    action_calls = pd.DataFrame(action_calls.to_list(), index=action_calls.index)
    action_calls = action_calls.map(lambda x: x if x is not None else collections.Counter())
    action_calls = action_calls.apply(lambda col: sum(col, collections.Counter()))
    action_calls = pd.DataFrame(action_calls.to_list(), index=action_calls.index).fillna(0)
    action_calls = action_calls.transpose()
    action_calls = action_calls.div(len(example_results.index), axis=1)
    action_calls.columns = [c + 1 for c in action_calls.columns]  # iteration starts counting from 0
    return action_calls


def action_calls(example_results: pd.DataFrame) -> pd.Series:
    total_examples = len(example_results.index)
    action_calls = example_results["query_trace"].apply(lambda qt: count_action_calls_in_iteration(qt["action_calls"]))
    action_calls = pd.DataFrame(action_calls.to_list(), index=action_calls.index)
    action_calls = action_calls.map(lambda x: x if x is not None else collections.Counter())
    action_calls = action_calls.apply(lambda col: sum(col, collections.Counter()))
    action_calls = pd.DataFrame(action_calls.to_list(), index=action_calls.index).fillna(0)
    action_calls = action_calls.transpose()
    action_calls = action_calls / total_examples
    action_calls = action_calls.sum(axis=1)
    return action_calls


def count_action_calls_in_iteration(action_calls: list[dict]) -> list[collections.Counter]:
    if len(action_calls) == 0:
        return []
    action_calls_at_iteration = [collections.Counter() for _ in range(max(ac["iteration"] for ac in action_calls) + 1)]
    for action_call in action_calls:
        action_calls_at_iteration[action_call["iteration"]][action_call["action"]] += 1
    return action_calls_at_iteration


def retrieval_score_at_iteration(example_results: pd.DataFrame, score_name: str) -> dict[str, float]:
    score_at_iteration = example_results["query_trace"].apply(lambda qt: qt[score_name]).apply(pd.Series)
    # if terminated early, fill with score of last iteration
    score_at_iteration = score_at_iteration.ffill(axis=1)
    # noinspection PyUnresolvedReferences
    score_at_iteration = score_at_iteration.mean().to_dict()
    return {ix + 1: score for ix, score in score_at_iteration.items()}  # iteration starts counting from 0


class FailuresResponse(BaseModel):
    failures: str


class FailureCategoryResponse(BaseModel):
    slug: str
    description: str


class FailureCategoriesResponse(BaseModel):
    failure_categories: list[FailureCategoryResponse]


class CategorizedFailureResponse(BaseModel):
    failure_categories: list[str]


def failure_analysis(
        pred_queries: list[str],
        gold_queries: list[str],
        dfs_pred: list[pd.DataFrame],
        dfs_gold: list[pd.DataFrame],
        config: RunConfig,
) -> tuple[pd.DataFrame, int]:
    # Summarize failures
    requests = []
    for pred_query, gold_query, df_pred, df_gold in zip(pred_queries, gold_queries, dfs_pred, dfs_gold, strict=True):
        messages = [
            {
                "role": "system",
                "content": "You are a helpful assistant for evaluating SQL query equivalence.",
            },
            {
                "role": "user",
                "content": f"""
You are given a ground-truth SQL query and a predicted SQL query as well as the result tables from executing the two queries.

Your task is to point out the failures of the predicted query that lead to the incorrect result table. Be concise and only consider failures that actually affect the result table.

Golden query:

{gold_query}

Predicted query:

{pred_query}

Result table of golden query:

{build_df_preview(df_gold, None, None, csv.QUOTE_ALL)}

Result table of predicted query:

{build_df_preview(df_pred, None, None, csv.QUOTE_ALL)}

Respond in JSON format: {{"failures": "<bulleted list of failures that affect the result table>"}}.
""".strip(),
            },
        ]

        schema = FailuresResponse.model_json_schema()
        schema["additionalProperties"] = False

        response_format = {
            "type": "json_schema",
            "name": "failures_response",
            "strict": True,
            "schema": schema,
        }

        request = {
            "model": config.failure_analysis_llm_model,
            "reasoning": {"effort": config.failure_analysis_llm_reasoning_effort, "summary": "auto"},
            "text": {"format": response_format},
            "input": messages,
        }
        requests.append(request)

    responses = llms.execute(requests, budget=None)

    failures = []
    for response in responses:
        content = response["output"][-1]["content"][-1]["text"]
        try:
            parsed = FailuresResponse.model_validate_json(content)
            failures.append(parsed.failures.strip())
        except ValidationError:
            logger.error("failed to validate failure analysis response")
            raise

    # Create failure categories
    messages = [
        {
            "role": "system",
            "content": "You are a helpful assistant for evaluating SQL query equivalence.",
        },
        {
            "role": "user",
            "content": f"""
You are given a list of failures of predicted SQL queries with regards to ground truth SQL queries. Your task it to create broader categories of failures. Each broader category should have a slug and a self-explanatory half-sentence description. Avoid redundancy between failure categories.

{"\n\n".join(f"Failures for query pair {ix}:\n\n{d}" for ix, d in enumerate(failures))}

Respond in JSON format: {{"failure_categories": [{{"slug": "<the slug of the failure category in snake case>", "description": "<half-sentence description of the failure category>"}}]}}.
""".strip(),
        },
    ]

    schema = FailureCategoriesResponse.model_json_schema()
    schema["additionalProperties"] = False
    schema["$defs"]["FailureCategoryResponse"]["additionalProperties"] = False

    response_format = {
        "type": "json_schema",
        "name": "failure_categories_response",
        "strict": True,
        "schema": schema,
    }

    request = {
        "model": config.failure_analysis_llm_model,
        "reasoning": {"effort": config.failure_analysis_llm_reasoning_effort, "summary": "auto"},
        "text": {"format": response_format},
        "input": messages,
    }

    response = llms.execute(request, budget=None)
    content = response["output"][-1]["content"][-1]["text"]
    try:
        parsed = FailureCategoriesResponse.model_validate_json(content)
        failure_category_slugs = [fc.slug.strip() for fc in parsed.failure_categories]
        failure_categories = [f"{fc.slug.strip()}: {fc.description.strip()}" for fc in parsed.failure_categories]
    except ValidationError:
        logger.error("failed to validate failure categories response")
        raise

    logging.info(f"failure categories: {'\n'.join(f'- {fc}' for fc in failure_categories)}")

    # Classify failed instances into failure categories
    requests = []
    for pred_query, gold_query, df_pred, df_gold in zip(pred_queries, gold_queries, dfs_pred, dfs_gold, strict=True):
        messages = [
            {
                "role": "system",
                "content": "You are a helpful assistant for evaluating SQL query equivalence.",
            },
            {
                "role": "user",
                "content": f"""
You are given a ground-truth SQL query and a predicted SQL query as well as the result tables from executing the two queries.

Your task is to determine which failure categories the predicted query has with regards to the gold query that affect the result table. Be concise and only consider failure categories that actually affect the result table.

Failure categories are:
{"\n".join(f"- {fc}" for fc in failure_categories)}

Golden query:

{gold_query}

Predicted query:

{pred_query}

Result table of golden query:

{build_df_preview(df_gold, None, None, csv.QUOTE_ALL)}

Result table of predicted query:

{build_df_preview(df_pred, None, None, csv.QUOTE_ALL)}

Respond in JSON format: {{"failure_categories": ["<failure category slug 1>", "<failure category slug 2>"]}}.
""".strip(),
            },
        ]

        schema = CategorizedFailureResponse.model_json_schema()
        schema["additionalProperties"] = False

        response_format = {
            "type": "json_schema",
            "name": "failures_response",
            "strict": True,
            "schema": schema,
        }

        request = {
            "model": config.failure_analysis_llm_model,
            "reasoning": {"effort": config.failure_analysis_llm_reasoning_effort, "summary": "auto"},
            "text": {"format": response_format},
            "input": messages,
        }
        requests.append(request)

    responses = llms.execute(requests, budget=None)

    categorized_failures = []
    for response in responses:
        content = response["output"][-1]["content"][-1]["text"]
        try:
            parsed = CategorizedFailureResponse.model_validate_json(content)
            failure_category_slugs_here = [fc.strip() for fc in parsed.failure_categories]
        except ValidationError:
            logger.error("failed to validate failure analysis response")
            raise

        failure_category_slugs_here_d = {}
        for failure_category_slug in failure_category_slugs:
            if failure_category_slug in failure_category_slugs_here:
                failure_category_slugs_here_d[failure_category_slug] = True
            else:
                failure_category_slugs_here_d[failure_category_slug] = False
        categorized_failures.append(failure_category_slugs_here_d)

    descriptions = {slug: description for slug, description in zip(failure_category_slugs, failure_categories)}
    categorized_failures = pd.DataFrame(categorized_failures)
    categorized_failures = (
        categorized_failures.sum(axis=0)
        .sort_values(ascending=False)
        .to_frame("prevalence")
        .reset_index(names=["category"])
    )
    categorized_failures["description"] = categorized_failures["category"].apply(lambda c: descriptions[c])

    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", None)
    pd.set_option("display.max_colwidth", None)
    logger.info(f"failure analysis of {len(pred_queries)} failed queries:\n{categorized_failures}")
    return categorized_failures, len(pred_queries)
