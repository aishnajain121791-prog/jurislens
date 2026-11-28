# Legal RAG Evaluation Report

Generated strictly from measured benchmark execution over 4 synthetic multi-page legal contracts and 34 hand-built QA items (30 answerable, 4 out-of-scope).

## Run Configuration
- **Embedding Model**: `all-MiniLM-L6-v2`
- **Reranker Model**: `cross-encoder/ms-marco-MiniLM-L-6-v2`
- **Top-K Pool / Rerank N**: `20` / `5`
- **Confidence Threshold**: `0.2`
- **LLM Configured**: `False` (no `GEMINI_API_KEY` or `OPENAI_API_KEY` set in `.env`)

## Retrieval & End-to-End Mode Comparison

| Mode | Retrieval Precision | Retrieval Recall | Context Relevance | Provenance Hit@K | Faithfulness | Answer Correctness | Citation Correctness | Hallucination-Free | Mean Latency (ms) | P95 Latency (ms) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `dense_only` | 0.2000 | 1.0000 | 0.1442 | 1.0000 | N/A | N/A | N/A | N/A | 15.93 | 25.30 |
| `bm25_only` | 0.1978 | 0.9667 | 0.1507 | 0.9667 | N/A | N/A | N/A | N/A | 1.52 | 2.26 |
| `hybrid` | 0.2000 | 1.0000 | 0.1447 | 1.0000 | N/A | N/A | N/A | N/A | 14.98 | 23.30 |
| `hybrid_reranker` | 0.2000 | 1.0000 | 0.1447 | 1.0000 | N/A | N/A | N/A | N/A | 423.07 | 523.24 |

## Hallucination-Check & Confidence Gate Notes

- **Pre-Generation Confidence Gate (`hybrid_reranker`)**: Evaluated across 4 out-of-scope questions. Measured abstention accuracy (correctly flagging `insufficient_information=True`): `1.0000`.

## Uncomputed Generation Metrics

`faithfulness`, `answer_correctness`, `citation_correctness` (LLM-emitted), and post-generation `hallucination_free_rate` could **not** be computed during this run because neither `GEMINI_API_KEY` nor `OPENAI_API_KEY` is configured in `.env`. Per project rules, no synthetic/mocked LLM outputs are included in this report. Re-run `python -m evaluation.run_eval` with a configured key in `.env` to populate those columns.
