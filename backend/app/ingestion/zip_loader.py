import io
from pathlib import Path
import zipfile


class UnsafeZipError(ValueError):
    """Raised when a ZIP archive fails security or size validation."""


def safe_extract_zip(zip_bytes: bytes, dest_dir: Path, max_bytes: int) -> list[Path]:
    """Validate and safely extract a ZIP archive into dest_dir.

    Enforces:
    - Upload size limit (`max_bytes`)
    - Total uncompressed size limit (`max_bytes * 4` to guard against zip bombs)
    - Path-traversal protection (`Path.resolve()` must remain inside `dest_dir.resolve()`)
    """
    if len(zip_bytes) > max_bytes:
        raise UnsafeZipError(f"ZIP archive exceeds maximum upload limit ({max_bytes} bytes).")

    dest_dir.mkdir(parents=True, exist_ok=True)
    resolved_dest = dest_dir.resolve()
    extracted_paths: list[Path] = []
    total_uncompressed = 0
    max_uncompressed = max_bytes * 4

    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise UnsafeZipError("Uploaded file is not a valid ZIP archive.") from exc

    with zf:
        for info in zf.infolist():
            if info.is_dir():
                continue

            total_uncompressed += info.file_size
            if total_uncompressed > max_uncompressed:
                raise UnsafeZipError("Uncompressed ZIP contents exceed safety limit.")

            target_path = (resolved_dest / info.filename).resolve()
            if not target_path.is_relative_to(resolved_dest):
                raise UnsafeZipError(f"Blocked path-traversal entry in ZIP: {info.filename}")

            target_path.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, target_path.open("wb") as dst:
                dst.write(src.read())
            extracted_paths.append(target_path)

    return extracted_paths
