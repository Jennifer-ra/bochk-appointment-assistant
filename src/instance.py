"""One browser owner per data directory. The OS releases the lock on exit."""

import os
from contextlib import contextmanager


@contextmanager
def instance_lock(directory):
    """Keep another local server from clearing a pending submission during dispatch."""
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "assistant.lock").open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError(
                "无法锁定数据目录，请检查助手是否已启动及目录权限。"
            ) from exc
        yield
