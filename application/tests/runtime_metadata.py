"""Record local source provenance, including source ZIPs without Git metadata."""
import hashlib
from pathlib import Path
import subprocess


def source_metadata(harness):
    root = Path(__file__).resolve().parents[1]
    commit = None
    dirty = None
    if (root / ".git").exists():
        try:
            commit = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"],
                                             text=True, stderr=subprocess.DEVNULL).strip()
            dirty = bool(subprocess.check_output(["git", "-C", str(root), "status", "--porcelain", "--untracked-files=no"],
                                                stderr=subprocess.DEVNULL).strip())
        except (OSError, subprocess.CalledProcessError):
            pass
    files = ("api.py", "ai_routes.py", "modeling.py", "documents.py", "ocr.py", "ocr_reviews.py", "store.py", "manage.py",
             "clause_links.py", "evidence.py", "ml.py", "deadlines.py", "calendar_export.py", "security.py",
             "sqlite_snapshot.py")
    return {"source_commit": commit, "source_worktree_dirty": dirty,
            "runtime_files_sha256": {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in files},
            "harness_sha256": hashlib.sha256(Path(harness).read_bytes()).hexdigest()}
