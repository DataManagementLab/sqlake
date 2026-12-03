import attrs
import cattrs
import collections
import csv
import duckdb
import hashlib
import json
import logging
import pandas as pd
import pathlib
import pqdm.threads
import pydantic
import re
import sqlglot
import tqdm

from lib import llms
from lib.benchmark.lakes import AnnotatedTable
from lib.lake import build_df_preview

logger = logging.getLogger(__name__)


@attrs.define
class Query:
    abstract_goal: str
    information_need: str
    required_tables: list[str] | list[AnnotatedTable]
    golden_query: str = None
    title: str = None
    result_df: pd.DataFrame = None
    idealistic_query: str = None
    warnings: list[str] = None
    potentially_missing_tables: list[str] = None
    difficulty_tags: list[str] = None
    difficulty: str = None


converter = cattrs.Converter()


def structure_dataframe(df, _type):
    return pd.DataFrame(df)


def unstructure_dataframe(df):
    return json.loads(df.to_json())


def structure_required_tables(tables, _type):
    return tables


def unstructure_required_tables(tables):
    return [t.table.table_name if isinstance(t, AnnotatedTable) else t for t in tables]


converter.register_structure_hook(pd.DataFrame, structure_dataframe)
converter.register_unstructure_hook(pd.DataFrame, unstructure_dataframe)
converter.register_structure_hook(list[str] | list[AnnotatedTable], structure_required_tables)
converter.register_unstructure_hook(list[str] | list[AnnotatedTable], unstructure_required_tables)


def load_queries(queries_path: pathlib.Path) -> list[Query]:
    queries = []
    with open(queries_path, encoding="utf-8") as file:
        for line in tqdm.tqdm(file, "loading queries"):
            if line:
                queries.append(converter.structure(json.loads(line), Query))
    return queries


def save_queries(queries_path: pathlib.Path, queries: list[Query]) -> None:
    with open(queries_path, "w", encoding="utf-8") as file:
        for query in queries:
            file.write(json.dumps(converter.unstructure(query)))
            file.write("\n")


class InformationNeedResponse(pydantic.BaseModel):
    index: int
    abstract_goal: str
    information_need: str
    required_tables: list[str]


class MakeInformationNeedsResponse(pydantic.BaseModel):
    information_needs: list[InformationNeedResponse]


def make_information_needs(
        lake_path: pathlib.Path,
        tables_by_key: dict[str, list[AnnotatedTable]],
        num_queries: int,
        llm_model: str,
        llm_seed: int,
        llm_reasoning_effort: str,
) -> tuple[list[Query], collections.Counter[str]]:
    blocks = []
    with duckdb.connect(database=lake_path, read_only=True) as conn:
        for key, tables in tables_by_key.items():
            num_rows = 0
            frequent_column_names = collections.Counter()
            for table in tables:
                num_rows += int(conn.execute(f'SELECT COUNT(*) FROM "{table.table.table_name}";').df().iat[0, 0])
                for column in table.table.columns:
                    frequent_column_names[column.alternative_column_names[-1]] += 1
            blocks.append(
                f"{key}({', '.join(column_name for column_name, _ in frequent_column_names.most_common(30))}) with {num_rows} rows, other names for this table: {', '.join(name for name, _ in collections.Counter(t.table.table_name for t in tables).most_common(3))}"
            )

    prompt = f"""
You are a data expert working on a dataset of plausible information needs from the transportation industry that can be answered with data from a tabular data lake. You are given a list of table schemas and your task it to generate a list of {num_queries} information needs.

# List of Tables

{"\n".join(blocks)}

# Your Task

Your task it to generate a list of {num_queries} information needs. Each information need should be a half-sentence in natural language and must be answerable by querying the provided tables. For each information need, provide the names of the tables that are required to answer it.

- The information needs should come from a user perspective. The user is not interested in this particular data lake. Instead, they have information needs that they want to fulfil with the data from the data lake.
- Focus on transportation topics and avoid overly "geographical" questions that are hard to answer with tabular data, such as "mapping out an area" or "within the same area".
- Make sure that the information needs together cover all topics in the data lake.
- The information needs should vary in complexity, from requiring only one table to requiring 2-3 tables. However, they should be specific and really focused on these tables. Avoid connecting loosely-connected topics in broad information needs.
- The information needs should also vary from simple information gathering (e.g., "provide information about ...") to more complex queries that compute information from the tables (e.g., "compute the ... for each ..."). Briefly state the abstract goal for each query in the response (e.g., "unified view", "information gathering", "computing ...", etc.).
- There should be some information needs which focus on providing a focused view of one of the tables.
- Think carefully about which tables are best suited to answer a particular information need. When multiple similar tables could contain data related to the information need, you must include all of them.
- THE INFORMATION NEEDS SHOULD NEVER EXPLICITLY REFERENCE INDIVIDUAL TABLES OR THEIR COLUMNS.

Answer with a single JSON object (no code fences) like this:

{{"information_needs": [{{"index": <incremental integer index>, "abstract_goal": "<for example data collection, information gathering, or insight computation>", "information_need": "<the natural language information need>", "required_tables": ["required_table_1", "required_table_2"]}}]}}
""".strip()

    request = {
        "model": llm_model,
        "seed": llm_seed,
        "reasoning_effort": llm_reasoning_effort,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": prompt}],
    }
    response = llms.execute(request, budget=None)
    content = response["choices"][0]["message"]["content"]
    response = MakeInformationNeedsResponse.model_validate_json(content)
    needs = response.information_needs

    duplicates = collections.Counter()
    information_needs = set()
    filtered_needs = []
    for need in needs:
        if need.information_need not in information_needs:
            information_needs.add(need.information_need)
            filtered_needs.append(need)
        else:
            logger.error(f"filter out duplicate information need: {need.information_need}")
            duplicates["duplicate_information_need"] += 1
    needs = filtered_needs

    queries = []
    for need in needs:
        assert need.information_need != "", "empty information need"
        assert len(need.required_tables) == len(set(need.required_tables)), "duplicate required tables"
        assert len(need.required_tables) >= 1, "no required tables"
        required_tables = []
        for required_table in need.required_tables:
            assert required_table in tables_by_key.keys()
            required_tables += tables_by_key[required_table]
        queries.append(Query(need.abstract_goal, need.information_need, required_tables))

    return queries, duplicates


def make_golden_queries(
        lake_path: pathlib.Path,
        queries: list[Query],
        llm_model: str,
        llm_seed: int,
        llm_reasoning_effort: str,
        n_jobs: int,
) -> list[Query]:
    params = [(lake_path, query, llm_model, llm_seed, llm_reasoning_effort) for query in queries]
    queries = pqdm.threads.pqdm(
        params,
        make_golden_query,
        n_jobs=n_jobs,
        argument_type="args",
        exception_behaviour="immediate",
        desc="make golden queries",
    )
    return queries


class MakeGoldenQueryResponse(pydantic.BaseModel):
    sql_query: str
    title: str


def make_golden_query(
        lake_path: pathlib.Path,
        query: Query,
        llm_model: str,
        llm_seed: int,
        llm_reasoning_effort: str,
) -> Query:
    required_table_blocks = []
    with duckdb.connect(database=lake_path, read_only=True) as conn:
        prev_key = None
        for ix, table in enumerate(query.required_tables):
            if prev_key is None or table.key != prev_key:
                prev_key = table.key
                required_table_blocks.append(f"the following tables collectively represent {prev_key}:")
            df = conn.execute(f'SELECT * FROM "{table.table.table_name}" ORDER BY rowid;').df()
            # shuffle the dataframe to make sure that the query is not generated based on the first 5 rows (which would
            # be biased)
            random_state = int(hashlib.sha256(bytes(f"{query.golden_query}-{ix}", "utf-8")).hexdigest(), 16) % 1000000
            df = df.sample(frac=1, random_state=random_state).reset_index(drop=True)
            required_table_blocks.append(
                f"Table: {table.table.table_name}\n{build_df_preview(df, 5, None, csv.QUOTE_MINIMAL)}"
            )

    prompt = f"""
You are a data expert working on a dataset of SQL queries over data lakes. You are given a suggested natural language information need and a list of tables that are relevant for this information need. Your task is to concretize the given information need and write a SQL query which answers it based on the relevant tables.

# Suggested Information Need

{query.information_need}

# List of Relevant Tables

{"\n\n\n".join(required_table_blocks)}

# Your Task

Your task is to concretize the given information need and write a SQL query (DuckDB dialect) which answers it based on the relevant tables. In addition to the SQL query, you should generate a title of the result table which explains what data it contains. This title will be displayed together with the result table, so don't include any redundant information (e.g., the schema).

- You should change the names of the columns in the result table to make the result table easier to understand. However, they should still be typical database column names.
- If the information need is broad (e.g., "provide information"), you can include additional columns to paint a complete picture.
- If the information need references a specific/given value, select it from the available sample data and mention the value in the title of the result table.
- There are often multiple tables collectively representing the same concept (e.g., country, station, etc.), and the query must handle this by including all of them in appropriate views using UNION or UNION ALL.
- There is often overlap between tables, so you should write your query to account for that by removing duplicates where this is necessary.
- If the information need is not suitable to be answered by a relational table, think about which computation (e.g., aggregation, count) would make sense, and write the SQL query and result table title accordingly.
- If the query requires computations (e.g., group by, aggregation) or filtering, they should be roughly described in the title, but without mentioning concrete columns etc.
- Don't introduce filler values for missing values, and instead use a narrower set of columns or filter out rows with missing values. Don't include data cleaning such as TRIM unless you see in the sample data that this is necessary. Clearly specify which columns of the result table are not allowed to be NULL.
- All query results should be ordered by a simple order by clause (e.g., some of the columns) to be deterministically ordered. However, avoid overly complex ORDER BY clauses.
- Avoid non-atomic values in the result table and instead use aggregations such as COUNT, SUM, MIN, MAX, etc.
- If you expect the result table to be longer than 100 rows, add a LIMIT clause to limit it to 100 rows. Include this limit in the title.
- Make sure that all filter conditions are mentioned in the title, but do not reference specific column names.
- Make sure that all orderings and groupings are clear from the title.
- Don't overcomplicate things. Assume that the data is clean and write the simplest query that answers the information need.
- The title of the result table should be based on the query and the result table, and not on the information need.
- THE TITLE OF THE RESULT TABLE SHOULD NEVER EXPLICITLY REFERENCE INDIVIDUAL TABLES OR THEIR COLUMNS.

Answer with a single JSON object (no code fences) like this:

{{"sql_query": "<the SQL query>", "title": "<the title of the result table>"}}
""".strip()

    request = {
        "model": llm_model,
        "seed": llm_seed,
        "reasoning_effort": llm_reasoning_effort,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": prompt}],
    }
    response = llms.execute(request, budget=None)
    content = response["choices"][0]["message"]["content"]
    response = MakeGoldenQueryResponse.model_validate_json(content)
    assert response.sql_query != "", "empty golden query"
    query.golden_query = sqlglot.parse_one(response.sql_query, dialect="duckdb").sql(dialect="duckdb", pretty=True)
    query.title = response.title
    return query


def execute_golden_queries(
        lake_path: pathlib.Path,
        tables: list[AnnotatedTable],
        queries: list[Query],
) -> tuple[list[Query], collections.Counter[str]]:
    failures = collections.Counter()
    with duckdb.connect(database=lake_path, read_only=True) as conn:
        res = []
        for query in tqdm.tqdm(queries, "executing golden queries"):
            try:
                res.append(execute_golden_query(conn, tables, query))
            except Exception as e:
                failures["execution_failed"] += 1
                logger.error(f"{failures['execution_failed']}. failed to execute golden query, skip this query: {e}")
    return res, failures


def execute_golden_query(conn: duckdb.DuckDBPyConnection, tables: list[AnnotatedTable], query: Query) -> Query:
    query.result_df = conn.execute(query.golden_query).df()
    res_idealistic = json.loads(
        conn.execute(f"SELECT json_serialize_sql($${query.idealistic_query}$$);").df().iat[0, 0]
    )
    idealistic_required_tables = extract_base_tables_rec(res_idealistic)
    logging.info(f"num tables in idealistic query: {len(idealistic_required_tables)}")

    res = json.loads(conn.execute(f"SELECT json_serialize_sql($${query.golden_query}$$);").df().iat[0, 0])
    required_tables = extract_base_tables_rec(res)
    required_tables = [t.lower() for t in required_tables]
    required_tables = sorted(required_tables)
    assert len({t.table.table_name.lower() for t in tables}) == len(tables), "table names not case insensitive"
    table_by_name = {t.table.table_name.lower(): t for t in tables}
    new_required_tables = []
    for table in required_tables:
        if table in table_by_name.keys():  # golden queries can contain CTEs, which make additional base tables
            new_required_tables.append(table_by_name[table])
    if len(query.required_tables) != len(new_required_tables):
        logger.info(f"num required tables: before: {len(query.required_tables)}, after: {len(new_required_tables)}")
    query.required_tables = new_required_tables
    return query


def extract_base_tables_rec(o) -> set[str]:
    res = set()
    if isinstance(o, dict):
        if "type" in o.keys() and o["type"] == "BASE_TABLE":
            res.add(o["table_name"])
        else:
            for v in o.values():
                res.update(extract_base_tables_rec(v))
    elif isinstance(o, list):
        for v in o:
            res.update(extract_base_tables_rec(v))
    else:
        pass  # not a container, do nothing
    return res


def filter_golden_queries(
        lake_path: pathlib.Path, queries: list[Query]
) -> tuple[list[Query], collections.Counter[str]]:
    res = []
    discards = collections.Counter()
    with duckdb.connect(database=lake_path, read_only=True) as conn:
        for query in tqdm.tqdm(queries, "filtering golden queries"):
            if query.result_df.empty:
                discards["result_table_empty"] += 1
                logger.info(f"golden query with empty result table: {query.golden_query}")
                continue
            if len(query.result_df.index) < 2:
                discards["result_table_less_than_2_rows"] += 1
                logger.info(f"discard golden query where result table contains less than 2 rows: {query.golden_query}")
                continue
            if len(query.result_df.index) > 200:
                discards["result_table_more_than_200_rows"] += 1
                logger.info(
                    f"discard golden query where result table contains more than 200 rows: {query.golden_query}"
                )
                continue
            if not is_query_deterministic(conn, query.golden_query):
                discards["result_table_not_deterministic"] += 1
                logger.info(f"discard golden query with non-deterministic result table: {query.golden_query}")
                continue
            res.append(query)
    return res, discards


def is_query_deterministic(conn: duckdb.DuckDBPyConnection, query: str) -> bool:
    result_df = conn.execute(query).df()
    for _ in range(20):
        res = conn.execute(query).df()
        if not result_df.equals(res):
            return False
    return True


def make_idealistic_queries(
        queries: list[Query],
        llm_model: str,
        llm_seed: int,
        llm_reasoning_effort: str,
        n_jobs: int,
) -> list[Query]:
    params = [(query, llm_model, llm_seed, llm_reasoning_effort) for query in queries]
    queries = pqdm.threads.pqdm(
        params,
        make_idealistic_query,
        n_jobs=n_jobs,
        argument_type="args",
        exception_behaviour="immediate",
        desc="make idealistic queries",
    )
    return queries


class MakeIdealisticQueryResponse(pydantic.BaseModel):
    sql_query: str


def make_idealistic_query(
        query: Query,
        llm_model: str,
        llm_seed: int,
        llm_reasoning_effort: str,
) -> Query:
    prompt = f"""
You are a SQL and database expert. You are given a natural language information need and an excerpt of its ground truth result table. Your task is to imagine the ideal database schema to answer the given information need and then write a SQL query which would produce the given result table from that schema.

# Information Need

{query.title}

# Ground-truth Result Table

{build_df_preview(query.result_df, max(5, min(100, len(query.result_df.index) - 2)), None, csv.QUOTE_MINIMAL)}

# Your Task

Your task is to imagine the ideal database schema to answer the given information need and then write the simplest possible SQL query which would produce the given result table from that schema.

- Since the database schema is ideal, the SQL query should be quite simple.
- For example, there should be no renaming, complex joins, etc. required.
- Do not guess additional filter conditions based on what is shown in the result table excerpt.

Answer with a single JSON object (no code fences) like this:

{{"sql_query": "<the SQL query>"}}
""".strip()

    request = {
        "model": llm_model,
        "seed": llm_seed,
        "reasoning_effort": llm_reasoning_effort,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": prompt}],
    }
    response = llms.execute(request, budget=None)
    content = response["choices"][0]["message"]["content"]
    response = MakeIdealisticQueryResponse.model_validate_json(content)
    assert response.sql_query != "", "empty idealistic query"
    query.idealistic_query = sqlglot.parse_one(response.sql_query, dialect="duckdb").sql(dialect="duckdb", pretty=True)
    return query


def check_queries(
        queries: list[Query],
        llm_model: str,
        llm_seed: int,
        llm_reasoning_effort: str,
        n_jobs: int,
) -> list[Query]:
    params = [(query, llm_model, llm_seed, llm_reasoning_effort) for query in queries]
    queries = pqdm.threads.pqdm(
        params,
        check_query,
        n_jobs=n_jobs,
        argument_type="args",
        exception_behaviour="immediate",
        desc="semantically check queries",
    )
    return queries


class CheckQueryResponse(pydantic.BaseModel):
    semantic_differences: list[str]


def check_query(
        query: Query,
        llm_model: str,
        llm_seed: int,
        llm_reasoning_effort: str,
) -> Query:
    prompt = f"""
You are a SQL and database expert. You are given two SQL queries: a simple SQL query and a hard SQL query. Both queries should produce the same result, albeit from different database schemas. The hard SQL query also contains additional data cleaning parts, which are intentional.

# Simple SQL Query

{query.idealistic_query}

# Hard SQL Query

{query.golden_query}

# Your Task

Your task is to check the two queries for semantic differences which cannot be explained by the different underlying database schemas. These are important errors that we must catch.

- Do not mention any data cleaning changes, such as type conversions, string normalization, NULL handling/filtering, duplicate handling, etc.
- Differences in base tables and columns are intentional due to the differences between the schemas, so do not mention them.
- Differences in tie breakers for ordering are okay (do not mention them), but the general ordering (especially sort order) must be the same.
- The hard query sometimes has to compute values that are just assumed to be part of the schema in the simple query. This is intentional, so don't mention it.

Answer with a single JSON object (no code fences) like this:

{{"semantic_differences": ["<important semantic difference>", "<another important semantic difference>"]}}
""".strip()

    request = {
        "model": llm_model,
        "seed": llm_seed,
        "reasoning_effort": llm_reasoning_effort,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": prompt}],
    }
    response = llms.execute(request, budget=None)
    content = response["choices"][0]["message"]["content"]
    response = CheckQueryResponse.model_validate_json(content)
    query.warnings = response.semantic_differences
    return query


class SummarizedWarningResponse(pydantic.BaseModel):
    description: str
    cases: list[int]


class SummarizeWarningsResponse(pydantic.BaseModel):
    semantic_differences: list[SummarizedWarningResponse]


def summarize_warnings(
        queries: list[Query],
        llm_model: str,
        llm_seed: int,
        llm_reasoning_effort: str,
) -> dict[str, int]:
    logger.info("summarizing warnings")
    warnings = [sd for query in queries for sd in query.warnings]
    prompt = f"""
You are a SQL and database expert. In an experiment we conducted there are pairs of SQL queries. Each pair consists of a simple SQL query and a hard SQL query, and they should produce the same result, albeit from different database schemas. You are given a list of semantic differences between simple and hard queries, which should obviously not appear. Your task is to group these semantic differences into clusters and provide a short summary (1-2 sentences) for each cluster.

# List of semantic differences

{"\n".join(f"{idx + 1}. {sd}" for idx, sd in enumerate(warnings))}

# Your Task

Your task is to group the semantic differences into clusters and provide a short summary (1 sentence) for each cluster.

Answer with a single JSON object (no code fences) like this:

{{"semantic_differences": [{{"description": "<description of the kind of semantic difference>", "cases": [<index of first case>, <index of second case>]}}]}}
""".strip()

    request = {
        "model": llm_model,
        "seed": llm_seed,
        "reasoning_effort": llm_reasoning_effort,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": prompt}],
    }
    response = llms.execute(request, budget=None)
    content = response["choices"][0]["message"]["content"]
    response = SummarizeWarningsResponse.model_validate_json(content)
    warnings = {sd.description: len(sd.cases) for sd in response.semantic_differences}
    warnings = {k: v for k, v in sorted(warnings.items(), key=lambda item: item[1], reverse=True)}
    return warnings


def find_potentially_missing_tables_for_queries(
        tables: list[AnnotatedTable],
        queries: list[Query],
        llm_model: str,
        llm_seed: int,
        llm_reasoning_effort: str,
        n_jobs: int,
) -> list[Query]:
    params = [(tables, query, llm_model, llm_seed, llm_reasoning_effort) for query in queries]
    queries = pqdm.threads.pqdm(
        params,
        find_potentially_missing_tables_for_query,
        n_jobs=n_jobs,
        argument_type="args",
        exception_behaviour="immediate",
        desc="finding potentially missing tables",
    )
    return queries


class FindPotentiallyMissingTablesResponse(pydantic.BaseModel):
    relevant_tables: list[str]


def find_potentially_missing_tables_for_query(
        tables: list[AnnotatedTable],
        query: Query,
        llm_model: str,
        llm_seed: int,
        llm_reasoning_effort: str,
) -> Query:
    blocks = []
    names_of_required_tables = {
        t.table.table_name if isinstance(t, AnnotatedTable) else t for t in query.required_tables
    }
    for table in tables:
        if table.table.table_name not in names_of_required_tables:
            blocks.append(
                f"{table.table.table_name}({', '.join(column.column_name for column in table.table.columns[:10])}{', ...' if len(table.table.columns) > 10 else ''})"
            )

    prompt = f"""
You are a SQL and database expert. You are given a natural language information need with two example SQL queries, as well as a list of table schemas. Your task is to rank the tables based on how likely they are required to answer the given information need.

# First SQL Query

{query.idealistic_query}

# Second SQL Query

{query.golden_query}

# List of Tables

{"\n".join(blocks)}

# Your Task

Your task is to rank the tables based on how likely they are required to answer the given information need. Provide the top 15 tables.

- The two SQL queries are examples, so the actual tables may have different names.

Answer with a single JSON object (no code fences) like this:

{{"relevant_tables": ["<name of most likely table>", "<name of second most likely table>"]}}
""".strip()

    request = {
        "model": llm_model,
        "seed": llm_seed,
        "reasoning_effort": llm_reasoning_effort,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": prompt}],
    }
    response = llms.execute(request, budget=None)
    content = response["choices"][0]["message"]["content"]
    response = FindPotentiallyMissingTablesResponse.model_validate_json(content)
    query.potentially_missing_tables = response.relevant_tables
    return query


def annotate_queries(
        queries: list[Query],
        llm_model: str,
        llm_seed: int,
        llm_reasoning_effort: str,
        n_jobs: int,
) -> list[Query]:
    params = [(query, llm_model, llm_seed, llm_reasoning_effort) for query in queries]
    queries = pqdm.threads.pqdm(
        params,
        annotate_query,
        n_jobs=n_jobs,
        argument_type="args",
        exception_behaviour="immediate",
        desc="annotate queries",
    )
    return queries


class AnnotateQueryDifficultiesResponse(pydantic.BaseModel):
    misnaming: bool
    column_mismatch: bool
    horizontal_table_mismatch: bool
    vertical_table_mismatch: bool
    incorrect_filter_condition: bool
    missing_computation: bool
    duplicates: bool
    noisy_data: bool


class AnnotateQueryResponse(pydantic.BaseModel):
    difficulty_tags: AnnotateQueryDifficultiesResponse


def annotate_query(
        query: Query,
        llm_model: str,
        llm_seed: int,
        llm_reasoning_effort: str,
) -> Query:
    prompt = f"""
You are a SQL and database expert. You are given two SQL queries: a simple SQL query and a hard SQL query. The hard SQL query adapts the simple SQL query to a more complicated schema, which involves specific translation difficulties. Your task is to determine which of these apply to the given hard SQL query.

# Simple SQL Query

{query.idealistic_query}

# Hard SQL Query

{query.golden_query}

# Your Task

The hard SQL query adapts the simple SQL query to a more complicated schema, which involves specific translation difficulties. Your task is to determine which of these apply to the given hard SQL query by annotating it with difficulty tags. If there are (multiple) CTEs in the hard SQL query, treat all of them as part of the hard SQL query.

There are the following difficulty tags:

- misnaming: the simple SQL query uses a table/column name that is different from those in the complicated schema used by the hard SQL query (e.g., the hard SQL query has to rename it in the select clause, or it has to use a different name in a filter/join condition, etc.)
- column_mismatch: one column in the simple SQL query corresponds to multiple columns in the complicated schema of the hard SQL query, or vice versa (e.g., the simple SQL query assumes a column `name`, but it is actually two columns `first_name` and `last_name` in the complicated schema of the hard SQL query) 
- horizontal_table_mismatch: one table in the simple SQL query corresponds to a join of multiple tables in the complicated schema of the hard SQL query, or vice versa
- vertical_table_mismatch: one table in the simple SQL query corresponds to a union of multiple tables in the complicated schema of the hard SQL query, or vice versa
- incorrect_filter_condition: the simple SQL query uses a filter condition (value) that would be incorrect in the complicated schema of the hard SQL query
- missing_computation: the simple SQL query is missing computations that the hard SQL query contains (e.g., the schema of the simple SQL query already contains the pre-computed values, which do not exist in the complicated schema of the hard SQL query)
- duplicates: the hard SQL query handles duplicates (e.g., using DISTINCT or UNION), which the simple SQL query does not handle
- noisy_data: the hard SQL query handles noisy data, such as data type conversions which the simple SQL query does not handle (e.g., using CAST operations), formatting issues which the simple SQL query does not handle (e.g., using TRIM operations), or multiple representations for the same concept which the simple SQL query does not handle (e.g., using 'EUR' vs. '€')

Answer with true for each of the difficulty tags if at least one such case exists, and with false if no such case exists.

Answer with a single JSON object (no code fences) like this:

{{"difficulty_tags": {{"misnaming": <true or false>, "column_mismatch": <true or false>, "horizontal_table_mismatch": <true or false>, "vertical_table_mismatch": <true or false>, "incorrect_filter_condition": <true or false>, "missing_computation": <true or false>, "duplicates": <true or false>, "noisy_data": <true or false>}}}}
""".strip()

    request = {
        "model": llm_model,
        "seed": llm_seed,
        "reasoning_effort": llm_reasoning_effort,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "user", "content": prompt}],
    }
    response = llms.execute(request, budget=None)
    content = response["choices"][0]["message"]["content"]
    response = AnnotateQueryResponse.model_validate_json(content)
    query.difficulty_tags = []
    if response.difficulty_tags.misnaming:
        query.difficulty_tags.append("misnaming")
    if response.difficulty_tags.column_mismatch:
        query.difficulty_tags.append("column_mismatch")
    if response.difficulty_tags.horizontal_table_mismatch:
        query.difficulty_tags.append("horizontal_table_mismatch")
    if response.difficulty_tags.vertical_table_mismatch:
        query.difficulty_tags.append("vertical_table_mismatch")
    if response.difficulty_tags.incorrect_filter_condition:
        query.difficulty_tags.append("incorrect_filter_condition")
    if response.difficulty_tags.missing_computation:
        query.difficulty_tags.append("missing_computation")
    if response.difficulty_tags.noisy_data:
        query.difficulty_tags.append("noisy_data")

    difficulty_score = len(query.difficulty_tags) + len(query.required_tables)
    if difficulty_score < 8:
        query.difficulty = "easy"
    elif difficulty_score < 13:
        query.difficulty = "medium"
    else:
        query.difficulty = "hard"

    return query


SEP = "\n\n" + "--" * 50 + "\n" + "--" * 50 + "\n\n"


def queries_to_sql(examples: list[Query]) -> str:
    return SEP.join(query_to_sql(idx, e) for idx, e in enumerate(examples))


def query_to_sql(idx: int, query: Query) -> str:
    warnings_md = "\n".join(f"-- {t}" for t in query.warnings)
    warnings_md = f"---- Warnings\n{warnings_md}\n" if warnings_md != "" else ""
    idealistic_query = query.idealistic_query
    if not idealistic_query.endswith(";"):
        idealistic_query = idealistic_query + ";"
    golden_query = query.golden_query
    if not golden_query.endswith(";"):
        golden_query = golden_query + ";"

    return f"""-------- Instance {idx}

--{query.title}

---- Idealistic Query

{idealistic_query}

---- Golden Query

{golden_query}

{warnings_md}
---- Comments (including REMOVE QUERY removes this query)
--
--
--

---- Annotations
-- Difficulty tags: {", ".join(query.difficulty_tags)}
-- Required tables: {", ".join(t.table.table_name if isinstance(t, AnnotatedTable) else t for t in query.required_tables)}
-- Potentially missing tables: {", ".join(t.table.table_name if isinstance(t, AnnotatedTable) else t for t in query.potentially_missing_tables)}
"""


def sql_to_queries(sql_str: str, limit_indices: list[int] | None) -> tuple[list[Query], collections.Counter[str]]:
    queries = []
    removed = collections.Counter()
    for i, s in enumerate(sql_str.split(SEP)):
        if limit_indices is not None and i not in limit_indices:
            continue
        q, r = sql_to_query(s)
        removed += r
        if q is not None:
            queries.append(q)
    return queries, removed


def sql_to_query(sql_str: str) -> tuple[Query | None, collections.Counter[str]]:
    pattern = r"---- Idealistic Query\s*([\s\S]*?)\s*---- Golden Query\s*([\s\S]*?)\s*(?:---- Warnings[\s\S]*?)?---- Comments.*\s*([\s\S]*?)\s*---- Annotations"
    match = re.search(pattern, sql_str.strip())
    idealistic_query = match.group(1).strip()
    if idealistic_query.endswith(";"):
        idealistic_query = idealistic_query[:-1]
    golden_query = match.group(2).strip()
    if golden_query.endswith(";"):
        golden_query = golden_query[:-1]
    comments = match.group(3).strip().replace("--", "").strip()

    if "REMOVE QUERY" not in comments.upper():
        return Query(
            abstract_goal=None,  # no longer needed
            information_need=None,  # no longer needed
            required_tables=[],  # recomputed
            title=None,  # no longer needed
            result_df=None,  # no longer needed
            idealistic_query=sqlglot.parse_one(idealistic_query, dialect="duckdb").sql(dialect="duckdb", pretty=True),
            warnings=None,  # no longer needed
            golden_query=sqlglot.parse_one(golden_query, dialect="duckdb").sql(dialect="duckdb", pretty=True),
            potentially_missing_tables=None,  # no longer needed
            difficulty_tags=None,  # recomputed
            difficulty=None,  # recomputed
        ), collections.Counter()
    else:
        logger.info(f"discarding query removed by human, reason: {comments}")
        return None, collections.Counter(["removed_by_human_checker"])
