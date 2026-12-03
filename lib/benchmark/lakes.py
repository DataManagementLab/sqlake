import attrs
import cattrs
import collections
import duckdb
import functools
import hashlib
import json
import logging
import pandas as pd
import pathlib
import pqdm.threads
import pydantic
import random
import tqdm

from lib import llms
from lib.benchmark.wikidbs import Schema, Table

logger = logging.getLogger(__name__)


@attrs.define
class AnnotatedTable:
    schema: Schema
    table: Table
    is_first: bool

    @functools.cached_property
    def key(self) -> str:
        if self.is_first:
            return self.schema.wikidata_property_label
        else:
            return self.table.alternative_table_names[-1]


def load_annotated_tables(table_path: pathlib.Path) -> list[AnnotatedTable]:
    tables = []
    with open(table_path, encoding="utf-8") as file:
        for line in tqdm.tqdm(file, "loading annotated tables"):
            if line:
                tables.append(cattrs.structure(json.loads(line), AnnotatedTable))
    return tables


def save_annotated_tables(tables_path: pathlib.Path, tables: list[AnnotatedTable]) -> None:
    with open(tables_path, "w", encoding="utf-8") as file:
        for table in tables:
            file.write(json.dumps(cattrs.unstructure(table)))
            file.write("\n")


@attrs.define
class AnnotatedTableCluster:
    tables: list[AnnotatedTable]

    @functools.cached_property
    def key(self) -> str:
        assert len(set(table.key for table in self.tables)) == 1
        return self.tables[0].key

    @functools.cached_property
    def table_names(self) -> collections.Counter[str]:
        return collections.Counter(table.table.table_name for table in self.tables)

    @functools.cached_property
    def alternative_table_names(self) -> collections.Counter[str]:
        return collections.Counter(
            table_name for table in self.tables for table_name in table.table.alternative_table_names
        )

    @functools.cached_property
    def column_names(self) -> collections.Counter[str]:
        return collections.Counter(column.column_name for table in self.tables for column in table.table.columns)


def extract_schemas_from_wikidbs(schemas_path: pathlib.Path, wikidbs_dir: pathlib.Path) -> None:
    db_dirs = sorted(wikidbs_dir.glob("*/*/"))
    logger.info(f"found {len(db_dirs)} database directories in {wikidbs_dir}")
    with open(schemas_path, "w", encoding="utf-8") as file:
        for db_dir in tqdm.tqdm(db_dirs, "extracting schemas from wikidbs"):
            with open(db_dir / "schema.json", encoding="utf-8") as f:
                file.write(json.dumps(json.loads(f.read())))  # remove indents
                file.write("\n")


def load_schemas(schemas_path: pathlib.Path) -> list[Schema]:
    schemas = []
    with open(schemas_path, encoding="utf-8") as file:
        for line in tqdm.tqdm(file, "loading schemas"):
            if line:
                schemas.append(cattrs.structure(json.loads(line), Schema))
    return schemas


def make_annotated_tables(schemas: list[Schema]) -> list[AnnotatedTable]:
    tables = []
    for schema in tqdm.tqdm(schemas, "making annotated tables"):
        for ix, table in enumerate(schema.tables):
            tables.append(AnnotatedTable(schema, table, ix == 0))
    return tables


def cluster_tables(tables: list[AnnotatedTable]) -> list[AnnotatedTableCluster]:
    tables_by_key = collections.defaultdict(lambda: AnnotatedTableCluster([]))
    for table in tqdm.tqdm(tables, "clustering tables"):
        tables_by_key[table.key].tables.append(table)
    return list(tables_by_key.values())


class RankClustersResponse(pydantic.BaseModel):
    table_ranking: list[str]


def rank_clusters(
        clusters: list[AnnotatedTableCluster],
        num_clusters: int,
        llm_model: str,
        llm_seed: int,
        llm_reasoning_effort: str,
) -> list[AnnotatedTableCluster]:
    logger.info("ranking clusters")
    clusters_by_block_name = {cluster.key: cluster for cluster in clusters}

    ranked_clusters = []
    rank_step_size = 50
    while len(ranked_clusters) < num_clusters:
        blocks = []
        for block_name, cluster in clusters_by_block_name.items():
            blocks.append(f"{block_name}({', '.join(name for name, _ in cluster.column_names.most_common(5))})")

        prompt = f"""
You are curating a data lake about **transportation**. You are given a list of table schemas (note that only the most important columns are shown for each table) and your task is to rank them by how likely they would appear in the data lake of a transportation company. Rank from most likely to least likely, and include the top {min(rank_step_size, len(blocks))} tables in the ranking! Some tables are obvious candidates, but also think about what information a transportation company must know to operate besides its own core business data.

# List of Tables

{"\n".join(blocks)}

Answer with a single JSON object (no code fences) like this:

{{"table_ranking": ["<name of 1st most relevant table>", "<name of 2nd most relevant table>"]}}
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
        response = RankClustersResponse.model_validate_json(content)
        table_ranking = response.table_ranking

        assert len(table_ranking) == min(rank_step_size, len(blocks))
        assert len(table_ranking) == len(set(table_ranking))
        for table in table_ranking:
            ranked_clusters.append(clusters_by_block_name.pop(table))
    return ranked_clusters[:num_clusters]


class SortClustersCoherentlyResponse(pydantic.BaseModel):
    sorted_table_indices: list[int]


def sort_clusters_coherently(
        clusters: list[AnnotatedTableCluster],
        llm_model: str,
        llm_seed: int,
        llm_reasoning_effort: str,
) -> list[AnnotatedTableCluster]:
    blocks = []
    idx_to_cluster = {}
    for idx, cluster in enumerate(clusters, start=1):
        idx_to_cluster[idx] = cluster
        blocks.append(
            f"{idx}. {cluster.key}({', '.join(column_name for column_name, _ in cluster.column_names.most_common(20))})"
        )

    prompt = f"""
You are a data expert. You are given a list of table schemas and your task it to sort them coherently so that related tables are close to each other.

# List of Tables

{"\n".join(blocks)}

# Your Task

Your task it to sort the given tables coherently so that related tables are close to each other.

Answer with a single JSON object (no code fences) like this:

{{"sorted_table_indices": [<index of first table>, <index of second table>]}}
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
    response = SortClustersCoherentlyResponse.model_validate_json(content)
    indices = response.sorted_table_indices

    assert len(indices) == len(set(indices))
    assert len(indices) == len(clusters)

    clusters = []
    for idx in indices:
        clusters.append(idx_to_cluster[idx])

    return clusters


class DedupClustersResponse(pydantic.BaseModel):
    selected_table_indices: list[int]


def dedup_clusters(
        clusters: list[AnnotatedTableCluster],
        num_clusters: int,
        llm_model: str,
        llm_seed: int,
        llm_reasoning_effort: str,
) -> list[AnnotatedTableCluster]:
    blocks = []
    idx_to_cluster = {}
    for idx, cluster in enumerate(clusters, start=1):
        idx_to_cluster[idx] = cluster
        blocks.append(
            f"{idx}. {cluster.key}({', '.join(column_name for column_name, _ in cluster.column_names.most_common(20))}) other names for this table to consider for avoiding overlap: {", ".join(name for name, _ in cluster.table_names.most_common(3))}"
        )

    prompt = f"""
You are a data expert. You are given a list of table schemas. There are large overlaps between some of the tables and your task it to select a deduplicated subset of {num_clusters} tables, each of which covers one distinct concept that is closely related to the transportation industry.

# List of Tables

{"\n".join(blocks)}

# Your Task

Your task it to select a deduplicated subset of {num_clusters} tables, each of which covers one distinct concept that is closely related to the transportation industry.

- Think about which types of entities are represented by the tables. Make sure to select tables which represent different types of entities.
- Try to cover as many distinct concepts as possible by minimizing the (attribute) overlap between the tables.
- When there are multiple similar tables for a topic, pick the one with the most commonly-understood table name (e.g. pick city instead of human settlement). Avoid technocratic terms (e.g. administrative territorial entity) and niche terms (e.g. Köppen climate classification, vehicle normally used, driving side, etc.).
- Avoid selecting tables which are super- or subclasses of other selected tables (e.g. don't select lake and body of water or person and designer).
- Avoiding overlap is more important than relatedness to transportation industry.

Answer with a single JSON object (no code fences) like this:

{{"selected_table_indices": [<index of first table>, <index of second table>]}}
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
    response = DedupClustersResponse.model_validate_json(content)
    indices = response.selected_table_indices

    assert len(indices) == len(set(indices))
    assert len(indices) == num_clusters

    clusters = []
    for idx in indices:
        clusters.append(idx_to_cluster[idx])

    return clusters


def select_tables_for_clusters(
        clusters: list[AnnotatedTableCluster],
        max_num_tables_per_cluster: int,
        llm_model: str,
        llm_seed: int,
        llm_reasoning_effort: str,
        n_jobs: int,
) -> list[AnnotatedTable]:
    params = [(cluster, max_num_tables_per_cluster, llm_model, llm_seed, llm_reasoning_effort) for cluster in clusters]
    tables = pqdm.threads.pqdm(
        params,
        select_tables_for_cluster,
        n_jobs=n_jobs,
        argument_type="args",
        exception_behaviour="immediate",
        desc="selecting tables for clusters",
    )
    return sum(tables, start=[])


class SelectTableFromClusterResponse(pydantic.BaseModel):
    table_indices: list[int]


def select_tables_for_cluster(
        cluster: AnnotatedTableCluster,
        max_num_tables_per_cluster: int,
        llm_model: str,
        llm_seed: int,
        llm_reasoning_effort: str,
) -> list[AnnotatedTable]:
    if len(cluster.tables) == 1:
        return cluster.tables

    max_num_tables_per_cluster = min(max_num_tables_per_cluster, len(cluster.tables))
    random_state = int(hashlib.sha256(bytes(f"{cluster.key}", "utf-8")).hexdigest(), 16) % 1000000
    targets = list(range(1, max_num_tables_per_cluster + 1))
    weights = [0.1 + t / len(cluster.tables) for t in targets]
    target_num_tables = random.Random(random_state).choices(targets, weights=weights)[0]
    logger.info(f"num tables: {len(cluster.tables)}, target num tables: {target_num_tables}")
    blocks = []
    for idx, table in enumerate(cluster.tables):
        if len(cluster.tables) > 300:
            blocks.append(f"{idx + 1}. from {table.schema.database_name}: {table.table.table_name}(...)")
        elif len(cluster.tables) > 100:
            blocks.append(
                f"{idx + 1}. from {table.schema.database_name}: {table.table.table_name}({', '.join(column.column_name for column in table.table.columns[:10])})"
            )
        else:
            blocks.append(
                f"{idx + 1}. from {table.schema.database_name}: {table.table.table_name}({', '.join(column.column_name for column in table.table.columns[:30])})"
            )

    prompt = f"""
You are curating a data lake about **transportation**. You are given a list of very similar table schemas providing information about *{cluster.key}* as well as their origin. Your task is to determine the top {target_num_tables} tables which would best fit the data lake.

When selecting the tables, think about their origin as well as which of them fit the *{cluster.key}* theme most closely, among other by having table names which are highly similar to *{cluster.key}*.

# List of Tables

{"\n".join(blocks)}

Answer with a single JSON object (no code fences) like this:

{{"table_indices": [<integer index of first fitting table>, <integer index of second fitting table>]}}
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
    response = SelectTableFromClusterResponse.model_validate_json(content)
    assert len(response.table_indices) == len(set(response.table_indices))
    assert len(response.table_indices) == target_num_tables

    return [cluster.tables[idx - 1] for idx in response.table_indices]


def rename_tables(
        tables: list[AnnotatedTable],
        llm_model: str,
        llm_seed: int,
        llm_reasoning_effort: str,
) -> list[AnnotatedTable]:
    names = []
    for table in tables:
        if table.table.table_name.lower() not in [n.lower() for n in names]:
            names.append(table.table.table_name.lower())
        else:
            table = rename_table(table, names, llm_model, llm_seed, llm_reasoning_effort)
            names.append(table.table.table_name)
    return tables


class RenameTableResponse(pydantic.BaseModel):
    new_table_name: str


def rename_table(
        table: AnnotatedTable,
        names: list[str],
        llm_model: str,
        llm_seed: int,
        llm_reasoning_effort: str,
) -> AnnotatedTable:
    prompt = f"""
You are an expert at creating database schemas. You are given a table schema and a list of previous table names. The given table has a name that already appears in the list or previous names, so you need to create a new table name for it. The name should be based on the previous name and should use generic techniques to avoid the name duplication (e.g. by appending a suffix like _01, switching between singular/plural, etc.). Note that casing is ignored, so using a previous name with different casing is not allowed. Nevertheless, you should stick to the casing style of the original table name if possible.

# List of Previous Table Names

{"\n".join(names)}

# Given Table with Duplicate Name

{table.table.table_name}({', '.join(column.column_name for column in table.table.columns)})

Answer with a single JSON object (no code fences) like this:

{{"new_table_name": "<the new name for the table>"}}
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
    response = RenameTableResponse.model_validate_json(content)
    assert len(response.new_table_name) > 0
    assert response.new_table_name.lower() not in [n.lower() for n in names]

    table.table.alternative_table_names = [table.table.table_name] + table.table.alternative_table_names
    logger.info(f"renaming {table.table.table_name} to {response.new_table_name}")
    table.table.table_name = response.new_table_name
    return table


def load_tables_into_duckdb(wikidbs_dir: pathlib.Path, lake_path: pathlib.Path, tables: list[AnnotatedTable]) -> None:
    with duckdb.connect(database=lake_path) as conn:
        for table in tqdm.tqdm(tables, "loading tables into duckdb"):
            db_paths = sorted(wikidbs_dir.glob(f"*/* {table.schema.database_name}/"))
            assert len(db_paths) == 1
            db_path = db_paths[0]
            table_path = db_path / "tables" / table.table.file_name
            df = pd.read_csv(table_path)  # noqa: F841
            conn.execute(f'CREATE TABLE "{table.table.table_name}" AS SELECT * FROM df;')
        conn.commit()
