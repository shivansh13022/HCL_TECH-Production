import base64
import json
from contextlib import suppress
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from app.core.config import get_settings

_MIME_TYPES: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
}

_VISION_PROMPT = (
    "Describe this technical diagram or UI screenshot for a software engineering assistant. "
    "Return ONLY a JSON object with keys: caption (string), components (array of objects with "
    "name, type, description), arrows (array of objects with from, to, label), ocr_text (string). "
    "Identify visible components, boxes, nodes, labels and arrows/relationships precisely. "
    "Do not guess text that is not visible."
)


@dataclass
class ImageDescription:
    file_path: str
    caption: str
    components: list[dict] = field(default_factory=list)
    arrows: list[dict] = field(default_factory=list)
    ocr_text: str = ""
    source: str = "fallback"


def parse_image_file(path: Path, repo_root: Path, **kwargs) -> dict:
    """Describe a visual artefact with a VLM and return structured, searchable metadata."""
    rel_path = path.relative_to(repo_root).as_posix()
    description = describe_image(path, rel_path, **kwargs)
    return {
        "file_path": rel_path,
        "modality": "image",
        "caption": description.caption,
        "components": description.components,
        "arrows": description.arrows,
        "ocr_text": description.ocr_text,
        "source": description.source,
        "chunks": image_to_chunks(description),
    }


def describe_image(
    path: Path,
    rel_path: str,
    *,
    client: httpx.Client | None = None,
    model: str | None = None,
    base_url: str | None = None,
    timeout: float | None = None,
) -> ImageDescription:
    settings = get_settings()
    mime = _MIME_TYPES.get(path.suffix.lower(), "image/png")
    if not settings.vision_enabled:
        return _fallback_description(path, rel_path)

    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    image_url = f"data:{mime};base64,{encoded}"
    payload = {
        "model": model or settings.vision_model,
        "prompt": _VISION_PROMPT,
        "images": [image_url],
        "stream": False,
        "format": "json",
        "options": {"temperature": 0},
    }
    endpoint = f"{(base_url or settings.ollama_base_url).rstrip('/')}/api/generate"
    try:
        if client is not None:
            response = client.post(endpoint, json=payload)
        else:
            with httpx.Client(timeout=timeout or settings.ollama_request_timeout) as http:
                response = http.post(endpoint, json=payload)
        response.raise_for_status()
        parsed = _extract_json(response.json().get("response", ""))
        if not parsed:
            return _fallback_description(path, rel_path)
        return ImageDescription(
            file_path=rel_path,
            caption=str(parsed.get("caption") or f"Visual artefact: {rel_path}"),
            components=_normalize_list(parsed.get("components"), "name", "description"),
            arrows=_normalize_list(parsed.get("arrows"), "from", "label"),
            ocr_text=str(parsed.get("ocr_text") or ""),
            source="vlm",
        )
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return _fallback_description(path, rel_path)


def _fallback_description(path: Path, rel_path: str) -> ImageDescription:
    ocr_text = ""
    with suppress(Exception):
        import pytesseract
        from PIL import Image

        ocr_text = pytesseract.image_to_string(Image.open(path))
    return ImageDescription(
        file_path=rel_path,
        caption=f"Visual artefact: {rel_path} (vision model unavailable; OCR text only)",
        ocr_text=ocr_text,
    )


def image_to_chunks(description: ImageDescription) -> list[dict]:
    """Convert a structured image description into image-modality search chunks."""
    common = {
        "file_path": description.file_path,
        "start_line": 1,
        "end_line": 1,
        "modality": "image",
        "caption": description.caption,
        "ocr_text": description.ocr_text,
        "vision_source": description.source,
    }
    lines = [f"Visual artefact: {description.file_path}", f"Caption: {description.caption}"]
    if description.ocr_text:
        lines.append(f"Visible text: {description.ocr_text}")
    components_text = ", ".join(
        f"{item.get('name', '')} ({item.get('type', 'component')}): {item.get('description', '')}"
        for item in description.components
    )
    arrows_text = ", ".join(
        f"{item.get('from', '')} -> {item.get('to', '')}: {item.get('label', '')}"
        for item in description.arrows
    )
    if components_text:
        lines.append(f"Components: {components_text}")
    if arrows_text:
        lines.append(f"Relationships: {arrows_text}")

    chunks: list[dict] = [
        {
            **common,
            "kind": "image_summary",
            "text": "\n".join(lines),
            "components": description.components,
            "arrows": description.arrows,
        }
    ]
    for component in description.components:
        name = component.get("name", "component")
        chunks.append(
            {
                **common,
                "kind": "image_component",
                "text": f"{name}: {component.get('description', '')}",
                "component": component,
            }
        )
    for arrow in description.arrows:
        source = arrow.get("from", "")
        target = arrow.get("to", "")
        chunks.append(
            {
                **common,
                "kind": "image_arrow",
                "text": f"{source} -> {target}: {arrow.get('label', '')}",
                "arrow": arrow,
            }
        )
    return chunks


def _extract_json(raw: str) -> dict | None:
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.lstrip().startswith("json"):
            text = text.lstrip()[4:]
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        parsed = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _normalize_list(value: object, first_key: str, second_key: str) -> list[dict]:
    if not isinstance(value, list):
        return []
    normalized: list[dict] = []
    for item in value:
        if isinstance(item, str):
            normalized.append({first_key: item, second_key: item})
        elif isinstance(item, dict):
            normalized.append({key: str(val) for key, val in item.items()})
    return normalized
