import base64
import json
import shutil
import uuid
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from app.core.config import chunks_path, graph_path, qdrant_collection_name, repo_dir
from app.ingestion import indexer as indexer_module
from app.ingestion.embeddings import EmbeddingClient, set_embedder
from app.ingestion.file_router import classify_file, route_file
from app.ingestion.graph_builder import DependencyGraphBuilder
from app.ingestion.indexer import hybrid_indexer
from app.ingestion.parsers.code_parser import parse_code_file
from app.ingestion.parsers.doc_parser import parse_doc_file
from app.ingestion.parsers.image_parser import parse_image_file
from app.ingestion.pipeline import index_repository
from app.schemas.repository import RepoStatusEnum

_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/nY8AAAAASUVORK5CYII="
)


def _fake_embedder() -> EmbeddingClient:
    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        vectors = [[float(len(text) % 7) + 1.0] * 8 for text in payload["input"]]
        return httpx.Response(200, json={"model": payload["model"], "embeddings": vectors})

    return EmbeddingClient(
        client=httpx.Client(transport=httpx.MockTransport(handler)),
        batch_size=4,
    )


def test_file_router_skips_build_and_vendor(tmp_path: Path):
    assert classify_file(Path("build/generated.js")) is None
    assert classify_file(Path("vendor/lib/util.go")) is None
    assert classify_file(Path("target/classes/Main.java")) is None
    assert classify_file(Path(".env")) is None
    (tmp_path / "src").mkdir()
    source = tmp_path / "src" / "app.py"
    source.write_text("pass\n", encoding="utf-8")
    route = route_file(source, tmp_path)
    assert route is not None
    assert route.file_path == "src/app.py"
    assert route.modality == "code"


def test_code_parser_preserves_lines_and_builds_graph(tmp_path: Path):
    source = tmp_path / "service.py"
    source.write_text(
        "import os\n"
        "from utils import helper\n"
        "\n"
        "class Service:\n"
        "    def run(self):\n"
        "        return helper(os.getcwd())\n",
        encoding="utf-8",
    )
    artefact = parse_code_file(source, tmp_path)
    chunks = {chunk.get("symbol"): chunk for chunk in artefact.chunks if "symbol" in chunk}
    assert chunks["Service"]["start_line"] == 4
    assert chunks["Service"]["end_line"] == 6
    assert chunks["Service"]["text"].startswith("class Service:")
    assert "utils" in artefact.imports
    assert "helper" in artefact.calls

    builder = DependencyGraphBuilder("test-code-graph", use_kuzu=False)
    builder.add_module(
        artefact.file_path,
        imports=artefact.imports,
        calls=artefact.calls,
        symbols=artefact.functions + artefact.classes,
    )
    assert "utils" in builder.get_neighbors("service.py")
    assert "helper" in builder.get_neighbors("service.py")
    path = builder.save(tmp_path / "graph.json")
    loaded = DependencyGraphBuilder.load(path, "test-code-graph")
    assert "utils" in loaded.get_neighbors("service.py")


def test_kuzu_graph_db_persists_nodes_and_edges(tmp_path: Path):
    pytest.importorskip("kuzu")
    builder = DependencyGraphBuilder("test-kuzu-graph", db_path=tmp_path / "graph.kuzu")
    assert builder.kuzu_backend
    try:
        builder.add_module("app.py", imports=["os"], calls=["helper"], symbols=["main"])
        assert "os" in builder.get_neighbors("app.py")
        assert "app.py" in builder.get_dependents("os")
        result = builder.connection.execute(
            "MATCH (m:MODULE)-[e:EDGE]->(n:MODULE) RETURN m.path, n.path, e.kind"
        )
        assert sorted(tuple(row) for row in result.get_all()) == [
            ("app.py", "helper", "calls"),
            ("app.py", "main", "defines"),
            ("app.py", "os", "imports"),
        ]
        assert (tmp_path / "graph.kuzu").exists()
    finally:
        builder.close()


def test_doc_parser_pdf_page_and_log_metadata(tmp_path: Path):
    pytest.importorskip("pymupdf")
    import pymupdf

    pdf = tmp_path / "design.pdf"
    document = pymupdf.open()
    document.new_page().insert_text((72, 72), "System Architecture")
    document.save(pdf)
    document.close()

    pdf_chunks = parse_doc_file(pdf, tmp_path)
    assert pdf_chunks
    assert pdf_chunks[0]["modality"] == "pdf"
    assert pdf_chunks[0]["page"] == 1
    assert "Architecture" in pdf_chunks[0]["text"]

    log = tmp_path / "app.log"
    log.write_text("INFO start\nERROR boom\n", encoding="utf-8")
    log_chunks = parse_doc_file(log, tmp_path)
    assert log_chunks[0]["modality"] == "log"
    assert log_chunks[0]["start_line"] == 1
    assert log_chunks[0]["end_line"] == 2


def test_image_parser_structured_vlm_chunks(tmp_path: Path):
    image = tmp_path / "architecture.png"
    image.write_bytes(_PNG)
    payload = {
        "response": json.dumps(
            {
                "caption": "Service architecture diagram",
                "components": [{"name": "API", "type": "box", "description": "entry point"}],
                "arrows": [{"from": "API", "to": "DB", "label": "reads"}],
                "ocr_text": "API DB",
            }
        )
    }
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    with httpx.Client(transport=transport) as client:
        parsed = parse_image_file(image, tmp_path, client=client, base_url="http://ollama.test")

    assert parsed["source"] == "vlm"
    assert parsed["caption"] == "Service architecture diagram"
    kinds = {chunk["kind"] for chunk in parsed["chunks"]}
    assert {"image_summary", "image_component", "image_arrow"} <= kinds
    assert all(chunk["modality"] == "image" for chunk in parsed["chunks"])


def test_pipeline_writes_dual_indexes_and_graph(tmp_path: Path, monkeypatch):
    from app.ingestion.parsers import image_parser

    monkeypatch.setattr(
        image_parser,
        "get_settings",
        lambda: type(
            "VisionSettings",
            (),
            {
                "vision_enabled": False,
                "vision_model": "embeddinggemma-2",
                "ollama_base_url": "http://localhost:11434",
                "ollama_request_timeout": 0.1,
            },
        )(),
    )
    monkeypatch.setattr(
        indexer_module,
        "get_settings",
        lambda: SimpleNamespace(
            qdrant_url="http://localhost:6333",
            qdrant_api_key="",
            qdrant_local_path=str(tmp_path / "qdrant_local"),
            qdrant_collection_prefix="codesense",
            qdrant_bm25_model="qdrant/bm25",
            embedding_dim=8,
            ollama_request_timeout=0.1,
        ),
    )
    hybrid_indexer._client = None
    embedder = _fake_embedder()
    set_embedder(embedder)
    repo_id = f"test-{uuid.uuid4().hex[:8]}"
    source = tmp_path / "source"
    (source / "src").mkdir(parents=True)
    (source / "docs").mkdir()
    (source / "vendor").mkdir()
    (source / "src" / "app.py").write_text(
        "import os\n\ndef main():\n    return os.getcwd()\n", encoding="utf-8"
    )
    (source / "docs" / "notes.md").write_text("# Notes\n\nHello\n", encoding="utf-8")
    (source / "docs" / "arch.png").write_bytes(_PNG)
    (source / "vendor" / "ignored.js").write_text("var x = 1;\n", encoding="utf-8")

    phases: list[RepoStatusEnum] = []
    try:
        result = index_repository(repo_id, source_root=source, on_phase=phases.append)
        assert phases == [RepoStatusEnum.parsing, RepoStatusEnum.indexing]
        assert result.files_processed == 3
        assert result.files_skipped == 1
        assert result.artefact_counts["code"] == 1
        assert result.artefact_counts["image"] == 1
        assert result.chunk_count > 0

        repo = repo_dir(repo_id)
        assert chunks_path(repo_id).exists()
        assert graph_path(repo_id).exists()
        assert (repo / "graph.kuzu").exists()
        assert not (repo / "bm25.pkl").exists()
        if hybrid_indexer.backend == "qdrant-local":
            assert (tmp_path / "qdrant_local").exists()
        assert hybrid_indexer.point_count(repo_id) == result.chunk_count
        collection = hybrid_indexer._get_client().get_collection(qdrant_collection_name(repo_id))
        assert "gemma" in collection.config.params.vectors
        assert "bm25" in collection.config.params.sparse_vectors
        assert not (repo / "vendor").exists()

        manifest = json.loads((repo / "manifest.json").read_text(encoding="utf-8"))
        assert manifest["embedding_backend"] == embedder.backend
        assert manifest["vector_backend"] in {"qdrant-server", "qdrant-local"}
        assert manifest["qdrant_points"] == result.chunk_count
        assert manifest["graph_backend"] == "kuzu"
        assert manifest["artifacts"]["graph_db"] == "graph.kuzu"

        chunks = [json.loads(line) for line in chunks_path(repo_id).read_text(encoding="utf-8").splitlines()]
        code_chunk = next(chunk for chunk in chunks if chunk["modality"] == "code" and "symbol" in chunk)
        assert code_chunk["file_path"] == "src/app.py"
        assert code_chunk["start_line"] == 3
        assert code_chunk["end_line"] == 4

        lexical = hybrid_indexer.bm25_search(repo_id, "main", top_k=5)
        assert lexical
        assert all("snippet" in item for item in lexical)
        semantic = hybrid_indexer.vector_search(repo_id, "main function", top_k=5)
        assert semantic
        assert all(item["start_line"] >= 1 for item in semantic)
        assert hybrid_indexer.get_chunks(repo_id)
    finally:
        hybrid_indexer.clear_repo(repo_id)
        set_embedder(None)
        shutil.rmtree(repo_dir(repo_id), ignore_errors=True)


def test_content_aware_routing_for_specs_logs_and_reports(tmp_path: Path):
    spec = tmp_path / "spec.json"
    spec.write_text('{"openapi":"3.0.0","paths":{"/ping":{"get":{}}}}', encoding="utf-8")
    log = tmp_path / "app.log.txt"
    log.write_text("2026-01-01 INFO started\n2026-01-01 ERROR failed\n", encoding="utf-8")
    report = tmp_path / "results.json"
    report.write_text('{"testResults":[{"name":"test_ok","status":"passed"}]}', encoding="utf-8")
    notes = tmp_path / "notes.txt"
    notes.write_text("# Notes\nJust text.\n", encoding="utf-8")

    assert route_file(spec, tmp_path).modality == "openapi"
    assert route_file(log, tmp_path).modality == "log"
    assert route_file(report, tmp_path).modality == "test_report"
    assert route_file(notes, tmp_path).modality == "docs"
    assert parse_doc_file(log, tmp_path, modality="log")[0]["modality"] == "log"
    assert parse_doc_file(report, tmp_path, modality="test_report")[0]["modality"] == "test_report"
