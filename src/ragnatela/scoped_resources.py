"""Handle-owned resources for cooperating RAGNATELA entry points."""

from __future__ import annotations

import os
import stat
from contextlib import ExitStack, contextmanager
from functools import wraps
from typing import TYPE_CHECKING, TypeVar
from wsgiref.simple_server import WSGIServer

from ragnatela.sqlite_authority import require_local_volume

if os.name == "nt":
    import msvcrt
    from socket import SO_EXCLUSIVEADDRUSE, SOL_SOCKET
else:
    import fcntl

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator
    from pathlib import Path

_Result = TypeVar("_Result")


class ResourceUnavailable(PermissionError):
    """An exclusive resource could not be held."""


def retain_resource_guards(function: Callable[..., _Result]) -> Callable[..., _Result]:
    """Retain reservations registered by a runner through its final evidence write."""

    @wraps(function)
    def invoke(*args: object, **kwargs: object) -> _Result:
        with ExitStack() as reservations:
            return function(*args, resource_scope=reservations, **kwargs)

    return invoke


@contextmanager
def reserve_evidence_root(root: Path) -> Iterator[None]:
    """Hold the stable sibling file's OS lock without deleting its name on release."""
    resolved = root.resolve()
    require_local_volume(resolved)
    guard = resolved.with_name(f".{resolved.name}.ragnatela-reservation")
    guard.parent.mkdir(parents=True, exist_ok=True)
    if guard.is_symlink():
        raise ResourceUnavailable("evidence reservation is a symbolic link")
    options = os.O_CREAT | os.O_RDWR | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(guard, options, 0o600)
    except OSError as exc:
        raise ResourceUnavailable("cannot open evidence reservation") from exc
    try:
        identity = os.fstat(descriptor)
        if (
            not stat.S_ISREG(identity.st_mode)
            or identity.st_nlink != 1
            or not os.path.samestat(identity, guard.lstat())
        ):
            raise ResourceUnavailable("unsafe evidence reservation identity")
        try:
            if os.name == "nt":
                msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
            else:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ResourceUnavailable("evidence reservation could not be acquired") from exc
        yield
    finally:
        os.close(descriptor)


class ExclusiveWSGIServer(WSGIServer):
    """Acquire the actual listening socket exclusively before use."""

    allow_reuse_address = False
    allow_reuse_port = False

    def server_bind(self) -> None:
        if os.name == "nt":
            self.socket.setsockopt(SOL_SOCKET, SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()
