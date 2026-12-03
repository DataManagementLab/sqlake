import abc
import attrs
import duckdb
import functools
import logging
import numpy as np
import pandas as pd
import typing

from lib.approaches.retriever import SBERTEmbeddingFunction
from lib.approaches.sqlake.join_graph import JoinGraph
from lib.config import RunConfig
from lib.lake import DataLake, Table, build_df_preview

if typing.TYPE_CHECKING:
    from lib.approaches.sqlake.actions import BaseAction

logger = logging.getLogger(__name__)


@attrs.define
class HistoryEntry:
    config: RunConfig

    iteration: int

    # Constructor
    actions: list["BaseAction"]
    rewritten_query: str
    rationale: str

    # Execution
    # noinspection PyTypeChecker
    used_tables: list[str] = None
    result_df: pd.DataFrame | None = None
    execution_error: str | None = None

    # Reviewer
    # noinspection PyTypeChecker
    feedback: str = None
    # noinspection PyTypeChecker
    terminate: bool = None

    @functools.cached_property
    def execution_result_preview_block(self) -> str:
        if self.result_df is not None:
            return build_df_preview(
                self.result_df,
                self.config.sqlake_execution_result_preview_trim_rows,
                self.config.sqlake_execution_result_preview_trim_cell_chars,
                self.config.sqlake_execution_result_preview_csv_quoting,
            )
        elif self.execution_error is not None:
            return f"execution error: {self.execution_error}"
        else:
            assert False


@attrs.define
class History:
    config: RunConfig
    entries: list[HistoryEntry] = attrs.field(factory=list)

    @property
    def last_entry(self) -> HistoryEntry:
        return self.entries[-1]


@attrs.define
class BaseArtifact(abc.ABC):
    config: RunConfig
    state: dict[str, bool]

    @abc.abstractmethod
    def artifact_block_for(self, agent: str) -> str:
        raise NotImplementedError()


@attrs.define
class LakeTableArtifact(BaseArtifact):
    table: Table

    @typing.override
    def artifact_block_for(self, agent: str) -> str:
        if not self.state.get(agent) or self.config.sqlake_disable_artifact_deduplication:
            self.state[agent] = True
            return self.table.build_table_preview(
                self.config.sqlake_lake_table_preview_trim_rows,
                self.config.sqlake_lake_table_preview_trim_cell_chars,
                self.config.sqlake_lake_table_preview_csv_quoting,
            )
        else:
            return f"Table: {self.table.name} (see above)"


@attrs.define
class TableRankingArtifact(BaseArtifact):
    description: str
    table_artifacts: list[LakeTableArtifact]

    @typing.override
    def artifact_block_for(self, agent: str) -> str:
        # Never deduplicate TableRankingArtifact
        self.state[agent] = True

        blocks = [f"## Table Ranking From {self.description}"]
        for table_artifact in self.table_artifacts:
            blocks.append(table_artifact.artifact_block_for(agent))
        return "\n\n".join(blocks)


@attrs.define
class SQLExecutionResultArtifact(BaseArtifact):
    sql_query: str
    purpose: str
    result_df: pd.DataFrame | None = None
    execution_error: str | None = None

    @typing.override
    def artifact_block_for(self, agent: str) -> str:
        if not self.state.get(agent) or self.config.sqlake_disable_artifact_deduplication:
            self.state[agent] = True
            if self.result_df is not None:
                content = build_df_preview(
                    self.result_df,
                    self.config.sqlake_execution_result_preview_trim_rows,
                    self.config.sqlake_execution_result_preview_trim_cell_chars,
                    self.config.sqlake_execution_result_preview_csv_quoting,
                )
            elif self.execution_error is not None:
                content = f"execution error: {self.execution_error}"
            else:
                assert False
            return f"Result Table: {self.purpose}\n\n{self.sql_query}\n\n{content}"
        else:
            return ""  # do not build twice


@attrs.define
class ValueOccurrence:
    table_name: str
    column_name: str
    values: list[str]

    def value_occurrence_block(self) -> str:
        return f"column '{self.column_name}' in table '{self.table_name}' has values {', '.join(f"'{v}'" for v in self.values)}"


@attrs.define
class ValueOccurrencesArtifact(BaseArtifact):
    description: str
    value_occurrences: list[ValueOccurrence]

    @typing.override
    def artifact_block_for(self, agent: str) -> str:
        # Never deduplicate ValueOccurrencesArtifact
        self.state[agent] = True

        blocks = [f"## Value Occurrences From {self.description}\n"]
        for value_occurrence in self.value_occurrences:
            blocks.append(value_occurrence.value_occurrence_block())
        return "\n".join(blocks)


@attrs.define
class JoinPath:
    config: RunConfig
    table_names: list[str]
    join_keys: list[tuple[str, str]]
    result_df: pd.DataFrame | None
    execution_error: str | None

    def join_path_block(self) -> str:
        left = self.table_names[0]
        path_blocks = [f'"{left}"']
        for ix in range(len(self.join_keys)):
            right = self.table_names[ix + 1]
            join_key = self.join_keys[ix]
            path_blocks.append(f' JOIN "{right}" ON "{left}"."{join_key[0]}" = "{right}"."{join_key[1]}"')
            left = right
        path_block = "".join(path_blocks)

        if self.result_df is not None:
            content = build_df_preview(
                self.result_df,
                self.config.sqlake_lake_table_preview_trim_rows,
                self.config.sqlake_lake_table_preview_trim_cell_chars,
                self.config.sqlake_lake_table_preview_csv_quoting,
            )
            if len(self.result_df.index) == self.config.sqlake_action_find_join_path_limit_rows:
                content = f"{content}\nWarning: likely truncated to {self.config.sqlake_action_find_join_path_limit_rows} rows, there may be more"
        elif self.execution_error is not None:
            content = f"execution error: {self.execution_error}"
        else:
            assert False
        return f"Join Path: {path_block}\n\nJoin Result Table:\n\n{content}"


@attrs.define
class JoinPathsArtifact(BaseArtifact):
    description: str
    join_paths: list[JoinPath]

    @typing.override
    def artifact_block_for(self, agent: str) -> str:
        # Never deduplicate JoinPathsArtifact
        self.state[agent] = True

        blocks = [f"## Join Paths from {self.description}\n"]
        for join_path in self.join_paths:
            blocks.append(join_path.join_path_block())
        return "\n\n\n".join(blocks)


@attrs.define
class ScratchPad:
    config: RunConfig

    artifacts: list[BaseArtifact] = attrs.field(factory=list)
    virtual_artifacts: list[BaseArtifact] = attrs.field(factory=list)  # not shown in delta blocks

    def artifact_delta_block_for(self, agent: str) -> str:
        blocks = []
        for artifact in self.artifacts:
            if not artifact.state.get(agent):
                blocks.append(artifact.artifact_block_for(agent))

        return "\n\n\n".join(blocks)

    @property
    def lake_table_artifacts(self) -> dict[str, LakeTableArtifact]:
        artifacts = {}
        for artifact in self.artifacts + self.virtual_artifacts:
            if isinstance(artifact, LakeTableArtifact):
                artifacts[artifact.table.name] = artifact
        return artifacts


@attrs.define
class LedgerEntry:
    config: RunConfig
    description: str
    entries: list["LedgerEntry"]
    completed: bool

    def ledger_entry_block(self, prefix: str) -> list[str]:
        lines = [f"# {prefix} - {self.description}{' [completed]' if self.completed else ''}"]
        for ix, entry in enumerate(self.entries, start=1):
            lines += entry.ledger_entry_block(f"{prefix}.{ix}.")
        return lines

    def mark_completed_rec(self) -> None:
        self.completed = True
        for entry in self.entries:
            entry.mark_completed_rec()


@attrs.define
class Ledger:
    config: RunConfig
    entries: list[LedgerEntry] = attrs.field(factory=list)

    def prefix_to_indexes(self, prefix: str) -> list[int] | str:
        indexes = prefix.split(".")
        try:
            indexes = [int(i) for i in indexes if i != ""]
        except ValueError:
            return f"invalid entry identifier '{prefix}', must be of the form '1.2.3.'"

        return indexes

    def get_entry(self, prefix: str, base_okay: bool) -> "str | LedgerEntry | None":
        indexes_or_error = self.prefix_to_indexes(prefix)

        if isinstance(indexes_or_error, str):
            return indexes_or_error
        if len(indexes_or_error) == 0:
            if base_okay:
                return None
            else:
                return f"invalid entry identifier '{prefix}', must be of the form '1.2.3.'"

        prefix, indexes = [], indexes_or_error

        entry = None
        entries = self.entries
        while len(indexes) > 0:
            try:
                entry = entries[indexes[0] - 1]
                entries = entry.entries
            except IndexError:
                if len(prefix) == 0:
                    return f"index {indexes[0]} does not exist in ledger"
                else:
                    return f"index {indexes[0]} does not exist in ledger entry {'.'.join(str(p) for p in prefix)}"
            prefix = prefix + [indexes[0]]
            indexes = indexes[1:]

        return entry

    def ledger_block(self) -> str:
        lines = []
        for ix, entry in enumerate(self.entries, start=1):
            lines += entry.ledger_entry_block(f"{ix}")
        return "\n".join(lines)

    def add_entries(self, prefixes_and_descriptions: list[tuple[str, str]]) -> str:
        # First check that all prefixes exist
        for prefix, description in prefixes_and_descriptions:
            entry_or_error = self.get_entry(prefix, base_okay=True)
            if isinstance(entry_or_error, str):
                error_message = f"{entry_or_error}; ledger remains as is:\n{self.ledger_block()}"
                logger.error(f"failed to add entry to ledger: {error_message}")
                return error_message

        # Add entries
        for prefix, description in prefixes_and_descriptions:
            new_entry = LedgerEntry(self.config, description, [], False)
            entry_or_base = self.get_entry(prefix, base_okay=True)
            if isinstance(entry_or_base, LedgerEntry):
                entry_or_base.entries.append(new_entry)
            elif entry_or_base is None:
                self.entries.append(new_entry)
            else:
                assert False

        return f"Updated Ledger: {self.ledger_block()}"

    def mark_entries_as_completed(self, prefixes: list[str]) -> str:
        # First check that all prefixes exist
        for prefix in prefixes:
            entry_or_error = self.get_entry(prefix, base_okay=False)
            if isinstance(entry_or_error, str):
                error_message = f"{entry_or_error}; ledger remains as is:\n{self.ledger_block()}"
                logger.error(f"failed to mark ledger entry as completed: {error_message}")
                return error_message

        # Mark entries as completed
        for prefix in prefixes:
            entry = self.get_entry(prefix, base_okay=False)
            assert isinstance(entry, LedgerEntry)
            entry.mark_completed_rec()

        return f"Updated Ledger: {self.ledger_block()}"


@attrs.define
class LakeEmbs:
    config: RunConfig
    column_name_embs: dict[str, np.ndarray]  # table_name -> [cols, emb-dims]
    column_value_embs: dict[str, np.ndarray]  # table_name -> [cols, emb-dims]
    column_embs: dict[str, np.ndarray]  # table_name -> [cols, emb-dims]
    table_name_embs: dict[str, np.ndarray]  # table_name -> [emb-dims]
    table_embs: dict[str, np.ndarray]  # table_name -> [emb-dims]


@attrs.define
class State:
    iteration: int
    query: str
    conn: duckdb.DuckDBPyConnection
    emb_fun: SBERTEmbeddingFunction
    data_lake: DataLake
    lake_embs: LakeEmbs
    join_graph: JoinGraph
    scratchpad: ScratchPad
    ledger: Ledger
    history: History
    constructor: "ConstructorAgent"
    reviewer: "ReviewerAgent"
