#!/usr/bin/env python3
"""
FastAPI REST + Server-Sent Events (SSE) Backend for ApexBuild Ontology-RAG.

Decouples the standalone HTML/CSS/JS frontend (`./frontend/`) from the
`HybridOntologyRAG` retrieval and Ollama streaming pipeline (`rag_engine.py`).
"""

import json
import logging
import os
import threading
import time
from typing import Any, Dict, Generator, List, Literal, Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from rag_engine import (
    DEFAULT_SYSTEM_PROMPT,
    NO_CONTEXT_RESPONSE,
    HybridOntologyRAG,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")
INDEX_HTML_PATH = os.path.join(FRONTEND_DIR, "index.html")

os.makedirs(FRONTEND_DIR, exist_ok=True)

app = FastAPI(
    title="ApexBuild Construction Ontology RAG API",
    description="Hybrid OWL Ontology + PDF RAG backend with SSE streaming via Ollama.",
    version="2.0.0",
)
app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")

_engine_lock = threading.Lock()
_engine: Optional[HybridOntologyRAG] = None


def get_engine() -> HybridOntologyRAG:
    """Return the singleton HybridOntologyRAG instance, initializing lazily if needed."""
    global _engine
    with _engine_lock:
        if _engine is None:
            logger.info("Initializing HybridOntologyRAG engine...")
            _engine = HybridOntologyRAG(chunk_size=850, chunk_overlap=150)
        return _engine


def _format_sse(event_name: str, payload: Dict[str, Any]) -> str:
    """Serialize a named Server-Sent Event frame."""
    return f"event: {event_name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


class ReindexRequest(BaseModel):
    """Request schema for rebuilding the PDF & OWL index with new chunk settings."""

    chunk_size: int = Field(850, ge=300, le=2000)
    chunk_overlap: int = Field(150, ge=0, le=1950)


class ChatMessage(BaseModel):
    """Single historical conversation turn."""

    role: Literal["user", "assistant"]
    content: str


class BaseRagChatRequest(BaseModel):
    """Shared RAG retrieval and generation parameters."""

    query: str = Field(..., min_length=1)
    history: List[ChatMessage] = Field(default_factory=list)
    fallback_entities: Optional[List[str]] = None
    temperature: float = Field(0.1, ge=0.0, le=1.5)
    num_ctx: int = Field(8192, ge=1024, le=32768)
    num_predict: int = Field(1024, ge=128, le=4096)
    top_p: float = Field(0.9, ge=0.1, le=1.0)
    top_k_pdf: int = Field(5, ge=1, le=10)
    top_k_owl: int = Field(6, ge=1, le=10)
    use_ontology_expansion: bool = True
    min_score_threshold: float = Field(0.08, ge=0.0, le=0.5)
    system_prompt: Optional[str] = None


class ChatRequest(BaseRagChatRequest):
    """Request schema for streaming a single-model ontology-grounded RAG answer."""

    model: str = "qwen2.5:7b"


class CompareChatRequest(BaseRagChatRequest):
    """Request schema for side-by-side comparison of two Ollama models on the same RAG context."""

    model_a: str = "qwen2.5:7b"
    model_b: str = "qwen2.5:3b"


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    """Serve the standalone HTML5 single-page frontend."""
    if not os.path.exists(INDEX_HTML_PATH):
        raise HTTPException(status_code=404, detail="frontend/index.html not found")
    return FileResponse(INDEX_HTML_PATH, media_type="text/html")


@app.get("/api/config")
def get_config() -> Dict[str, Any]:
    """Return installed Ollama models, default RAG parameters, and live index stats."""
    engine = get_engine()
    models = HybridOntologyRAG.get_available_ollama_models()
    default_model = next((m for m in models if "qwen2.5" in m.lower()), models[0])

    return {
        "models": models,
        "default_model": default_model,
        "defaults": {
            "temperature": 0.1,
            "num_ctx": 8192,
            "num_predict": 1024,
            "top_p": 0.9,
            "top_k_pdf": 5,
            "top_k_owl": 6,
            "use_ontology_expansion": True,
            "min_score_threshold": 0.08,
            "chunk_size": engine.chunk_size,
            "chunk_overlap": engine.chunk_overlap,
        },
        "default_system_prompt": DEFAULT_SYSTEM_PROMPT,
        "stats": {
            "owl_classes": len(engine.ontology.classes),
            "owl_properties": len(engine.ontology.properties),
            "pdf_files": len(engine.pdf_files_summary),
            "pdf_chunks": len(engine.pdf_chunks),
            "owl_filename": os.path.basename(engine.owl_path),
            "chunk_size": engine.chunk_size,
            "chunk_overlap": engine.chunk_overlap,
        },
    }


@app.get("/api/pdfs")
def list_pdfs() -> Dict[str, Any]:
    """Return summary metadata for all indexed PDF files in `./PDF/`."""
    engine = get_engine()
    total_pages = sum(int(f.get("pages", 0)) for f in engine.pdf_files_summary)
    return {
        "files": engine.pdf_files_summary,
        "total_files": len(engine.pdf_files_summary),
        "total_pages": total_pages,
        "total_chunks": len(engine.pdf_chunks),
    }


@app.get("/api/pdfs/{filename}")
def get_pdf_chunks(filename: str) -> Dict[str, Any]:
    """Return file summary and all indexed text chunks for a specific PDF filename."""
    engine = get_engine()
    file_info = next(
        (f for f in engine.pdf_files_summary if f["filename"] == filename),
        None,
    )
    if file_info is None:
        raise HTTPException(status_code=404, detail=f"PDF '{filename}' not found in index")

    chunks = [
        {
            "id": c["id"],
            "source": c["source"],
            "page": c["page"],
            "chunk_index_on_page": c["chunk_index_on_page"],
            "text": c["text"],
            "ontology_classes": c["ontology_classes"],
        }
        for c in engine.pdf_chunks
        if c["source"] == filename
    ]
    return {"file": file_info, "chunks": chunks}


@app.get("/api/ontology")
def get_ontology() -> Dict[str, Any]:
    """Return structured OWL classes, axioms, and properties for the Ontology Explorer."""
    engine = get_engine()
    classes_out: List[Dict[str, Any]] = []
    for cname, cinfo in sorted(engine.ontology.classes.items()):
        all_sups = engine.ontology.get_transitive_superclasses(cname)
        classes_out.append(
            {
                "name": cname,
                "superclasses": cinfo.superclasses,
                "transitive_superclasses": all_sups,
                "subclasses": cinfo.subclasses,
                "restrictions": cinfo.restrictions,
                "equivalents": cinfo.equivalents,
                "disjoints": cinfo.disjoints,
                "verbalized_text": cinfo.to_verbalized_text(all_superclasses=all_sups),
            }
        )

    properties_out: List[Dict[str, Any]] = []
    for pname, pinfo in sorted(engine.ontology.properties.items()):
        properties_out.append(
            {
                "name": pname,
                "prop_type": pinfo.prop_type,
                "domains": pinfo.domains,
                "ranges": pinfo.ranges,
                "sub_properties_of": pinfo.sub_properties_of,
                "inverse_of": pinfo.inverse_of,
                "verbalized_text": pinfo.to_verbalized_text(),
            }
        )

    return {
        "owl_filename": os.path.basename(engine.owl_path),
        "classes": classes_out,
        "properties": properties_out,
    }


@app.post("/api/reindex")
def reindex_knowledge_base(req: ReindexRequest) -> Dict[str, Any]:
    """Rebuild the OWL & PDF index with updated chunking parameters."""
    global _engine
    if req.chunk_overlap >= req.chunk_size:
        raise HTTPException(
            status_code=400,
            detail=(
                f"chunk_overlap ({req.chunk_overlap}) must be strictly less than "
                f"chunk_size ({req.chunk_size})"
            ),
        )

    with _engine_lock:
        logger.info(
            "Rebuilding HybridOntologyRAG index (chunk_size=%d, chunk_overlap=%d)...",
            req.chunk_size,
            req.chunk_overlap,
        )
        _engine = HybridOntologyRAG(
            chunk_size=req.chunk_size,
            chunk_overlap=req.chunk_overlap,
        )
        return {
            "status": "ok",
            "stats": {
                "owl_classes": len(_engine.ontology.classes),
                "owl_properties": len(_engine.ontology.properties),
                "pdf_files": len(_engine.pdf_files_summary),
                "pdf_chunks": len(_engine.pdf_chunks),
                "owl_filename": os.path.basename(_engine.owl_path),
                "chunk_size": _engine.chunk_size,
                "chunk_overlap": _engine.chunk_overlap,
            },
        }


def _prepare_rag_context(
    engine: HybridOntologyRAG, req: BaseRagChatRequest, query_clean: str
) -> tuple[Dict[str, Any], int, List[Dict[str, str]]]:
    """Run hybrid retrieval once and build token-budgeted LLM messages."""
    t0 = time.time()
    retrieval_res = engine.retrieve(
        query=query_clean,
        top_k_pdf=req.top_k_pdf,
        top_k_owl=req.top_k_owl,
        use_ontology_expansion=req.use_ontology_expansion,
        min_pdf_score=req.min_score_threshold,
        min_owl_score=max(0.12, req.min_score_threshold),
        fallback_entities=req.fallback_entities,
    )
    retrieval_ms = int((time.time() - t0) * 1000)

    llm_messages: List[Dict[str, str]] = []
    if retrieval_res["has_relevant_context"]:
        history_dicts = [{"role": m.role, "content": m.content} for m in req.history]
        sys_prompt = (req.system_prompt or "").strip() or DEFAULT_SYSTEM_PROMPT
        llm_messages = engine.build_messages(
            query=query_clean,
            retrieval_result=retrieval_res,
            chat_history=history_dicts,
            system_prompt=sys_prompt,
            num_ctx=req.num_ctx,
            num_predict=req.num_predict,
        )
    return retrieval_res, retrieval_ms, llm_messages


@app.post("/api/chat")
def chat_stream(req: ChatRequest) -> StreamingResponse:
    """
    Execute hybrid retrieval and stream LLM answer tokens via Server-Sent Events (SSE).

    SSE Event Sequence:
    - `retrieval`: matched OWL axioms, PDF chunks, and retrieval latency.
    - `guardrail`: deterministic fallback message when no context meets threshold.
    - `token`: incremental answer token streamed from Ollama.
    - `done`: generation timing and completion status.
    """
    query_clean = req.query.strip()
    if not query_clean:
        raise HTTPException(status_code=400, detail="Query must not be empty")

    engine = get_engine()

    def event_generator() -> Generator[str, None, None]:
        retrieval_res, retrieval_ms, llm_messages = _prepare_rag_context(
            engine, req, query_clean
        )
        yield _format_sse(
            "retrieval",
            {"retrieval": retrieval_res, "retrieval_ms": retrieval_ms},
        )

        # Empty-context guardrail: refuse without invoking LLM when no relevant sources exist
        if not retrieval_res["has_relevant_context"]:
            yield _format_sse(
                "guardrail",
                {"content": NO_CONTEXT_RESPONSE, "threshold": req.min_score_threshold},
            )
            yield _format_sse("done", {"gen_sec": 0.0, "guardrail_triggered": True})
            return

        t_gen = time.time()
        for tok in engine.stream_ollama_chat(
            messages=llm_messages,
            model=req.model,
            temperature=req.temperature,
            num_ctx=req.num_ctx,
            top_p=req.top_p,
            num_predict=req.num_predict,
        ):
            yield _format_sse("token", {"token": tok})

        gen_sec = round(time.time() - t_gen, 2)
        yield _format_sse(
            "done",
            {"gen_sec": gen_sec, "guardrail_triggered": False},
        )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/chat/compare")
def chat_compare_stream(req: CompareChatRequest) -> StreamingResponse:
    """
    Run hybrid retrieval once and stream two Ollama models sequentially for
    fair side-by-side comparison without local GPU/RAM contention.

    SSE Event Sequence:
    - `retrieval`: shared OWL axioms, PDF chunks, and retrieval latency.
    - `guardrail`: deterministic fallback message when no context meets threshold.
    - `model_start`: `{slot: "a"|"b", model}`
    - `token`: `{slot: "a"|"b", token}`
    - `model_done`: `{slot, model, gen_sec, est_tokens, tok_per_sec}`
    - `done`: `{guardrail_triggered}`
    """
    query_clean = req.query.strip()
    if not query_clean:
        raise HTTPException(status_code=400, detail="Query must not be empty")

    engine = get_engine()

    def event_generator() -> Generator[str, None, None]:
        retrieval_res, retrieval_ms, llm_messages = _prepare_rag_context(
            engine, req, query_clean
        )
        yield _format_sse(
            "retrieval",
            {"retrieval": retrieval_res, "retrieval_ms": retrieval_ms},
        )

        if not retrieval_res["has_relevant_context"]:
            yield _format_sse(
                "guardrail",
                {"content": NO_CONTEXT_RESPONSE, "threshold": req.min_score_threshold},
            )
            yield _format_sse("done", {"guardrail_triggered": True})
            return

        for slot, model_name in (("a", req.model_a), ("b", req.model_b)):
            yield _format_sse("model_start", {"slot": slot, "model": model_name})
            t_gen = time.time()
            chunks_count = 0
            char_count = 0
            for tok in engine.stream_ollama_chat(
                messages=llm_messages,
                model=model_name,
                temperature=req.temperature,
                num_ctx=req.num_ctx,
                top_p=req.top_p,
                num_predict=req.num_predict,
            ):
                chunks_count += 1
                char_count += len(tok)
                yield _format_sse("token", {"slot": slot, "token": tok})

            gen_sec = round(time.time() - t_gen, 2)
            est_tokens = max(chunks_count, char_count // 4)
            tok_per_sec = round(est_tokens / max(gen_sec, 0.01), 1)
            yield _format_sse(
                "model_done",
                {
                    "slot": slot,
                    "model": model_name,
                    "gen_sec": gen_sec,
                    "est_tokens": est_tokens,
                    "tok_per_sec": tok_per_sec,
                },
            )

        yield _format_sse("done", {"guardrail_triggered": False})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("server:app", host="127.0.0.1", port=8000, reload=True)
