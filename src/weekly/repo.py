"""Saves files in the repository, or undoes changes that must not be saved."""
from __future__ import annotations

import logging
import subprocess
import time

logger = logging.getLogger(__name__)

AS_BOT = ("-c", "user.name=memory-cycle-brief-bot", "-c", "user.email=bot@memory-cycle-brief")
DATA = ("state", "data")            # everything the report steps may change
PAUSES = (10, 30, 90)               # seconds before a refused push is repeated


def git(*command: str) -> str:
    done = subprocess.run(["git", *AS_BOT, *command], capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(f"git {command[0]}: {done.stderr.strip()[-300:]}")
    return done.stdout.strip()


def commit(paths: tuple[str, ...], message: str) -> None:
    """Nothing happens if nothing has changed there."""
    present = [p for p in paths if git("ls-files", "--", p) or git("status", "--porcelain", "--", p)]
    if present:
        git("add", "-A", "--", *present)
    if git("diff", "--cached", "--name-only"):
        git("commit", "-q", "-m", message)


def push(paths: tuple[str, ...], message: str) -> None:
    """Raises if the server does not have the files in the end."""
    commit(paths, message)
    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    for pause in (*PAUSES, None):
        try:
            git("pull", "-q", "--rebase", "origin", branch)
            git("push", "-q", "origin", f"HEAD:{branch}")
            return
        except RuntimeError as error:
            logger.warning(f"not saved yet: {error}")
            subprocess.run(["git", "rebase", "--abort"], capture_output=True)
            if pause is None:
                raise
            time.sleep(pause)


def drop(keep: tuple[str, ...] = ()) -> None:
    """Undoes every change to the saved data that is not committed, except in `keep`."""
    if keep:
        commit(keep, "Weekly report: prices and documents read")
    git("checkout", "-q", "HEAD", "--", *DATA)
    git("clean", "-fdq", "--", *DATA)
