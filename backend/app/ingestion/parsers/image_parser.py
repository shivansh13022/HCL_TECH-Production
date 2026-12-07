from pathlib import Path


def parse_image_file(path: Path, repo_root: Path) -> dict:
    """Extract OCR text and vision-language description from diagrams or UI screenshots.

    TODO (Member 2): Connect Vision LLM / OCR so architecture diagrams and ERDs are searchable.
    """
    rel_path = path.relative_to(repo_root).as_posix()
    return {
        "file_path": rel_path,
        "modality": "image",
        "caption": f"Visual artefact placeholder for {rel_path}",
        "ocr_text": "",
    }
