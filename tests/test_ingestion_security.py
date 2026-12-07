import io
from pathlib import Path
import zipfile

import pytest

from app.ingestion.file_router import classify_file
from app.ingestion.zip_loader import UnsafeZipError, safe_extract_zip


def test_safe_extract_zip_blocks_path_traversal(tmp_path: Path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../../evil.txt", "malicious")

    with pytest.raises(UnsafeZipError, match="path-traversal"):
        safe_extract_zip(buf.getvalue(), tmp_path / "extract", max_bytes=1024 * 1024)


def test_safe_extract_zip_enforces_size_limit(tmp_path: Path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("big.txt", "A" * 2048)

    with pytest.raises(UnsafeZipError, match="exceeds"):
        safe_extract_zip(buf.getvalue(), tmp_path / "extract", max_bytes=100)


def test_file_router_ignores_generated_and_unsupported():
    assert classify_file(Path(".git/config")) is None
    assert classify_file(Path("node_modules/pkg/index.js")) is None
    assert classify_file(Path("bin/payload.exe")) is None
    assert classify_file(Path("src/app.py")) == "code"
    assert classify_file(Path("docs/arch.png")) == "image"
