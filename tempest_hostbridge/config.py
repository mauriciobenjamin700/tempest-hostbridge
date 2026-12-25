"""The knobs the host bridge reads, as a plain frozen value object.

It reads no environment variable: the caller builds it from whatever its
project uses for settings (``tempest-fastapi-sdk`` ships a
``HostBridgeSettings`` mixin that maps ``HOST_*`` onto these fields), so the
bridge is constructible in a test, a script or a CLI as is.

``allowed_base_paths`` has **no permissive default**. An empty tuple denies
every path, which is the safe direction to fail: a bridge that can run
PowerShell should not also be able to read anything on the disk because
nobody remembered to configure it.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass, field

DEFAULT_MAX_FILE_READ_BYTES: int = 10 * 1024 * 1024
"""Ceiling for a single text or PDF read, in bytes.

Ported from the `windows-bridge-api` service this package replaced. It is a
text reader: 10 MiB of text is already far past what a caller can use, and
the cap is what keeps one request from pinning the process's memory.
"""

DEFAULT_COMMAND_TIMEOUT: int = 30
"""Seconds a host command may run before it is killed."""


def _check_base_paths(paths: Iterable[object]) -> None:
    """Refuse a list of bases that would confine to something nobody wrote.

    Two values pass the eye and open the disk. A plain string iterates letter
    by letter, so ``"/srv/files"`` — or ``("/srv/files")``, without the comma —
    would allow ``/``. An empty entry, which is what splitting an empty
    environment variable yields, resolves to the current directory.

    Args:
        paths (Iterable[object]): The configured bases. Empty is fine: it
            denies every path.

    Raises:
        TypeError: When ``paths`` is one string instead of a collection, or an
            entry is not a path.
        ValueError: When an entry is empty or only spaces.
    """
    if isinstance(paths, str | bytes):
        raise TypeError(
            "allowed_base_paths takes a tuple of directories, not one string: "
            "write ('/srv/files',), with the comma."
        )
    for entry in paths:
        if not isinstance(entry, str | os.PathLike):
            raise TypeError(
                "allowed_base_paths takes directories, got "
                f"{type(entry).__name__} in it."
            )
        if not str(entry).strip():
            raise ValueError(
                "allowed_base_paths has an empty entry, which would allow the "
                "current directory. Leave the tuple empty to deny every path."
            )


@dataclass(frozen=True, slots=True)
class HostBridgeConfig:
    """Configuration for a :class:`~tempest_hostbridge.HostBridge`.

    Attributes:
        allowed_base_paths (tuple[str, ...]): Directories the file surface may
            touch. A resolved path outside every one of them is refused. Empty
            (the default) denies everything. One string instead of a tuple,
            and an empty entry, are refused: both would allow more than they
            name.
        powershell_binary (str): Executable used for PowerShell commands.
            ``"powershell.exe"`` from WSL; ``"pwsh"`` on a non-Windows host
            that has PowerShell Core.
        cmd_binary (str): Executable used for ``cmd`` commands.
        default_command_timeout (int): Seconds a command may run when the
            caller does not pass its own timeout. At least 1; no ceiling.
        max_file_read_bytes (int): Ceiling for a single read. At least 1.
    """

    allowed_base_paths: tuple[str, ...] = field(default_factory=tuple)
    powershell_binary: str = "powershell.exe"
    cmd_binary: str = "cmd.exe"
    default_command_timeout: int = DEFAULT_COMMAND_TIMEOUT
    max_file_read_bytes: int = DEFAULT_MAX_FILE_READ_BYTES

    def __post_init__(self) -> None:
        """Refuse a configuration that would confine less than it seems to.

        Raises:
            TypeError: When ``allowed_base_paths`` is one string, or has an
                entry that is not a path.
            ValueError: When it has an empty entry, or when the timeout or
                the read ceiling is below 1.
        """
        _check_base_paths(self.allowed_base_paths)
        if self.default_command_timeout < 1:
            raise ValueError("default_command_timeout must be at least 1 second.")
        if self.max_file_read_bytes < 1:
            raise ValueError("max_file_read_bytes must be at least 1.")


__all__: list[str] = [
    "DEFAULT_COMMAND_TIMEOUT",
    "DEFAULT_MAX_FILE_READ_BYTES",
    "HostBridgeConfig",
]
