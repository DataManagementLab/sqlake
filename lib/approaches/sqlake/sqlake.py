import duckdb
import hashlib
import json
import logging
import numpy as np
import pandas as pd
import pathlib
import tqdm
import typing

from lib.approaches.base import BaseApproach
from lib.approaches.retriever import SBERTEmbeddingFunction
from lib.approaches.sqlake.agents import ConstructorAgent, ReviewerAgent
from lib.approaches.sqlake.join_graph import JoinGraph
from lib.approaches.sqlake.state import History, LakeEmbs, Ledger, ScratchPad, State
from lib.benchmark.queries import extract_base_tables_rec
from lib.config import RunConfig
from lib.eval import QueryResultPair, retrieval_accuracy, retrieval_recall
from lib.lake import DataLake
from lib.util import format_messages, get_data_path

logger = logging.getLogger(__name__)


class SQLake(BaseApproach):
    # noinspection PyTypeChecker
    def __init__(self, config: RunConfig):
        self.config: RunConfig = config
        self.emb_fun: SBERTEmbeddingFunction = SBERTEmbeddingFunction(self.config)
        self.join_graph: JoinGraph = JoinGraph(self.emb_fun, self.config)

        # data lake-specific, set in prepare
        self.data_lake: DataLake = None
        self.lake_embs: LakeEmbs = None

    @typing.override
    def prepare(self, data_lake: DataLake, trace: dict) -> None:
        self.data_lake = data_lake
        self.join_graph.prepare(data_lake, trace)
        self.compute_embs()

    def embs_cache_dir(self) -> pathlib.Path:
        parts = {
            "data_lake": str(self.data_lake.path),
            "emb_fun": self.config.embedding_model,
            "sqlake_embs_num_unique_values_per_column": self.config.sqlake_embs_num_unique_values_per_column,
        }
        key = hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()
        return get_data_path() / "sqlake_embs_cache" / key

    def save_embs(self, cache_dir: pathlib.Path) -> None:
        cache_dir.mkdir(parents=True, exist_ok=True)

        table_names = [table.name for table in self.data_lake.tables]
        meta = {"table_names": table_names}
        (cache_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")

        np.savez_compressed(
            cache_dir / "column_name_embs.npz", **{n: self.lake_embs.column_name_embs[n] for n in table_names}
        )
        np.savez_compressed(
            cache_dir / "column_value_embs.npz", **{n: self.lake_embs.column_value_embs[n] for n in table_names}
        )
        np.savez_compressed(cache_dir / "column_embs.npz", **{n: self.lake_embs.column_embs[n] for n in table_names})
        np.savez_compressed(
            cache_dir / "table_name_embs.npz", **{n: self.lake_embs.table_name_embs[n] for n in table_names}
        )
        np.savez_compressed(cache_dir / "table_embs.npz", **{n: self.lake_embs.table_embs[n] for n in table_names})

        logger.info("cached embeddings to %s", cache_dir)

    def load_embs(self, cache_dir: pathlib.Path) -> None:
        logger.info("loading cached embeddings")
        meta = json.loads((cache_dir / "meta.json").read_text(encoding="utf-8"))
        table_names = meta["table_names"]
        assert set(self.data_lake.name_to_table.keys()) == set(table_names)

        column_name_embs = np.load(cache_dir / "column_name_embs.npz")
        column_name_embs = {table.name: column_name_embs[table.name] for table in self.data_lake.tables}
        column_value_embs = np.load(cache_dir / "column_value_embs.npz")
        column_value_embs = {table.name: column_value_embs[table.name] for table in self.data_lake.tables}
        column_embs = np.load(cache_dir / "column_embs.npz")
        column_embs = {table.name: column_embs[table.name] for table in self.data_lake.tables}
        table_name_embs = np.load(cache_dir / "table_name_embs.npz")
        table_name_embs = {table.name: table_name_embs[table.name] for table in self.data_lake.tables}
        table_embs = np.load(cache_dir / "table_embs.npz")
        table_embs = {table.name: table_embs[table.name] for table in self.data_lake.tables}

        self.lake_embs = LakeEmbs(
            self.config,
            column_name_embs,
            column_value_embs,
            column_embs,
            table_name_embs,
            table_embs,
        )

    def compute_embs(self) -> None:
        cache_dir = self.embs_cache_dir()
        if (cache_dir / "meta.json").exists():
            self.load_embs(cache_dir)
            return

        logger.info("computing embeddings")
        self.lake_embs = LakeEmbs(self.config, {}, {}, {}, {}, {})

        for table in tqdm.tqdm(self.data_lake.tables, desc="computing embeddings O(tables)"):
            col_name_strings = list(table.dataframe.columns)
            col_name_embs = self.emb_fun(col_name_strings)
            col_name_embs = np.stack(col_name_embs)
            self.lake_embs.column_name_embs[table.name] = col_name_embs

            col_value_strings = []
            for col_name in table.dataframe.columns:
                col_values = table.dataframe[col_name].dropna().astype(str).unique().tolist()
                col_values = col_values[: self.config.sqlake_embs_num_unique_values_per_column]
                col_value_strings.append(" ".join(col_values))
            col_value_embs = self.emb_fun(col_value_strings)
            col_value_embs = np.stack(col_value_embs)
            self.lake_embs.column_value_embs[table.name] = col_value_embs

            col_embs = np.mean([col_name_embs, col_value_embs], axis=0)
            self.lake_embs.column_embs[table.name] = col_embs

            table_name_emb = self.emb_fun([table.name])[0]
            self.lake_embs.table_name_embs[table.name] = table_name_emb

            agg_col_emb = np.mean(col_embs, axis=0)
            table_emb = np.mean([table_name_emb, agg_col_emb], axis=0)
            self.lake_embs.table_embs[table.name] = table_emb

        self.save_embs(cache_dir)

    @typing.override
    def query(
            self, query: str, trace: dict, query_result_pair: QueryResultPair | None = None
    ) -> tuple[pd.DataFrame, str | None]:
        trace["action_calls"] = []
        trace["retrieval_recall_at_iteration"] = []
        trace["retrieval_accuracy_at_iteration"] = []
        trace["used_tables_recall_at_iteration"] = []
        trace["used_tables_accuracy_at_iteration"] = []

        state = State(
            0,
            query,
            duckdb.connect(database=self.data_lake.path, read_only=True),
            self.emb_fun,
            self.data_lake,
            self.lake_embs,
            self.join_graph,
            ScratchPad(self.config),
            Ledger(self.config),
            History(self.config),
            ConstructorAgent(self.config),
            ReviewerAgent(self.config),
        )

        logger.info("starting main feedback loop")
        for iteration in range(self.config.sqlake_max_feedback_iterations):
            state.iteration = iteration
            logger.info("--- Iteration %d/%d ---", state.iteration + 1, self.config.sqlake_max_feedback_iterations)

            state.constructor.call(state, trace)

            self.execute_sql(state, trace)

            if iteration == self.config.sqlake_max_feedback_iterations - 1:
                logger.info("last iteration of main feedback loop, bypass reviewer agent")
                state.history.last_entry.feedback = ""
                state.history.last_entry.terminate = True
            else:
                state.reviewer.call(state, trace)

            if query_result_pair is not None:
                logger.debug("analyzing retrieved tables")
                retrieved_tables = list(state.scratchpad.lake_table_artifacts.keys())
                recall = retrieval_recall(retrieved_tables, query_result_pair.required_tables)
                accuracy = retrieval_accuracy(recall)
                trace["retrieval_recall_at_iteration"].append(recall)
                trace["retrieval_accuracy_at_iteration"].append(accuracy)

                logger.debug("analyzing used tables")
                used_tables = state.history.last_entry.used_tables
                used_tables_recall = retrieval_recall(used_tables, query_result_pair.required_tables)
                used_tables_accuracy = retrieval_accuracy(used_tables_recall)
                trace["used_tables_recall_at_iteration"].append(used_tables_recall)
                trace["used_tables_accuracy_at_iteration"].append(used_tables_accuracy)

            if state.history.last_entry.terminate:
                logger.info("reviewer terminated, return final result table")
                trace["all_rewritten_queries"] = [e.rewritten_query for e in state.history.entries]
                trace["final_iteration"] = state.iteration
                trace["history"] = state.history
                trace["num_tables_in_scratchpad"] = len(state.scratchpad.lake_table_artifacts.keys())

                if self.config.show_traces:
                    logger.info(
                        f"\n\nCONSTRUCTOR START\n{format_messages(state.constructor.messages)}\nCONSTRUCTOR END\n"
                    )
                    logger.info(f"\n\nREVIEWER START\n{format_messages(state.reviewer.messages)}\nREVIEWER END\n")

                if self.config.show_ledger:
                    logger.info(f"Final Ledger State:\n\n{state.ledger.ledger_block()}\n\n")

                return state.history.last_entry.result_df.copy(), state.history.last_entry.rewritten_query

        logger.error("main feedback loop stopped without reviewer terminating")
        raise ValueError("main feedback loop stopped without reviewer terminating")

    def execute_sql(self, state: State, trace: dict) -> None:
        logger.info("executing rewritten query")

        last_entry = state.history.last_entry
        rewritten_query = last_entry.rewritten_query

        try:
            result_df = state.conn.execute(rewritten_query).df()

            # Ensure deterministic ordering
            if "ORDER BY" not in rewritten_query[rewritten_query.rindex("SELECT"):]:
                result_df = result_df.sort_values(list(result_df.columns)).reset_index(drop=True)

            last_entry.result_df = result_df
            last_entry.execution_error = None

            # Determine which tables were used
            try:
                rewritten_query_json = json.loads(
                    state.conn.execute(f"SELECT json_serialize_sql($${rewritten_query}$$);").df().iat[0, 0]
                )
                last_entry.used_tables = list(sorted(extract_base_tables_rec(rewritten_query_json)))
            except Exception as e:
                logger.error(f"failed to determine used tables in rewritten query, set to empty list: {e}")
                last_entry.used_tables = []

        except Exception as e:
            logger.error(f"execution of rewritten query failed: {e}")
            last_entry.result_df = pd.DataFrame()
            last_entry.execution_error = str(e)
            last_entry.used_tables = []
