import os
import shutil
import subprocess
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
    """Clone a public GitHub repository with --depth 1 and return resolved metadata."""
    validated_url = validate_github_https_url(url)
    if dest_dir.exists() and any(dest_dir.iterdir()):
        shutil.rmtree(dest_dir, ignore_errors=True)
    dest_dir.parent.mkdir(parents=True, exist_ok=True)

    cmd = ["git", "clone", "--depth", "1", "--single-branch"]
    if branch and branch.strip():
        cmd.extend(["-b", branch.strip()])
    cmd.extend([validated_url, str(dest_dir)])

    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120,
            env=env,
        )
    except subprocess.TimeoutExpired as exc:
        shutil.rmtree(dest_dir, ignore_errors=True)
        raise ValueError("Timed out cloning GitHub repository after 120s.") from exc
    except OSError as exc:
        raise ValueError(f"Failed to invoke git: {exc}") from exc

    if proc.returncode != 0:
        shutil.rmtree(dest_dir, ignore_errors=True)
        stderr = (proc.stderr or proc.stdout or "Unknown git clone error").strip()
        first_line = stderr.splitlines()[-1] if stderr else "Unknown git clone error"
        raise ValueError(f"Failed to clone repository: {first_line[:240]}")

    resolved_branch = branch.strip() if branch and branch.strip() else "HEAD"
    commit_sha = ""
    try:
        branch_proc = subprocess.run(
            ["git", "-C", str(dest_dir), "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
            env=env,
        )
        if branch_proc.returncode == 0 and branch_proc.stdout.strip():
            resolved_branch = branch_proc.stdout.strip()
        sha_proc = subprocess.run(
            ["git", "-C", str(dest_dir), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
            env=env,
        )
        if sha_proc.returncode == 0 and sha_proc.stdout.strip():
            commit_sha = sha_proc.stdout.strip()
    except (subprocess.TimeoutExpired, OSError):
        pass

    branch_or_commit = f"{resolved_branch}@{commit_sha}" if commit_sha else resolved_branch
    return {
        "source": validated_url,
        "branch_or_commit": branch_or_commit,
        "local_path": str(dest_dir),
    }
