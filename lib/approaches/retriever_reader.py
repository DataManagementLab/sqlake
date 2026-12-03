import io
import logging
import numpy as np
import pandas as pd
import typing
from pandas.errors import ParserError

from lib import llms
from lib.approaches.base import BaseApproach
from lib.approaches.retriever import ChromaDBRetriever
from lib.config import RunConfig
from lib.eval import QueryResultPair, retrieval_accuracy, retrieval_recall
from lib.lake import DataLake
from lib.util import format_messages

logger = logging.getLogger(__name__)


class RetrieverReader(BaseApproach):
    def __init__(self, config: RunConfig) -> None:
        self.config: RunConfig = config
        self.retriever: ChromaDBRetriever = ChromaDBRetriever(self.config)

    @typing.override
    def prepare(self, data_lake: DataLake, trace: dict) -> None:
        self.retriever.prepare(data_lake, trace)

    @typing.override
    def query(
            self, query: str, trace: dict, query_result_pair: QueryResultPair | None = None
    ) -> tuple[pd.DataFrame, str | None]:
        ranking = self.retriever.retrieve(query, self.config.reader_retrieve_k, trace)

        if query_result_pair is not None:
            recall = retrieval_recall([t.name for t in ranking.tables], query_result_pair.required_tables)
            trace["retrieval_recall_at_iteration"] = [recall]
            logger.debug(f"retrieval_recall: {recall}")
            trace["retrieval_accuracy_at_iteration"] = [retrieval_accuracy(recall)]

        context = ranking.build_table_ranking_block(
            self.config.reader_trim_rows,
            self.config.reader_trim_cell_chars,
            self.config.reader_csv_quoting,
        )

        context_tokens = llms.count_tokens_str(context, self.config.llm_model)
        trace["context_tokens"] = context_tokens
        logger.debug(f"context_tokens: {context_tokens}")

        messages = [
            {
                "role": "system",
                "content": "You are a helpful assistant for table question answering.",
            },
            {
                "role": "user",
                "content": f"""
You are given a user-written SQL query and several table previews that were retrieved from a data lake. The user wrote the query assuming an idealized schema, so it makes incorrect assumptions about the schema and data of the tables in the data lake.
Provide the answer to the user query as a CSV table. Make sure to capture the user's intent but apply it to the provided tables.

Guidelines:
- Use only the shown tables and their columns.
- Ensure the answer table matches the user's assumed column names.

Return only a CSV without any additional explanation.

Previews of the tables retrieved from the data lake:

{context}

User-written query:

{query}
""".strip(),
            },
        ]

        request = {
            "model": self.config.llm_model,
            "reasoning": {"effort": self.config.llm_reasoning_effort, "summary": "auto"},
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
            df = pd.read_csv(io.StringIO(content))
            trace["parsing_error"] = None
        except ParserError:
            logger.warning(f"failed to parse table, return empty table: {content}")
            trace["parsing_error"] = "csv_parsing_failed"
            df = pd.DataFrame()

        trace["used_tables_recall_at_iteration"] = [np.nan]
        trace["used_tables_accuracy_at_iteration"] = [np.nan]

        return df, None
