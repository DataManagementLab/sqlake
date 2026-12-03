import chromadb
import logging
import numpy as np
import pathlib
import torch
from chromadb.config import Settings
from chromadb.errors import NotFoundError
from chromadb.utils import embedding_functions
from sentence_transformers import SentenceTransformer

from lib.config import RunConfig
from lib.lake import DataLake, TableRanking
from lib.util import get_data_path

logger = logging.getLogger(__name__)


class ChromaDBRetriever:
    # noinspection PyTypeChecker
    def __init__(self, config: RunConfig):
        self.config: RunConfig = config
        self.persist_dir: pathlib.Path = get_data_path() / "chroma"

        # data lake-specific, set in prepare
        self.data_lake: DataLake = None
        self.emb_fun: embedding_functions.SentenceTransformerEmbeddingFunction = None
        self.client: chromadb.ClientAPI = None
        self.collection: chromadb.Collection = None

    def prepare(self, data_lake: DataLake, trace: dict) -> None:
        self.data_lake = data_lake

        if torch.cuda.is_available():
            device = "cuda"
        else:
            logger.info("not using cuda")
            device = "cpu"

        self.emb_fun = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name=self.config.embedding_model, device=device
        )

        # hack to disable sentence_transformers loading bar
        model_encode = self.emb_fun._model.encode

        def new_model_encode(*args, **kwargs):
            kwargs["show_progress_bar"] = False
            kwargs["batch_size"] = self.config.embedding_batch_size
            return model_encode(*args, **kwargs)

        self.emb_fun._model.encode = new_model_encode

        self.client = chromadb.PersistentClient(
            path=self.persist_dir,
            settings=Settings(
                is_persistent=True,
                persist_directory=str(self.persist_dir),
                anonymized_telemetry=False,
            ),
        )

        collection_name = f"{self.emb_fun.model_name}_{str(self.data_lake.path).replace('/', '-')}"

        try:
            self.collection = self.client.get_collection(
                collection_name,
                embedding_function=self.emb_fun,
            )
            logger.info(f"loaded cached collection: {collection_name}")
        except NotFoundError:
            logger.info(f"collection does not exist, need to create: {collection_name}")
            self.collection = self.client.create_collection(
                name=collection_name,
                metadata={"hnsw:space": "cosine"},
                embedding_function=self.emb_fun,
            )

            documents, metadatas, ids = [], [], []
            for table in self.data_lake.tables:
                documents.append(table.dataframe.to_csv(index=False))
                metadatas.append({"table_name": table.name})
                ids.append(table.name)

            if documents:
                self.collection.add(documents=documents, metadatas=metadatas, ids=ids)
            logger.info(f"created and cached collection: {collection_name}")

    def retrieve(self, query: str, k: int, trace: dict) -> TableRanking:
        ids = self.collection.query(query_texts=[query], n_results=k)["ids"][0]
        tables = [self.data_lake.name_to_table[tid] for tid in ids]
        return TableRanking(tables)


class SBERTEmbeddingFunction:
    def __init__(self, config: RunConfig) -> None:
        self.config: RunConfig = config
        if torch.cuda.is_available():
            device = "cuda"
        else:
            logger.info("not using cuda")
            device = "cpu"
        self.model = SentenceTransformer(self.config.embedding_model, device=device)

    def __call__(self, texts: list[str]) -> np.ndarray:
        return self.model.encode(texts, show_progress_bar=False, batch_size=self.config.embedding_batch_size)
