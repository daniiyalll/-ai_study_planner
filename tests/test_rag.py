from app.services.rag import chunk_pages, extractive_answer, retrieve, tokenize

PAGES = [
    (1, "Database normalization removes redundancy. First normal form requires "
        "atomic values. Second normal form removes partial dependencies. "
        "Third normal form removes transitive dependencies."),
    (2, "Photosynthesis converts sunlight into chemical energy in plants. "
        "Chlorophyll absorbs light in the leaves."),
]


def make_chunks():
    chunks = chunk_pages(PAGES, chunk_words=40, overlap_words=5)
    for chunk in chunks:
        chunk["document_name"] = "notes.pdf"
    return chunks


def test_chunking_keeps_pages():
    chunks = make_chunks()
    assert chunks
    assert {c["page_number"] for c in chunks} <= {1, 2}


def test_retrieval_finds_relevant_chunk_first():
    hits = retrieve("What is third normal form in normalization?", make_chunks())
    assert hits
    assert hits[0]["page_number"] == 1
    assert "normal" in hits[0]["content"].lower()


def test_retrieval_no_match_returns_empty():
    assert retrieve("quantum chromodynamics lattice gauge", make_chunks()) == []


def test_extractive_answer_cites_sources():
    hits = retrieve("normalization redundancy", make_chunks())
    answer = extractive_answer("normalization redundancy", hits)
    assert "notes.pdf" in answer
    assert "p. 1" in answer


def test_tokenize_drops_stopwords():
    assert "the" not in tokenize("the database and the table")
    assert "database" in tokenize("the database and the table")
