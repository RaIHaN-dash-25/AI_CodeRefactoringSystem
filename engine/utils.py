from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any, Dict
import re
import subprocess
from urllib.parse import urlparse


TEXT_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx", ".java", ".kt", ".scala", ".go", ".rb", ".php", ".cs",
    ".json", ".yaml", ".yml", ".xml", ".md", ".txt", ".ini", ".toml", ".cfg", ".gradle"
}

SKIP_DIRS = {
    ".git", ".idea", ".vscode", "node_modules", "dist", "build", "coverage", "venv", ".venv",
    "__pycache__", ".pytest_cache", "target", "out", "bin", "obj"
}


def ensure_clean_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def safe_read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="latin-1", errors="ignore")
    except Exception:
        return ""


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def copy_repo(src: Path, dst: Path) -> None:
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)


def find_single_repo_in_target(target_dir: Path) -> Path:
    entries = [p for p in target_dir.iterdir() if p.name not in SKIP_DIRS]
    dirs = [p for p in entries if p.is_dir()]
    if len(dirs) == 1:
        return dirs[0]
    if len(dirs) > 1:
        return target_dir
    raise FileNotFoundError("No project folder found inside main/target")


def load_json_if_exists(path: Path) -> Dict[str, Any]:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}

def derive_repo_name_from_url(repo_url: str) -> str:
    """
    Supports:
    - https://github.com/user/repo.git
    - https://github.com/user/repo
    - git@github.com:user/repo.git
    """
    candidate = repo_url.rstrip("/")

    if candidate.endswith(".git"):
        candidate = candidate[:-4]

    if "@" in candidate and ":" in candidate and not candidate.startswith("http"):
        # git@github.com:user/repo
        candidate = candidate.split(":", 1)[1]

    if candidate.startswith("http://") or candidate.startswith("https://"):
        parsed = urlparse(candidate)
        candidate = parsed.path.strip("/")

    repo_name = candidate.split("/")[-1].strip()
    if not repo_name:
        raise ValueError(f"Could not derive repository name from URL: {repo_url}")

    # Keep folder name Windows-safe and shell-safe
    repo_name = re.sub(r"[^A-Za-z0-9._-]+", "_", repo_name)
    return repo_name


def clone_repo_into_target(repo_url: str, target_dir: Path, branch: str | None = None) -> Path:
    """
    Clone a Git repository into main/target/<repo_name>.
    Returns the cloned repo path.
    """
    ensure_clean_dir(target_dir)

    repo_name = derive_repo_name_from_url(repo_url)
    destination = target_dir / repo_name

    cmd = ["git", "clone", "--depth", "1"]
    if branch:
        cmd.extend(["--branch", branch])
    cmd.extend([repo_url, str(destination)])

    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True)
    except FileNotFoundError as exc:
        raise RuntimeError(
            "Git is not installed or not available in PATH. Install Git and try again."
        ) from exc
    except subprocess.CalledProcessError as exc:
        stderr = (exc.stderr or "").strip()
        stdout = (exc.stdout or "").strip()
        details = stderr or stdout or "Unknown git clone error"
        raise RuntimeError(f"Failed to clone repository: {details}") from exc

    return destination