from pathlib import Path
from urllib.parse import urlparse


def validate_github_https_url(url: str) -> str:
    """Validate that the submitted URL is a public HTTPS GitHub repository URL."""
    parsed = urlparse(url.strip())
    if parsed.scheme != "https" or parsed.netloc.lower() != "github.com":
        raise ValueError("Only public https://github.com/<owner>/<repo> URLs are supported.")
    parts = [p for p in parsed.path.split("/") if p]
    if len(parts) < 2:
        raise ValueError("GitHub URL must include owner and repository name.")
    return url.strip()


def clone_github_repo(url: str, dest_dir: Path, branch: str | None = None) -> dict[str, str]:
    """Clone a public GitHub repository and return metadata.

    TODO (Member 2): Implement `git clone --depth 1` via subprocess with timeout,
    capture the resolved commit SHA (`git rev-parse HEAD`), and return it.
    """
    validated_url = validate_github_https_url(url)
    dest_dir.mkdir(parents=True, exist_ok=True)
    return {
        "source": validated_url,
        "branch_or_commit": branch or "main (stub-commit)",
        "local_path": str(dest_dir),
    }
