import json
import logging
import pandas as pd
import typing
from pydantic import BaseModel, ValidationError

from lib import llms
from lib.approaches.base import BaseApproach
from lib.approaches.retriever import ChromaDBRetriever
from lib.benchmark.queries import extract_base_tables_rec
from lib.config import RunConfig
from lib.eval import QueryResultPair, retrieval_accuracy, retrieval_recall
from lib.lake import DataLake
from lib.util import format_messages, sanitize_duckdb_df

logger = logging.getLogger(__name__)


class SQLResponse(BaseModel):
    sql: str


class RetrieverRewriter(BaseApproach):
    def __init__(self, config: RunConfig):
        self.config: RunConfig = config
        self.retriever: ChromaDBRetriever = ChromaDBRetriever(self.config)

    @typing.override
    def prepare(self, data_lake: DataLake, trace: dict) -> None:
        self.retriever.prepare(data_lake, trace)

    @typing.override
    def query(
            self, query: str, trace: dict, query_result_pair: QueryResultPair | None = None
    ) -> tuple[pd.DataFrame, str | None]:
        ranking = self.retriever.retrieve(query, self.config.rewriter_retrieve_k, trace)

        if query_result_pair is not None:
            recall = retrieval_recall([t.name for t in ranking.tables], query_result_pair.required_tables)
            trace["retrieval_recall_at_iteration"] = [recall]
            logger.debug(f"retrieval_recall: {recall}")
            trace["retrieval_accuracy_at_iteration"] = [retrieval_accuracy(recall)]

        context = ranking.build_table_ranking_block(
            self.config.rewriter_trim_rows,
            self.config.rewriter_trim_cell_chars,
            self.config.rewriter_csv_quoting,
        )

        context_tokens = llms.count_tokens_str(context, self.config.llm_model)
        trace["context_tokens"] = context_tokens
        logger.debug(f"context_tokens: {context_tokens}")

        messages = [
            {
                "role": "system",
                "content": "You are a helpful assistant for querying data lakes with SQL.",
            },
            {
                "role": "user",
                "content": f"""
You are given a user-written SQL query and several table previews that were retrieved from a data lake. The user wrote the query assuming an idealized schema, so it makes incorrect assumptions about the schema and data of the tables in the data lake.
Rewrite the query as a valid SQL SELECT statement for DuckDB that captures the user's intent but could run on the provided tables.

Guidelines:
- Use only the shown tables and their columns
- Rename the columns so that the output matches the user's assumed column names.

Respond in JSON format: {{"sql": "your corrected query"}}.

Previews of the tables retrieved from the data lake:

{context}

User-written query:

{query}
""".strip(),
            },
        ]

        schema = SQLResponse.model_json_schema()
        schema["additionalProperties"] = False

        response_format = {
            "type": "json_schema",
            "name": "sqlake_constructor_response",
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
        content = response["output"][-1]["content"][-1]["text"]
        messages += response["output"]

        logger.info(f"total tokens: {response['usage']['total_tokens']}")

        if self.config.show_traces:
            logger.info(f"messages:\n{format_messages(messages)}")

        try:
            parsed = SQLResponse.model_validate_json(content)
            sql_query = parsed.sql.strip()
            trace["parsing_error"] = None
        except ValidationError:
            logger.warning(f"failed to validate query, return raw response: {content}")
            trace["parsing_error"] = "validation_failed"
            sql_query = content.strip()

        logger.debug(f"rewritten SQL:\n{sql_query}")

        try:
            result_df = sanitize_duckdb_df(self.retriever.data_lake.duckdb_conn.execute(sql_query).df())

            # Determine which tables were used
            try:
                sql_query_json = json.loads(
                    self.retriever.data_lake.duckdb_conn.execute(f"SELECT json_serialize_sql($${sql_query}$$);")
                    .df()
                    .iat[0, 0]
                )
                used_tables = list(sorted(extract_base_tables_rec(sql_query_json)))
            except Exception as e:
                logger.error(f"failed to determine used tables in rewritten query, set to empty list: {e}")
                used_tables = []

            if query_result_pair is not None:
                used_tables_recall = retrieval_recall(used_tables, query_result_pair.required_tables)
                used_tables_accuracy = retrieval_accuracy(used_tables_recall)
                trace["used_tables_recall_at_iteration"] = [used_tables_recall]
                trace["used_tables_accuracy_at_iteration"] = [used_tables_accuracy]
        except Exception as e:
            logger.warning(f"failed to execute SQL, return empty table:\n{sql_query}\nerror: {e}")
            trace["sql_execution_error"] = "sql_execution_failed"
            result_df = pd.DataFrame()
            trace["used_tables_recall_at_iteration"] = [0.0]
            trace["used_tables_accuracy_at_iteration"] = [0.0]

        return result_df, sql_query
