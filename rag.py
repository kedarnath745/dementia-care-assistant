import re
import logging
import unicodedata
from bisect import bisect_right
from pathlib import Path
from collections import Counter

from pypdf import PdfReader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sentence_transformers import SentenceTransformer
import chromadb

logging.getLogger("pypdf").setLevel(logging.ERROR)

DATA_DIR = Path("data") if Path("data").exists() else Path(".")
EXCLUDE = {"9789241596206_eng.pdf"}
COLLECTION = "dementia_guidelines"


def clean(text):
    text = unicodedata.normalize("NFKC", text)
    text = re.sub(r"Page \d+ of \d+", "", text)
    text = re.sub(r"(\w)\s?-\s*\n\s*(\w)", r"\1\2", text)
    text = re.sub(r"\s*\n\s*", " ", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def strip_repeated_lines(pages):
    counts = Counter(l.strip() for p in pages for l in set(p.split("\n")) if l.strip())
    thresh = max(3, int(0.3 * len(pages)))
    common = {l for l, c in counts.items() if c >= thresh}
    return ["\n".join(l for l in p.split("\n") if l.strip() not in common) for p in pages]


splitter = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=100)
chunks = []

for pdf in sorted(DATA_DIR.glob("*.pdf")):
    if pdf.name in EXCLUDE:
        continue
    raw = [p.extract_text() or "" for p in PdfReader(pdf).pages]
    pages = strip_repeated_lines(raw)

    # chunk the WHOLE document so sentences aren't cut at page breaks
    full, starts = "", []
    for text in pages:
        starts.append(len(full))
        full += clean(text) + " "

    docs = splitter.create_documents([full], add_start_index=True)
    for i, d in enumerate(docs):
        page = bisect_right(starts, d.metadata["start_index"])   # map back to page
        chunks.append({"id": f"{pdf.stem}-c{i}", "text": d.page_content,
                       "source": pdf.name, "page": page})

print("chunks:", len(chunks))
print(Counter(c["source"] for c in chunks))

model = SentenceTransformer("all-MiniLM-L6-v2")
embeddings = model.encode([c["text"] for c in chunks], batch_size=64,
                          normalize_embeddings=True, show_progress_bar=True)

client = chromadb.PersistentClient(path="chroma_db")
try:
    client.delete_collection(COLLECTION)
except Exception:
    pass
col = client.create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})

B = 256
for s in range(0, len(chunks), B):
    batch = chunks[s:s + B]
    col.add(ids=[c["id"] for c in batch],
            documents=[c["text"] for c in batch],
            embeddings=embeddings[s:s + B].tolist(),
            metadatas=[{"source": c["source"], "page": c["page"]} for c in batch])
print("stored:", col.count())