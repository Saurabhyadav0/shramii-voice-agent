"""RAG retrieval: FAQ and price list, one passage per heading, searched by meaning."""

from functools import lru_cache

from fastembed import TextEmbedding
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.vectorstores import InMemoryVectorStore
from langchain_text_splitters import MarkdownHeaderTextSplitter

from .config import ROOT

# Small, runs locally, and maps Hindi and English to the same space.
EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


class LocalEmbeddings(Embeddings):
    def __init__(self):
        self.model = TextEmbedding(EMBEDDING_MODEL, cache_dir=str(ROOT / ".cache"))

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [vector.tolist() for vector in self.model.embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


def load_passages() -> list[Document]:
    splitter = MarkdownHeaderTextSplitter([("##", "title")], strip_headers=True)
    passages = []
    for path in sorted((ROOT / "knowledge").glob("*.md")):
        for doc in splitter.split_text(path.read_text(encoding="utf-8")):
            if "title" in doc.metadata:
                title = doc.metadata["title"]
                passages.append(Document(f"{title}: {doc.page_content}", metadata={"title": title, "file": path.name}))
    return passages


@lru_cache(maxsize=1)
def retriever():
    store = InMemoryVectorStore(LocalEmbeddings())
    store.add_documents(load_passages())
    return store.as_retriever(search_kwargs={"k": 3})
