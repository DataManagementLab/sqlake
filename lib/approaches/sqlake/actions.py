import abc
import attrs
import logging
import numpy as np
import pandas as pd
import pydantic
import scipy.stats
import typing
from sklearn.metrics.pairwise import cosine_similarity

from lib import llms
from lib.approaches.sqlake.join_graph import (
    find_best_join_paths,
)
from lib.approaches.sqlake.state import (
    JoinPath,
    JoinPathsArtifact,
    LakeTableArtifact,
    SQLExecutionResultArtifact,
    State,
    TableRankingArtifact,
    ValueOccurrence,
    ValueOccurrencesArtifact,
)
from lib.config import RunConfig
from lib.lake import build_df_preview

logger = logging.getLogger(__name__)


class BaseActionArgs(pydantic.BaseModel, abc.ABC):
    pass


@attrs.define
class BaseAction(abc.ABC):
    name: typing.ClassVar[str]
    args_model: typing.ClassVar[type[BaseActionArgs]]
    registry: typing.ClassVar[dict[str, type["BaseAction"]]] = {}
    config: RunConfig

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        BaseAction.registry[cls.name] = cls

    @classmethod
    @abc.abstractmethod
    def definition(cls) -> dict:
        raise NotImplementedError()

    @abc.abstractproperty
    def signature(self) -> str:
        raise NotImplementedError()

    @abc.abstractmethod
    def execute(self, by: str, state: State, trace: dict) -> str:
        raise NotImplementedError()


class SearchTableActionArgs(BaseActionArgs):
    table_name: str
    column_names: list[str]


@attrs.define
class SearchTableAction(BaseAction):
    name: typing.ClassVar[str] = "search_table"
    args_model: typing.ClassVar[type[SearchTableActionArgs]] = SearchTableActionArgs
    table_name: str
    column_names: list[str]

    @typing.override
    @classmethod
    def definition(cls) -> dict:
        return {
            "type": "function",
            "name": cls.name,
            "description": "Search the data lake for specific tables",
            "parameters": {
                "type": "object",
                "properties": {
                    "table_name": {
                        "type": "string",
                        "description": "The name of the table to search for",
                    },
                    "column_names": {
                        "type": "array",
                        "description": "The names of columns the table should have (can be empty)",
                        "items": {
                            "type": "string",
                        },
                    },
                },
                "required": ["table_name", "column_names"],
                "additionalProperties": False,
            },
        }

    @typing.override
    @property
    def signature(self) -> str:
        columns_block = f" with columns {', '.join(f"'{cn}'" for cn in self.column_names)}"
        return f"{self.name} for '{self.table_name}'{columns_block}"

    @typing.override
    def execute(self, by: str, state: State, trace: dict) -> str:
        # Retrieve tables from data lake
        q_table_name_emb = state.emb_fun([self.table_name])[0]
        l_table_name_embs = np.stack([state.lake_embs.table_name_embs[table.name] for table in state.data_lake.tables])
        table_name_scores = cosine_similarity([q_table_name_emb], l_table_name_embs)[0]

        if len(self.column_names) > 0:
            q_column_names_embs = state.emb_fun(self.column_names)
            l_all_column_embs = np.concat([state.lake_embs.column_embs[table.name] for table in state.data_lake.tables])
            column_scores = cosine_similarity(q_column_names_embs, l_all_column_embs)
            left = 0
            table_column_scores = []
            for table_ix, table in enumerate(state.data_lake.tables):
                table_column_scores_here = column_scores[:, left: left + len(table.dataframe.columns)]
                # match each query column name to its closest table column name
                table_column_scores_here = np.max(table_column_scores_here, axis=1)
                # ensure that all values are positive for powermean
                table_column_scores_here = table_column_scores_here + 1
                table_column_score = scipy.stats.pmean(
                    table_column_scores_here, self.config.sqlake_action_search_table_column_scores_mixer_p
                )  # mix column scores for this table with power mean
                table_column_scores.append(table_column_score)
                left += len(table.dataframe.columns)
        else:
            table_column_scores = None

        left = 0
        table_scores = []
        for table_ix, table in enumerate(state.data_lake.tables):
            table_name_score = table_name_scores[table_ix]
            if table_column_scores is not None:
                table_column_score = table_column_scores[table_ix]
                table_score = np.mean(
                    [table_name_score, table_column_score]
                )  # mix table name score with table column score with mean
            else:
                table_score = table_name_score
            table_scores.append((table, table_score))
            left += len(table.dataframe.columns)

        table_scores = sorted(table_scores, key=lambda x: (x[1], x[0].name), reverse=True)
        table_scores = table_scores[
            : self.config.sqlake_action_search_table_k
        ]

        tables = [x[0] for x in table_scores]

        # Create artifacts
        prev_lake_table_artifacts = state.scratchpad.lake_table_artifacts
        table_artifacts = []
        for table in tables:
            if table.name not in prev_lake_table_artifacts.keys():
                table_artifact = LakeTableArtifact(self.config, {}, table)
                state.scratchpad.virtual_artifacts.append(table_artifact)  # will also be part of ranking
                table_artifacts.append(table_artifact)
            else:
                table_artifacts.append(prev_lake_table_artifacts[table.name])

        ranking_artifact = TableRankingArtifact(self.config, {}, self.signature, table_artifacts)
        state.scratchpad.artifacts.append(ranking_artifact)

        return ranking_artifact.artifact_block_for(by)


class FindUnionActionArgs(BaseActionArgs):
    table_name: str
    column_names: list[str]


class BinarySearchProbeResponse(pydantic.BaseModel):
    tables_unionable: bool


@attrs.define
class FindUnionAction(BaseAction):
    name: typing.ClassVar[str] = "find_union"
    args_model: typing.ClassVar[type[FindUnionActionArgs]] = FindUnionActionArgs
    table_name: str
    column_names: list[str]

    @typing.override
    @classmethod
    def definition(cls) -> dict:
        return {
            "type": "function",
            "name": cls.name,
            "description": "Find unionable tables for a specified table",
            "parameters": {
                "type": "object",
                "properties": {
                    "table_name": {
                        "type": "string",
                        "description": "The name of the table to find unions for (must exist in the data lake)",
                    },
                    "column_names": {
                        "type": "array",
                        "description": "The names of the relevant columns of the table to find unions for (must exist in the table)",
                        "items": {
                            "type": "string",
                        },
                    },
                },
                "required": ["table_name", "column_names"],
                "additionalProperties": False,
            },
        }

    @typing.override
    @property
    def signature(self) -> str:
        columns_block = f" with columns {', '.join(f"'{cn}'" for cn in self.column_names)}"
        return f"{self.name} for '{self.table_name}'{columns_block}"

    @typing.override
    def execute(self, by: str, state: State, trace: dict) -> str:
        # Validate that lake table and columns exist
        if self.table_name not in state.data_lake.name_to_table.keys():
            logger.error(f"{self.name} action: table {self.table_name} not in data lake")
            return f"the data lake does not contain a table with the name '{self.table_name}'"

        if len(self.column_names) == 0:
            logger.error(f"{self.name} action: must specify at least one column of the table")
            return f"the {self.name} action must specify at least one column of the table"

        table = state.data_lake.name_to_table[self.table_name]
        for column_name in self.column_names:
            if column_name not in table.dataframe.columns:
                logger.error(f"{self.name} action: column {column_name} not in table {self.table_name}")
                return f"the table '{self.table_name}' does not contain column '{column_name}'"

        column_indexes = [table.dataframe.columns.tolist().index(column_name) for column_name in self.column_names]

        # Find unions for table
        q_table_emb = state.lake_embs.table_embs[self.table_name]
        l_table_embs = np.stack([state.lake_embs.table_embs[table.name] for table in state.data_lake.tables])
        table_level_scores = cosine_similarity([q_table_emb], l_table_embs)[0]

        q_column_embs = state.lake_embs.column_embs[self.table_name][column_indexes, :]
        l_all_column_embs = np.concat([state.lake_embs.column_embs[t.name] for t in state.data_lake.tables])
        column_scores = cosine_similarity(q_column_embs, l_all_column_embs)

        left = 0
        column_level_scores = []
        for table_ix, t in enumerate(state.data_lake.tables):
            table_column_scores_here = column_scores[:, left: left + len(t.dataframe.columns)]
            # match each query column to its closest table column
            table_column_scores_here = np.max(table_column_scores_here, axis=1)
            table_column_score = scipy.stats.pmean(
                table_column_scores_here, self.config.sqlake_action_find_union_column_scores_mixer_p
            )  # mix column scores for this table with power mean
            column_level_scores.append(table_column_score)
            left += len(t.dataframe.columns)

        table_scores = []
        for table_ix, t in enumerate(state.data_lake.tables):
            table_level_score = table_level_scores[table_ix]
            column_level_score = column_level_scores[table_ix]
            scores = np.array([table_level_score, column_level_score])
            weights = np.array(
                [
                    self.config.sqlake_action_find_union_table_level_weight,
                    self.config.sqlake_action_find_union_column_level_weight,
                ]
            )
            scores = np.multiply(scores, weights)
            table_score = np.mean(scores)  # mix table name score with table column score with mean
            table_scores.append((t, table_score))
            left += len(t.dataframe.columns)

        table_scores = sorted(table_scores, key=lambda x: (x[1], x[0].name), reverse=True)
        table_scores = [ts for ts in table_scores if ts[0].name != self.table_name]
        tables = [x[0] for x in table_scores]

        if self.config.sqlake_action_find_union_determine_k_with_binary_search:
            df = table.dataframe[self.column_names]
            df_preview = build_df_preview(
                df,
                self.config.sqlake_lake_table_preview_trim_rows,
                self.config.sqlake_lake_table_preview_trim_cell_chars,
                self.config.sqlake_lake_table_preview_csv_quoting,
            )
            table_preview = f"Table: {self.table_name}\n{df_preview}"

            delta = (
                            self.config.sqlake_action_find_union_binary_search_max
                            - self.config.sqlake_action_find_union_binary_search_min
                    ) // 2
            k = self.config.sqlake_action_find_union_binary_search_min + delta
            delta = delta // 2

            for ix in range(100):
                if k <= self.config.sqlake_action_find_union_binary_search_min:
                    break
                elif k >= self.config.sqlake_action_find_union_binary_search_max:
                    break

                logger.debug(f"find_union action binary search ix = {ix} k = {k} delta = {delta}")
                tables_in_probe = tables[k - self.config.sqlake_action_find_union_binary_search_probe_width: k]
                tables_in_probe_previews = [
                    t.build_table_preview(
                        self.config.sqlake_lake_table_preview_trim_rows,
                        self.config.sqlake_lake_table_preview_trim_cell_chars,
                        self.config.sqlake_lake_table_preview_csv_quoting,
                    )
                    for t in tables_in_probe
                ]
                messages = [
                    {
                        "role": "system",
                        "content": """
You are an expert in tabular data analysis. You receive a query table and a list of other tables that are potential unions of the query table.

Your job is to determine if the tables in the list of tables are unionable with given query table. A table is considered unionable with the query table if it has the query table's columns. Note that the table does not need to have the exact same column names, value formatting, etc. as the query table to be unionable with the query table.

Respond with a JSON object with the following schema:

{{
  "tables_unionable": "<true/false>"
}}
""".strip(),
                    },
                    {
                        "role": "user",
                        "content": f"""
The query table:

{table_preview}

The list of potentially unionable tables:

{"\n\n".join(tables_in_probe_previews)}
""".strip(),
                    },
                ]

                schema = BinarySearchProbeResponse.model_json_schema()
                schema["additionalProperties"] = False

                response_format = {
                    "type": "json_schema",
                    "name": "sqlake_find_union_action_binary_search",
                    "strict": True,
                    "schema": schema,
                }

                request = {
                    "model": self.config.llm_model,
                    "reasoning": {"effort": self.config.llm_reasoning_effort, "summary": "auto"},
                    "text": {"format": response_format},
                    "input": messages,
                }

                response = llms.execute(request, budget=None)
                trace.setdefault("responses", []).append(response)
                assert "output" in response, f"LLM request failed: {response}"

                content = response["output"][-1]["content"][-1]["text"]
                try:
                    response = BinarySearchProbeResponse.model_validate_json(content)
                except pydantic.ValidationError:
                    logger.error(f"failed to parse response for find_union binary search probe:\n{content}")
                    trace["validation_errors"] = "failed_to_validate_find_union_binary_search_probe_response"
                    raise

                if response.tables_unionable:
                    k += delta
                else:
                    if (
                            k - self.config.sqlake_action_find_union_binary_search_probe_width
                            <= self.config.sqlake_action_find_union_binary_search_min
                    ):
                        k = self.config.sqlake_action_find_union_binary_search_min
                        break

                    k -= delta

                delta = delta // 2
                if delta == 0:
                    break
            else:
                assert False, "find_union binary search probe reached maximum depth"

            if k <= self.config.sqlake_action_find_union_binary_search_min:
                k = self.config.sqlake_action_find_union_binary_search_min
            elif k >= self.config.sqlake_action_find_union_binary_search_max:
                k = self.config.sqlake_action_find_union_binary_search_max

            logger.info(f"find_union action determined k = {k} at ix = {ix}")
            tables = tables[:k]
        else:
            tables = tables[: self.config.sqlake_action_find_union_k]

        # Create artifacts
        prev_lake_table_artifacts = state.scratchpad.lake_table_artifacts
        table_artifacts = []
        for table in tables:
            if table.name not in prev_lake_table_artifacts.keys():
                table_artifact = LakeTableArtifact(self.config, {}, table)
                state.scratchpad.virtual_artifacts.append(table_artifact)  # will also be part of ranking
                table_artifacts.append(table_artifact)
            else:
                table_artifacts.append(prev_lake_table_artifacts[table.name])

        ranking_artifact = TableRankingArtifact(self.config, {}, self.signature, table_artifacts)
        state.scratchpad.artifacts.append(ranking_artifact)

        return ranking_artifact.artifact_block_for(by)


class ExecuteSQLActionArgs(BaseActionArgs):
    sql_query: str
    purpose: str


@attrs.define
class ExecuteSQLAction(BaseAction):
    name: typing.ClassVar[str] = "execute_sql"
    args_model: typing.ClassVar[type[ExecuteSQLActionArgs]] = ExecuteSQLActionArgs
    sql_query: str
    purpose: str

    @typing.override
    @classmethod
    def definition(cls) -> dict:
        return {
            "type": "function",
            "name": cls.name,
            "description": "Execute a SQL query over the data lake to explore, experiment, and verify hypotheses",
            "parameters": {
                "type": "object",
                "properties": {
                    "sql_query": {
                        "type": "string",
                        "description": "The SQL query (DuckDB dialect) to execute",
                    },
                    "purpose": {
                        "type": "string",
                        "description": "A half-sentence describing the purpose of the query",
                    },
                },
                "required": ["sql_query", "purpose"],
                "additionalProperties": False,
            },
        }

    @typing.override
    @property
    def signature(self) -> str:
        return f"{self.name}: {self.purpose}"

    @typing.override
    def execute(self, by: str, state: State, trace: dict) -> str:
        # Execute SQL query
        try:
            result_df = state.conn.execute(self.sql_query).df()

            # Ensure deterministic ordering
            if "ORDER BY" not in self.sql_query[self.sql_query.rindex("SELECT"):]:
                result_df = result_df.sort_values(list(result_df.columns)).reset_index(drop=True)

            execution_error = None
        except Exception as e:
            logger.error(f"{self.name} action: execution of sql query failed: {e}")
            result_df = None
            execution_error = str(e)

        # Create artifacts
        sql_execution_result_artifact = SQLExecutionResultArtifact(
            self.config, {}, self.sql_query, self.purpose, result_df, execution_error
        )

        state.scratchpad.artifacts.append(sql_execution_result_artifact)
        return sql_execution_result_artifact.artifact_block_for(by)


class SearchValueActionArgs(BaseActionArgs):
    value: str
    table_name: str | None


@attrs.define
class SearchValueAction(BaseAction):
    name: typing.ClassVar[str] = "search_value"
    args_model: typing.ClassVar[type[SearchValueActionArgs]] = SearchValueActionArgs
    value: str
    table_name: str | None

    @typing.override
    @classmethod
    def definition(cls) -> dict:
        return {
            "type": "function",
            "name": cls.name,
            "description": "Semantic search for a cell value in a specific table or in the entire data lake",
            "parameters": {
                "type": "object",
                "properties": {
                    "value": {
                        "type": "string",
                        "description": "The cell value to search for",
                    },
                    "table_name": {
                        "type": ["string", "null"],
                        "description": "Optional restriction of the search to a specific table (must exist in the data lake)",
                    },
                },
                "required": ["value", "table_name"],
                "additionalProperties": False,
            },
        }

    @typing.override
    @property
    def signature(self) -> str:
        return f"{self.name}: for '{self.value}'{f" in table '{self.table_name}'" if self.table_name else ''}"

    @typing.override
    def execute(self, by: str, state: State, trace: dict) -> str:
        # Validate that lake table and columns exist
        if self.table_name is not None:
            if self.table_name not in state.data_lake.name_to_table.keys():
                logger.error(f"{self.name} action: table {self.table_name} not in data lake")
                return f"the data lake does not contain a table with the name '{self.table_name}'"
            tables = [state.data_lake.name_to_table[self.table_name]]
        else:
            tables = state.data_lake.tables

        # Compute query value embedding
        q_value_emb = state.emb_fun([self.value])[0]

        # Prefilter columns for value
        l_all_column_value_embs = np.concat([state.lake_embs.column_value_embs[table.name] for table in tables])
        scores = cosine_similarity([q_value_emb], l_all_column_value_embs)[0]

        table_column_scores = []
        left = 0
        for table in tables:
            table_scores = scores[left: left + len(table.dataframe.columns)]
            for score, column in zip(table_scores, table.dataframe.columns, strict=True):
                table_column_scores.append((table, column, score))
            left += len(table.dataframe.columns)

        table_column_scores.sort(key=lambda x: (x[2], x[0].name, x[1]), reverse=True)
        table_column_scores = table_column_scores[: self.config.sqlake_action_search_value_prefilter_k]

        # Embed values of prefiltered columns and search
        table_column_values_scores = []
        for table, column, score in table_column_scores:
            col_values = table.dataframe[column].dropna().astype(str).unique().tolist()
            col_values = col_values[: self.config.sqlake_action_search_value_embs_max_unique_value_per_column]

            if len(col_values) == 0:
                continue

            col_value_embs = state.emb_fun(col_values)
            col_value_embs = np.stack(col_value_embs)
            col_value_scores = cosine_similarity([q_value_emb], col_value_embs)[0]

            col_value_scores = list(zip(col_values, col_value_scores))
            col_value_scores.sort(key=lambda x: (x[1], x[0]), reverse=True)
            col_value_scores = col_value_scores[: self.config.sqlake_action_search_value_per_column_k]

            score = col_value_scores[0][1] if len(col_value_scores) > 0 else 0.0
            col_values = [x[0] for x in col_value_scores]
            table_column_values_scores.append((table, column, col_values, score))

        table_column_values_scores.sort(key=lambda x: (x[3], x[0].name, x[1]), reverse=True)
        table_column_values_scores = table_column_values_scores[: self.config.sqlake_action_search_value_k]

        # Create artifacts
        value_occurrences = []
        for table, column, values, score in table_column_values_scores:
            value_occurrences.append(ValueOccurrence(table.name, column, values))
        value_occurrences_artifact = ValueOccurrencesArtifact(self.config, {}, self.signature, value_occurrences)

        state.scratchpad.artifacts.append(value_occurrences_artifact)
        return value_occurrences_artifact.artifact_block_for(by)


class FindJoinPathActionArgs(BaseActionArgs):
    table_name_a: str
    table_name_b: str
    join_intent: str


@attrs.define
class EdgeOverlapMatrix:
    left_table_name: str
    right_table_name: str
    left_column_names: list[str]
    right_column_names: list[str]
    nonzero: list[tuple[int, int, float]]  # left column idx, right column idx, overlap


@attrs.define
class TableChain:
    table_names: list[str]
    edge_overlap_matrices: list[EdgeOverlapMatrix]
    cost: float
    join_keys: list[tuple[str, str]] = None
    result_df: pd.DataFrame | None = None
    execution_error: str | None = None


class JoinConditionResponse(pydantic.BaseModel):
    left_join_key: str
    right_join_key: str


class JoinConditionsResponse(pydantic.BaseModel):
    join_conditions: list[JoinConditionResponse]


@attrs.define
class FindJoinPathAction(BaseAction):
    name: typing.ClassVar[str] = "find_join_path"
    args_model: typing.ClassVar[type[FindJoinPathActionArgs]] = FindJoinPathActionArgs
    table_name_a: str
    table_name_b: str
    join_intent: str

    @typing.override
    @classmethod
    def definition(cls) -> dict:
        return {
            "type": "function",
            "name": cls.name,
            "description": "Find candidate join paths between two tables. Considers data overlap in addition to schemas, so you should always call it when dealing with any types of joins",
            "parameters": {
                "type": "object",
                "properties": {
                    "table_name_a": {
                        "type": "string",
                        "description": "The name of the left table",
                    },
                    "table_name_b": {
                        "type": "string",
                        "description": "The name of the right table",
                    },
                    "join_intent": {
                        "type": "string",
                        "description": "Natural language description of the join intent (e.g., link material production to countries)",
                    },
                },
                "required": ["table_name_a", "table_name_b", "join_intent"],
                "additionalProperties": False,
            },
        }

    @typing.override
    @property
    def signature(self) -> str:
        return f"{self.name} between '{self.table_name_a}' and '{self.table_name_b}' to {self.join_intent}"

    @typing.override
    def execute(self, by: str, state: State, trace: dict) -> str:
        # Validate that lake tables exist
        if self.table_name_a not in state.data_lake.name_to_table.keys():
            logger.error(f"{self.name} action: table {self.table_name_a} not in data lake")
            return f"the data lake does not contain a table with the name '{self.table_name_a}'"

        if self.table_name_b not in state.data_lake.name_to_table.keys():
            logger.error(f"{self.name} action: table {self.table_name_b} not in data lake")
            return f"the data lake does not contain a table with the name '{self.table_name_b}'"

        table_a = state.data_lake.name_to_table[self.table_name_a]
        table_b = state.data_lake.name_to_table[self.table_name_b]

        # Find candidate table chains between table_a and table_b using join graph
        logging.debug("find_join_path action: find candidate table chains.")
        table_chains = find_best_join_paths(
            graph=state.join_graph,
            data_lake=state.data_lake,
            src=table_a.name,
            dst=table_b.name,
            k_paths=self.config.sqlake_action_find_join_path_k_paths,
            hop_limit=self.config.sqlake_action_find_join_path_hop_limit,
        )
        if not table_chains:
            logger.error(f"{self.name} action: no valid join paths found between '{table_a.name}' and '{table_b.name}'")
            return f"no valid join paths found between '{table_a.name}' and '{table_b.name}'"

        # for table_chain in table_chains:
        #     logger.info(explain_join_plan(table_chain))

        # Map to new table chain representation
        new_table_chains = []
        for table_chain in table_chains:
            edge_overlap_matrices = []
            for eom in table_chain["edge_overlap_matrices"]:
                edge_overlap_matrices.append(
                    EdgeOverlapMatrix(
                        eom["left_table"], eom["right_table"], eom["left_cols"], eom["right_cols"], eom["nonzero"]
                    )
                )
            new_table_chains.append(TableChain(table_chain["path"], edge_overlap_matrices, table_chain["graph_cost"]))
        table_chains = new_table_chains

        # Determine join conditions for each candidate join path
        logging.debug("find_join_path action: determine join conditions and execute joins")
        for table_chain in table_chains:
            self.determine_join_conditions(table_chain, state, trace)

        # Execute joins
        # logging.debug("find_join_path action: execute joins")
        # for table_chain in table_chains:
        #     self.execute_joins(table_chain, state, trace)

        # Create artifacts
        join_paths = []
        for table_chain in table_chains:
            join_path = JoinPath(
                self.config,
                table_chain.table_names,
                table_chain.join_keys,
                table_chain.result_df,
                table_chain.execution_error,
            )
            join_paths.append(join_path)

        join_paths_artifact = JoinPathsArtifact(self.config, {}, self.signature, join_paths)
        state.scratchpad.artifacts.append(join_paths_artifact)

        return join_paths_artifact.artifact_block_for(by)

    def determine_join_conditions(self, table_chain: TableChain, state: State, trace: dict) -> None:
        path_blocks = []
        for table_name in table_chain.table_names[:-1]:
            path_blocks.append(f"{table_name} -->")
        path_blocks.append(table_chain.table_names[-1])
        join_path_block = " ".join(path_blocks)

        table_previews = []
        for table_name in table_chain.table_names:
            table = state.data_lake.name_to_table[table_name]
            table_previews.append(
                table.build_table_preview(
                    self.config.sqlake_lake_table_preview_trim_rows,
                    self.config.sqlake_lake_table_preview_trim_cell_chars,
                    self.config.sqlake_lake_table_preview_csv_quoting,
                )
            )

        value_overlap_blocks = []
        for eom in table_chain.edge_overlap_matrices:
            blocks = [f"For {eom.left_table_name} --> {eom.right_table_name}:"]
            nonzero_sorted = sorted(eom.nonzero, key=lambda x: (x[2], x[0], x[1]), reverse=True)
            nonzero_sorted = nonzero_sorted[: self.config.sqlake_action_find_join_path_overlap_matrix_column_pairs_k]
            for left_col_idx, right_col_idx, overlap in nonzero_sorted:
                blocks.append(
                    f"{eom.left_column_names[left_col_idx]} and {eom.right_column_names[right_col_idx]}: {overlap:.2f} overlap"
                )
            value_overlap_blocks.append("\n".join(blocks))
        value_overlap_block = "\n\n".join(value_overlap_blocks)

        messages = [
            {
                "role": "system",
                "content": """
You are a SQL expert. You receive a join path (without join conditions) between two tables and the intent for the join.

Your job is to determine the join keys for each of the joins along the join path between the two tables.

Respond with a JSON object with the following schema:

{{
  "join_conditions": [{{"left_join_key": "<left table join key for first join>", "right_join_key": "<right table join key for first join>"}}, ...}}]
}}
""".strip(),
            },
            {
                "role": "user",
                "content": f"""
You want to join the table '{self.table_name_a}' with the table '{self.table_name_b}'. The intent of this is the following:

{self.join_intent}

You have already decided on the following join path:

{join_path_block}

Here are previews of the tables in question:

{"\n\n".join(table_previews)}

For your additional consideration, here are the highest value overlaps between the table pairs on the join path:

{value_overlap_block}

The join path contains {len(table_chain.table_names)} tables, which means that it contains {len(table_chain.table_names) - 1} joins. Make sure to predict exactly this number of join conditions. Also make sure that the left_join_key always corresponds to the left table of each pair, and the right_join_key always corresponds to the right table of each pair. Do not include the table name in the join keys.
""".strip(),
            },
        ]

        schema = JoinConditionsResponse.model_json_schema()
        schema["additionalProperties"] = False
        schema["$defs"]["JoinConditionResponse"]["additionalProperties"] = False

        response_format = {
            "type": "json_schema",
            "name": "sqlake_find_join_path_determine_join_conditions",
            "strict": True,
            "schema": schema,
        }

        for try_ix in range(self.config.sqlake_action_find_join_path_determine_join_conditions_max_tries):
            request = {
                "model": self.config.llm_model,
                "reasoning": {"effort": self.config.llm_reasoning_effort, "summary": "auto"},
                "text": {"format": response_format},
                "input": messages,
            }

            response = llms.execute(request, budget=None)
            trace.setdefault("responses", []).append(response)
            assert "output" in response, f"LLM request failed: {response}"
            messages += response["output"]

            content = response["output"][-1]["content"][-1]["text"]
            try:
                response = JoinConditionsResponse.model_validate_json(content)
            except pydantic.ValidationError:
                logger.error(f"failed to parse response for find_join_path join condition:\n{content}")
                trace["validation_errors"] = "failed_to_validate_find_join_path_join_condition_response"
                raise

            table_chain.join_keys = []
            if len(response.join_conditions) != len(table_chain.table_names) - 1:
                logger.error(
                    f"incorrect number of join conditions predicted in find_join_path action ({len(response.join_conditions)} != {len(table_chain.table_names) - 1})"
                )
                if try_ix < self.config.sqlake_action_find_join_path_determine_join_conditions_max_tries - 1:
                    logger.info("trying again to determine join conditions (incorrect number)")
                    messages.append(
                        {
                            "role": "user",
                            "content": f"incorrect number of join conditions predicted: ({len(response.join_conditions)} != {len(table_chain.table_names) - 1})",
                        }
                    )
                    continue
                else:
                    trace["errors"] = "find_join_path_action_incorrect_number_of_join_conditions"
                    raise Exception("incorrect number of join conditions predicted in find_join_path action")

            for ix, join_condition in enumerate(response.join_conditions):
                table_chain.join_keys.append((join_condition.left_join_key, join_condition.right_join_key))

            self.execute_joins(table_chain, state, trace)
            if table_chain.execution_error is not None:
                if try_ix < self.config.sqlake_action_find_join_path_determine_join_conditions_max_tries - 1:
                    logger.info("trying again to determine join conditions (failed to execute)")
                    messages.append(
                        {
                            "role": "user",
                            "content": f"failed to execute join: {table_chain.execution_error})",
                        }
                    )
                    continue

            break

    def execute_joins(self, table_chain: TableChain, state: State, trace: dict) -> None:
        # Build SQL query
        sql_blocks = [f'SELECT "{self.table_name_a}".*, "{self.table_name_b}".* FROM "{self.table_name_a}"']
        for ix, join_keys in enumerate(table_chain.join_keys):
            sql_blocks.append(
                f' JOIN "{table_chain.table_names[ix + 1]}" ON "{table_chain.table_names[ix]}"."{join_keys[0]}" = "{table_chain.table_names[ix + 1]}"."{join_keys[1]}"'
            )
        sql_blocks.append(
            f"LIMIT {self.config.sqlake_action_find_join_path_limit_rows}"
        )  # prevent cardinality explosion (in case of nonsensical joins)

        sql_query = "\n".join(sql_blocks)

        # Execute SQL query
        try:
            result_df = state.conn.execute(sql_query).df()

            # Ensure deterministic ordering
            result_df = result_df.sort_values(list(result_df.columns)).reset_index(drop=True)

            execution_error = None
        except Exception as e:
            logger.error(f"{self.name} action: execution of join sql query failed: {e}")
            result_df = None
            execution_error = str(e)

        table_chain.result_df = result_df
        table_chain.execution_error = execution_error
