# Dementia-Care Assistant

A guardrailed, retrieval-augmented assistant for dementia care. It answers questions from clinical guidelines **with citations**, looks up patient records **under strict role-based permissions**, and drafts emails that are **only sent after explicit human approval**.

> **Disclaimer:** This is a demo / portfolio project. It uses a synthetic patient database and is **not** a medical device or a substitute for professional clinical advice.

## Features

- **Guidelines Q&A (RAG):** PDF guidelines (NICE, WHO) are chunked, embedded with MiniLM, stored in ChromaDB, and answered by an LLM with page-level citations plus a grounding check and a fallback to raw sources.
- **Semantic router:** classifies each request into `guidelines`, `records`, `email`, `complex` (agent loop) or `off_topic`.
- **Records tool:** read-only SQLite lookup; permissions are enforced in code (never by the LLM), per role and per assigned patient.
- **Email workflow:** draft, human approval, then send (outbox stub). Nothing is sent from model output alone.
- **Agent loop:** multi-step tool use with a hard step cap.
- **Guardrails:** input normalization, prompt-injection filtering, scope check, rate limiting, PII redaction on output, and a privacy-preserving audit log.
- **Evaluation:** labeled router set (32/32 correct) and end-to-end set (8/8 passing).

## Architecture

```
question -> input guardrails -> semantic router
                                  |- guidelines -> RAG (Chroma) -> grounded answer + citations
                                  |- records    -> permission-checked read-only DB
                                  |- email      -> draft -> human approval -> send
                                  |- complex    -> agent loop (step-capped)
                                  '- off_topic  -> refusal
                              -> output guardrails (PII redaction) -> audit log
```

| File | Purpose |
|---|---|
| `rag.py` | PDF ingestion, cleaning, chunking, embedding into ChromaDB |
| `query.py` | Retrieval, LLM answering, grounding checks |
| `assistant.py` | Orchestrator: router, tools, agent loop |
| `guardrails.py` | Input/output guardrails, rate limit, audit log |
| `tools.py` | Records lookup and email draft/approve/send |
| `seed_records.py` | Builds the synthetic records DB |
| `eval.py` | Live-LLM evaluation (router + end-to-end) |
| `tests/` | Offline test suite (51 tests, fake LLM) |
| `PLAN.md` | Project plan, decisions, status log |

## Getting started

**Requirements:** Python 3.13, a [Groq](https://console.groq.com) API key.

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (source .venv/bin/activate on macOS/Linux)
pip install openai python-dotenv pypdf langchain-text-splitters sentence-transformers chromadb pytest

echo GROQ_API_KEY=your_key_here > .env

# Place the guideline PDFs in this folder (not included, see below), then:
python rag.py            # build the vector index
python seed_records.py   # create the synthetic records DB
python assistant.py      # run the assistant
```

**Guideline sources (not redistributed):** NICE NG97 *Dementia: assessment, management and support* and the WHO mhGAP guideline. Download them from the publishers and place the PDFs in the project folder.

## Testing

```bash
pytest tests/test_offline.py        # no API key needed
python eval.py all                  # live LLM evaluation
```

## Roadmap

See [PLAN.md](PLAN.md). Phases 1-3 (tests, hardening, evaluation) are complete. Next: FastAPI service, real auth, approval endpoint and a web UI.

## About the author

**Yeramaneni Kedarnath Chowdary** - building safe, practical AI systems with a focus on retrieval-augmented generation, guardrails and evaluation.

- GitHub: [@your-username](https://github.com/your-username)
- LinkedIn: add your link here

## License

Add a license of your choice (e.g. MIT) before publishing.
