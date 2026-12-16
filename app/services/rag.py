"""Local RAG: PDF text extraction, chunking, TF-IDF/cosine retrieval.

Pure Python (no FAISS/Chroma install needed). The proposal names a vector
DB; TF-IDF over chunks gives the same retrieve-then-answer workflow for a
student project and runs anywhere. See README 'Known limitations'.
"""
import math
import re
from collections import Counter

STOPWORDS = set(
    "a an the and or of to in is are was were be been for on with as at by it "
    "this that these those i you he she we they what which who whom how when "
    "where why can could should would do does did have has had not no yes if "
    "then than so such into from about over under more most other some any".split()
)
TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9\-']*")


def tokenize(text):
    return [t for t in TOKEN_RE.findall((text or "").lower()) if t not in STOPWORDS and len(t) > 1]


def extract_pdf_pages(path):
    """Return [(page_number, text), ...] using PyPDF."""
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages = []
    for i, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        if text.strip():
            pages.append((i, text))
    return pages, len(reader.pages)


def chunk_pages(pages, chunk_words=180, overlap_words=30):
    """Split [(page, text)] into overlapping word chunks, keeping the page."""
    chunks = []
    for page_number, text in pages:
        words = re.sub(r"\s+", " ", text).strip().split()
        if not words:
            continue
        step = max(1, chunk_words - overlap_words)
        for start in range(0, len(words), step):
            piece = words[start:start + chunk_words]
            if len(piece) < 8 and chunks and start > 0:
                break  # trailing sliver already covered by overlap
            chunks.append({"page_number": page_number, "content": " ".join(piece)})
            if start + chunk_words >= len(words):
                break
    return chunks


def _tfidf_vectors(documents):
    """documents: list of token lists. Returns (vectors, idf)."""
    n = len(documents)
    df = Counter()
    for tokens in documents:
        df.update(set(tokens))
    idf = {term: math.log((1 + n) / (1 + count)) + 1.0 for term, count in df.items()}
    vectors = []
    for tokens in documents:
        counts = Counter(tokens)
        total = max(1, len(tokens))
        vectors.append({t: (c / total) * idf.get(t, 1.0) for t, c in counts.items()})
    return vectors, idf


def _cosine(a, b):
    if not a or not b:
        return 0.0
    dot = sum(value * b.get(term, 0.0) for term, value in a.items())
    norm_a = math.sqrt(sum(v * v for v in a.values()))
    norm_b = math.sqrt(sum(v * v for v in b.values()))
    return dot / (norm_a * norm_b) if norm_a and norm_b else 0.0


def retrieve(query, chunks, top_k=4):
    """Rank chunks for a query.

    chunks: objects/dicts with content, page_number, and a document name
    (``document_name`` key or ``document.filename``). Returns a list of
    dicts {content, page_number, document_name, score} best-first,
    only including chunks with a positive score.
    """
    if not query or not chunks:
        return []
    contents = [c["content"] if isinstance(c, dict) else c.content for c in chunks]
    doc_tokens = [tokenize(c) for c in contents]
    vectors, idf = _tfidf_vectors(doc_tokens)
    query_counts = Counter(tokenize(query))
    if not query_counts:
        return []
    total = sum(query_counts.values())
    query_vector = {t: (c / total) * idf.get(t, math.log(1 + len(chunks)) + 1.0)
                    for t, c in query_counts.items()}
    scored = []
    for chunk, vector, content in zip(chunks, vectors, contents):
        score = _cosine(query_vector, vector)
        if score <= 0:
            continue
        if isinstance(chunk, dict):
            name = chunk.get("document_name", "Document")
            page = chunk.get("page_number")
        else:
            name = chunk.document.filename if getattr(chunk, "document", None) else "Document"
            page = chunk.page_number
        scored.append({"content": content, "page_number": page,
                       "document_name": name, "score": round(score, 4)})
    return sorted(scored, key=lambda r: r["score"], reverse=True)[:top_k]


def extractive_answer(query, retrieved):
    """Build a cited answer from retrieved chunks (no LLM required)."""
    if not retrieved:
        return ("I couldn't find anything relevant to that question in your uploaded "
                "PDFs. Try different keywords, or upload the lecture that covers it.")
    query_terms = set(tokenize(query))
    lines = ["Based on your uploaded notes:"]
    used = 0
    for hit in retrieved:
        sentences = re.split(r"(?<=[.!?])\s+", hit["content"])
        ranked = sorted(
            sentences,
            key=lambda s: len(query_terms & set(tokenize(s))), reverse=True,
        )
        picked = [s.strip() for s in ranked[:2] if s.strip()]
        if not picked:
            continue
        citation = hit["document_name"]
        if hit.get("page_number"):
            citation += f", p. {hit['page_number']}"
        for sentence in picked:
            lines.append(f"- {sentence} [{citation}]")
            used += 1
        if used >= 5:
            break
    lines.append("\nSources: " + "; ".join(
        f"{h['document_name']}" + (f" p. {h['page_number']}" if h.get("page_number") else "")
        for h in retrieved))
    return "\n".join(lines)
