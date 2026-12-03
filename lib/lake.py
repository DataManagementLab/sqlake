import dataclasses
import duckdb
import functools
import logging
import pandas as pd
import pathlib
import threading
import typing

from lib.util import df_sparsity

logger = logging.getLogger(__name__)


@dataclasses.dataclass(frozen=True)  # frozen to be hashable
class Table:
    data_lake: "DataLake"
    name: str

    @functools.cached_property
    def dataframe(self) -> pd.DataFrame:
        return self.data_lake.duckdb_conn.execute(f'SELECT * FROM "{self.name}" ORDER BY rowid;').df()

    @functools.lru_cache(maxsize=None)
    def build_table_preview(self, trim_rows: int | None, trim_cell_chars: int | None, csv_quoting: int) -> str:
        return f"Table: {self.name}\n{build_df_preview(self.dataframe, trim_rows, trim_cell_chars, csv_quoting)}"


@dataclasses.dataclass(frozen=True)  # frozen to be hashable
class DataLake:
    path: pathlib.Path
    local: threading.local = dataclasses.field(default_factory=threading.local)

    @property
    def duckdb_conn(self) -> duckdb.DuckDBPyConnection:
        if not hasattr(self.local, "duckdb_conn"):
            logger.debug("opening duckdb connection")
            self.local.duckdb_conn = duckdb.connect(database=self.path, read_only=True)
        return self.local.duckdb_conn

    @functools.cached_property
    def tables(self) -> list[Table]:
        tables = []
        for name_t in sorted(self.duckdb_conn.execute("SHOW TABLES;").fetchall(), key=lambda nt: nt[0]):
            tables.append(Table(self, name_t[0]))
        return tables

    @functools.cached_property
    def name_to_table(self) -> dict[str, Table]:
        return {table.name: table for table in self.tables}


@dataclasses.dataclass
class TableRanking:
    tables: list[Table]

    def build_table_ranking_block(
            self,
            trim_rows: int | None,
            trim_cell_chars: int | None,
            csv_quoting: int,
            table_descriptions: dict[str, str] | None = None,
    ) -> str:
        table_descriptions = table_descriptions or {}
        parts = []
        for table in self.tables:
            preview = table.build_table_preview(
                trim_rows,
                trim_cell_chars,
                csv_quoting,
            )
            desc = table_descriptions.get(table.name)
            if desc:
                preview = f"{preview}\nDescription: {desc}"
            parts.append(preview)
        return "\n\n".join(parts)


def trim_cell(v: typing.Any, trim_cell_chars: int) -> typing.Any | str:
    s = str(v)
    if len(s) > trim_cell_chars:
        return f"{s[:trim_cell_chars]}..."
    else:
        return v


def build_df_preview(df: pd.DataFrame, trim_rows: int | None, trim_cell_chars: int | None, csv_quoting: int) -> str:
    orig = df
    if trim_rows is not None:
        df = df.head(trim_rows)
    if trim_cell_chars is not None:
        df = df.map(lambda c: trim_cell(c, trim_cell_chars))
    # noinspection PyTypeChecker
    return f"""
```csv
{df.to_csv(index=False, quoting=csv_quoting).strip()}
```
{len(orig.columns)} columns total, {len(orig.index)} rows total, sparsity: {round(df_sparsity(orig) * 100)}%
""".strip()
