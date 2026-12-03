import abc
import logging
import pandas as pd

from lib.eval import QueryResultPair
from lib.lake import DataLake

logger = logging.getLogger(__name__)


class BaseApproach(abc.ABC):
    @abc.abstractmethod
    def prepare(self, data_lake: DataLake, trace: dict) -> None:
        pass

    @abc.abstractmethod
    def query(
            self, query: str, trace: dict, query_result_pair: QueryResultPair | None = None
    ) -> tuple[pd.DataFrame, str | None]:
        pass
