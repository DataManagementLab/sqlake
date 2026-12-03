import attrs
import collections
import duckdb
import hydra
import json
import logging
import os
import pandas as pd
import pathlib
import re
import sqlite3
import tqdm
from hydra.core.config_store import ConfigStore

logger = logging.getLogger(__name__)


@attrs.define
class Config:
    bird_dev_json: pathlib.Path
    bird_databases_dir: pathlib.Path
    qcpdb_dir: pathlib.Path
    output: pathlib.Path


ConfigStore.instance().store(name="config", node=Config)


def _sqlite_to_duckdb(sqlite_path: pathlib.Path, duckdb_path: pathlib.Path) -> None:
    with sqlite3.connect(sqlite_path) as src:
        cur = src.cursor()
        cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        tables = [row[0] for row in cur.fetchall()]
    with duckdb.connect(database=duckdb_path) as conn:
        conn.execute("INSTALL sqlite; LOAD sqlite;")
        conn.execute(f"ATTACH '{sqlite_path}' AS src_db (TYPE SQLITE)")
        for table in tables:
            conn.execute(f'CREATE OR REPLACE TABLE "{table}" AS SELECT * FROM src_db."{table}"')
        conn.execute("DETACH src_db")
        conn.commit()


def _load_agent_sqlites(query_dir: pathlib.Path, duckdb_path: pathlib.Path) -> None:
    sqlite_files = sorted(query_dir.glob("*.sqlite"))
    name_counts: collections.Counter = collections.Counter()
    with duckdb.connect(database=duckdb_path) as conn:
        for sqlite_path in sqlite_files:
            with sqlite3.connect(sqlite_path) as src:
                cur = src.cursor()
                cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
                for (table,) in cur.fetchall():
                    n = name_counts[table]
                    name_counts[table] += 1
                    name = f"{table}_{n + 1}"
                    df = pd.read_sql(f'SELECT * FROM "{table}"', src)
                    conn.execute(f'CREATE OR REPLACE TABLE "{name}" AS SELECT * FROM df')
        conn.commit()


def _extract_tables(sql: str) -> list[str]:
    tokens = re.findall(r"(?:FROM|JOIN)\s+`?(\w+)`?", sql, re.IGNORECASE)
    return sorted(set(tokens))


def _has_top_level_order_by(sql: str) -> bool:
    return bool(re.search(r"\bORDER\s+BY\b", sql, re.IGNORECASE))


@hydra.main(version_base=None, config_name="config")
def main(cfg: Config) -> None:
    cfg.output.mkdir(parents=True, exist_ok=True)

    with open(cfg.bird_dev_json, encoding="utf-8") as f:
        bird_questions = {q["question_id"]: q for q in json.load(f)}

    golden_cache: dict[str, pathlib.Path] = {}

    query_dirs = sorted(p for p in cfg.qcpdb_dir.rglob("q*") if p.is_dir() and list(p.glob("*.sqlite")))

    for query_dir in tqdm.tqdm(query_dirs, desc="preparing queries"):
        match = re.fullmatch(r"q(\d+)", query_dir.name)
        if not match:
            continue
        question_id = int(match.group(1))

        if question_id not in bird_questions:
            logger.warning(f"question_id {question_id} not found in bird dev.json, skipping")
            continue

        question = bird_questions[question_id]
        db_id = question["db_id"]
        sql = question["SQL"]
        difficulty = question["difficulty"]

        stem = f"q{question_id}"

        data_duckdb = cfg.output / f"{stem}.duckdb"
        _load_agent_sqlites(query_dir, data_duckdb)

        if db_id not in golden_cache:
            bird_sqlite = cfg.bird_databases_dir / db_id / f"{db_id}.sqlite"
            golden_duckdb = cfg.output / f"{db_id}.duckdb.golden"
            _sqlite_to_duckdb(bird_sqlite, golden_duckdb)
            golden_cache[db_id] = golden_duckdb

        golden_link = cfg.output / f"{stem}.duckdb.golden"
        if not golden_link.exists():
            os.symlink(golden_cache[db_id].name, golden_link)

        # Adapt golden_query for DuckDB: STRFTIME(fmt, col) requires explicit date cast
        golden_query = re.sub(
            r"\bSTRFTIME\s*\(\s*(\'[^\']*\')\s*,\s*(\w+(?:\.\w+)?)\s*\)",
            r"STRFTIME(\1, TRY_CAST(\2 AS DATE))",
            sql,
            flags=re.IGNORECASE,
        )
        # Adapt golden_query for DuckDB: LIKE requires VARCHAR; cast LHS to be safe with DATE cols
        golden_query = re.sub(
            r"\b(\w+(?:\.\w+)?)\s+(LIKE\b)",
            r"CAST(\1 AS VARCHAR) \2",
            golden_query,
            flags=re.IGNORECASE,
        )
        # Adapt golden_query for DuckDB: IIF is SQLite-specific; DuckDB uses IF
        golden_query = re.sub(r"\bIIF\s*\(", "IF(", golden_query, flags=re.IGNORECASE)

        example = {
            "idealistic_query": sql,
            "golden_query": golden_query,
            "difficulty": difficulty,
            "difficulty_tags": [],
            "required_tables": _extract_tables(sql),
            "ignore_row_order": not _has_top_level_order_by(sql),
        }
        with open(cfg.output / f"{stem}.json", "w", encoding="utf-8") as f:
            json.dump([example], f, ensure_ascii=False, indent=2)

    logger.info(f"prepared {len(query_dirs)} queries -> {cfg.output}")


if __name__ == "__main__":
    main()
