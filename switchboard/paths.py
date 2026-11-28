"""Private data directory for Switchboard (~/.switchboard, or $SWITCHBOARD_HOME)."""
import hashlib
import json
import os
import re
from pathlib import Path


def home() -> Path:
    p = Path(os.environ.get("SWITCHBOARD_HOME") or Path.home() / ".switchboard")
    p.mkdir(mode=0o700, parents=True, exist_ok=True)
    p.chmod(0o700)
    return p


def enforce_mode() -> str:
    """settings.json "enforce": off, skills (default) or primary. Never raises."""
    try:
        v = json.loads((home() / "settings.json").read_text()).get("enforce")
    except (OSError, ValueError, AttributeError):
        return "skills"
    return v if v in ("off", "skills", "primary") else "skills"


def session_state(session_id) -> Path:
    """Per-session hook state file; the session id never picks a path."""
    sid = str(session_id)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", sid):
        sid = hashlib.sha256(sid.encode()).hexdigest()[:32]
    return home() / "state" / f"{sid}.json"


def _open_private(path: Path, flags: int) -> int:
    """Open with mode 0600, never through a symlink: O_NOFOLLOW where the platform has it, otherwise refuse a
    path that is a symlink. An existing file is set back to 0600 too (the create mode only applies to new files)."""
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    if not nofollow and path.is_symlink():
        raise OSError(f"refusing to write through a symlink: {path.name}")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | flags | nofollow, 0o600)
    if hasattr(os, "fchmod"):
        os.fchmod(fd, 0o600)
    return fd


def append_private(path: Path, text: str) -> None:
    """Append to a private (0600) file, creating it if needed; never through a symlink."""
    with os.fdopen(_open_private(path, os.O_APPEND), "a", encoding="utf-8") as f:
        f.write(text)


def write_private(path: Path, text: str) -> None:
    # create with 0600 from the start so the content is never world-readable; never write through a symlink
    with os.fdopen(_open_private(path, os.O_TRUNC), "w", encoding="utf-8") as f:
        f.write(text)
    path.chmod(0o600)
