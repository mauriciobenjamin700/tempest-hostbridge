"""Control the machine a process runs on — power, files, PDFs, commands.

Built for the shape a local assistant actually has: a Python process inside
WSL that needs to reach the Windows host it runs under. It shells out to
``powershell.exe`` and reads the disk through the ``/mnt`` drive mounts. On
Windows itself only the commands, the power actions and the picker work: a
path with a drive letter needs ``wslpath``, which exists only under WSL.

    from tempest_hostbridge import HostBridge, HostBridgeConfig

    bridge = HostBridge(
        HostBridgeConfig(allowed_base_paths=("/mnt/c/Users/me/Documents",)),
    )
    info = await bridge.host_info()
    text = await bridge.read_text("C:/Users/me/Documents/notes.txt")

!!! danger "This is a shell on that machine"

    Whoever reaches these methods can run arbitrary commands as the host
    user — under WSL, the Windows account of the session, whatever Linux
    account runs this process — and power the machine off.
    ``allowed_base_paths`` starts **empty**, denying every path until it is
    configured, and it confines the **file**
    methods only: :meth:`HostBridge.run_command` reads and writes whatever
    the host user can. This package authenticates nobody: who may call the
    bridge, and which actions a person confirms first, is the caller's
    decision.

**On a host with neither PowerShell nor ``wslpath``** — a plain Linux box, a
container — the calls that need them raise :class:`HostUnavailableError`
rather than a generic failure, so a caller can degrade instead of reporting
that the action failed.

**From inside a container**, the host is another machine: run the agent on
the host (``tempest hostbridge serve``, from ``tempest-fastapi-sdk``) and hold
a :class:`RemoteHostBridge` in the service — same methods, same schemas, same
exceptions. Code typed against :class:`HostBridgeProtocol` accepts both.

The FastAPI router, the agent app and the settings factory stay in
``tempest-fastapi-sdk``: this package never imports a web framework. Reading
PDFs needs ``[pdf-read]``, and reading them with layout and tables needs
``[pdf-layout]``.

Names load on first access (PEP 562) through :func:`__getattr__`, so
``import tempest_hostbridge`` imports none of the submodules it re-exports.
Type checkers read the names from the ``TYPE_CHECKING`` block.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from tempest_common.lazy import load_lazy_attribute

if TYPE_CHECKING:
    from tempest_hostbridge.bridge import MSG_FILE_DELETED as MSG_FILE_DELETED
    from tempest_hostbridge.bridge import MSG_FILE_WRITTEN as MSG_FILE_WRITTEN
    from tempest_hostbridge.bridge import MSG_LOCK_TRIGGERED as MSG_LOCK_TRIGGERED
    from tempest_hostbridge.bridge import MSG_LOGOFF_TRIGGERED as MSG_LOGOFF_TRIGGERED
    from tempest_hostbridge.bridge import MSG_RESTART_SCHEDULED as MSG_RESTART_SCHEDULED
    from tempest_hostbridge.bridge import MSG_SHUTDOWN_ABORTED as MSG_SHUTDOWN_ABORTED
    from tempest_hostbridge.bridge import (
        MSG_SHUTDOWN_SCHEDULED as MSG_SHUTDOWN_SCHEDULED,
    )
    from tempest_hostbridge.bridge import HostBridge as HostBridge
    from tempest_hostbridge.config import (
        DEFAULT_COMMAND_TIMEOUT as DEFAULT_COMMAND_TIMEOUT,
    )
    from tempest_hostbridge.config import (
        DEFAULT_MAX_FILE_READ_BYTES as DEFAULT_MAX_FILE_READ_BYTES,
    )
    from tempest_hostbridge.config import HostBridgeConfig as HostBridgeConfig
    from tempest_hostbridge.exceptions import HostBridgeError as HostBridgeError
    from tempest_hostbridge.exceptions import (
        HostBridgeRemoteError as HostBridgeRemoteError,
    )
    from tempest_hostbridge.exceptions import (
        HostBridgeUnauthorizedError as HostBridgeUnauthorizedError,
    )
    from tempest_hostbridge.exceptions import HostCommandError as HostCommandError
    from tempest_hostbridge.exceptions import (
        HostCommandTimeoutError as HostCommandTimeoutError,
    )
    from tempest_hostbridge.exceptions import HostFileDecodeError as HostFileDecodeError
    from tempest_hostbridge.exceptions import (
        HostFileNotFoundError as HostFileNotFoundError,
    )
    from tempest_hostbridge.exceptions import (
        HostFileTooLargeError as HostFileTooLargeError,
    )
    from tempest_hostbridge.exceptions import (
        HostUnavailableError as HostUnavailableError,
    )
    from tempest_hostbridge.exceptions import (
        InvalidHostPathError as InvalidHostPathError,
    )
    from tempest_hostbridge.paths import ensure_path_allowed as ensure_path_allowed
    from tempest_hostbridge.paths import to_windows_path as to_windows_path
    from tempest_hostbridge.paths import to_wsl_path as to_wsl_path
    from tempest_hostbridge.protocol import HostBridgeProtocol as HostBridgeProtocol
    from tempest_hostbridge.remote import (
        DEFAULT_REMOTE_CONNECT_TIMEOUT as DEFAULT_REMOTE_CONNECT_TIMEOUT,
    )
    from tempest_hostbridge.remote import (
        DEFAULT_REMOTE_REQUEST_TIMEOUT as DEFAULT_REMOTE_REQUEST_TIMEOUT,
    )
    from tempest_hostbridge.remote import (
        DEFAULT_REMOTE_TIMEOUT_MARGIN as DEFAULT_REMOTE_TIMEOUT_MARGIN,
    )
    from tempest_hostbridge.remote import RemoteHostBridge as RemoteHostBridge
    from tempest_hostbridge.schemas import CommandResultSchema as CommandResultSchema
    from tempest_hostbridge.schemas import CommandSchema as CommandSchema
    from tempest_hostbridge.schemas import (
        DirectoryListingSchema as DirectoryListingSchema,
    )
    from tempest_hostbridge.schemas import FileContentSchema as FileContentSchema
    from tempest_hostbridge.schemas import FileDeleteSchema as FileDeleteSchema
    from tempest_hostbridge.schemas import FileInfoSchema as FileInfoSchema
    from tempest_hostbridge.schemas import FilePickResultSchema as FilePickResultSchema
    from tempest_hostbridge.schemas import FilePickSchema as FilePickSchema
    from tempest_hostbridge.schemas import FileWriteSchema as FileWriteSchema
    from tempest_hostbridge.schemas import HostInfoSchema as HostInfoSchema
    from tempest_hostbridge.schemas import HostMessageSchema as HostMessageSchema
    from tempest_hostbridge.schemas import HostPdfSchema as HostPdfSchema
    from tempest_hostbridge.schemas import PowerActionSchema as PowerActionSchema
    from tempest_hostbridge.shell import CommandResult as CommandResult
    from tempest_hostbridge.shell import ps_single_quote as ps_single_quote
    from tempest_hostbridge.shell import run_cmd as run_cmd
    from tempest_hostbridge.shell import run_powershell as run_powershell
    from tempest_hostbridge.shell import run_subprocess as run_subprocess

__version__: str = "0.1.0"

_LAZY_ATTRIBUTES: dict[str, str] = {
    "CommandResult": "tempest_hostbridge.shell",
    "CommandResultSchema": "tempest_hostbridge.schemas",
    "CommandSchema": "tempest_hostbridge.schemas",
    "DEFAULT_COMMAND_TIMEOUT": "tempest_hostbridge.config",
    "DEFAULT_MAX_FILE_READ_BYTES": "tempest_hostbridge.config",
    "DEFAULT_REMOTE_CONNECT_TIMEOUT": "tempest_hostbridge.remote",
    "DEFAULT_REMOTE_REQUEST_TIMEOUT": "tempest_hostbridge.remote",
    "DEFAULT_REMOTE_TIMEOUT_MARGIN": "tempest_hostbridge.remote",
    "DirectoryListingSchema": "tempest_hostbridge.schemas",
    "FileContentSchema": "tempest_hostbridge.schemas",
    "FileDeleteSchema": "tempest_hostbridge.schemas",
    "FileInfoSchema": "tempest_hostbridge.schemas",
    "FilePickResultSchema": "tempest_hostbridge.schemas",
    "FilePickSchema": "tempest_hostbridge.schemas",
    "FileWriteSchema": "tempest_hostbridge.schemas",
    "HostBridge": "tempest_hostbridge.bridge",
    "HostBridgeConfig": "tempest_hostbridge.config",
    "HostBridgeError": "tempest_hostbridge.exceptions",
    "HostBridgeProtocol": "tempest_hostbridge.protocol",
    "HostBridgeRemoteError": "tempest_hostbridge.exceptions",
    "HostBridgeUnauthorizedError": "tempest_hostbridge.exceptions",
    "HostCommandError": "tempest_hostbridge.exceptions",
    "HostCommandTimeoutError": "tempest_hostbridge.exceptions",
    "HostFileDecodeError": "tempest_hostbridge.exceptions",
    "HostFileNotFoundError": "tempest_hostbridge.exceptions",
    "HostFileTooLargeError": "tempest_hostbridge.exceptions",
    "HostInfoSchema": "tempest_hostbridge.schemas",
    "HostMessageSchema": "tempest_hostbridge.schemas",
    "HostPdfSchema": "tempest_hostbridge.schemas",
    "HostUnavailableError": "tempest_hostbridge.exceptions",
    "InvalidHostPathError": "tempest_hostbridge.exceptions",
    "MSG_FILE_DELETED": "tempest_hostbridge.bridge",
    "MSG_FILE_WRITTEN": "tempest_hostbridge.bridge",
    "MSG_LOCK_TRIGGERED": "tempest_hostbridge.bridge",
    "MSG_LOGOFF_TRIGGERED": "tempest_hostbridge.bridge",
    "MSG_RESTART_SCHEDULED": "tempest_hostbridge.bridge",
    "MSG_SHUTDOWN_ABORTED": "tempest_hostbridge.bridge",
    "MSG_SHUTDOWN_SCHEDULED": "tempest_hostbridge.bridge",
    "PowerActionSchema": "tempest_hostbridge.schemas",
    "RemoteHostBridge": "tempest_hostbridge.remote",
    "ensure_path_allowed": "tempest_hostbridge.paths",
    "ps_single_quote": "tempest_hostbridge.shell",
    "run_cmd": "tempest_hostbridge.shell",
    "run_powershell": "tempest_hostbridge.shell",
    "run_subprocess": "tempest_hostbridge.shell",
    "to_windows_path": "tempest_hostbridge.paths",
    "to_wsl_path": "tempest_hostbridge.paths",
}
"""Exported name -> the module that defines it."""


def __getattr__(name: str) -> object:
    """Load ``name`` from the submodule that defines it, on first access.

    Args:
        name (str): The attribute being looked up.

    Returns:
        object: The exported object, or the submodule ``name`` names.

    Raises:
        AttributeError: When ``name`` is neither exported nor a submodule.
    """
    return load_lazy_attribute(__name__, name, _LAZY_ATTRIBUTES, globals())


def __dir__() -> list[str]:
    """List the exported names, for ``dir()`` and completion.

    Returns:
        list[str]: ``__all__``, sorted.
    """
    return sorted(__all__)


__all__: list[str] = [
    "DEFAULT_COMMAND_TIMEOUT",
    "DEFAULT_MAX_FILE_READ_BYTES",
    "DEFAULT_REMOTE_CONNECT_TIMEOUT",
    "DEFAULT_REMOTE_REQUEST_TIMEOUT",
    "DEFAULT_REMOTE_TIMEOUT_MARGIN",
    "MSG_FILE_DELETED",
    "MSG_FILE_WRITTEN",
    "MSG_LOCK_TRIGGERED",
    "MSG_LOGOFF_TRIGGERED",
    "MSG_RESTART_SCHEDULED",
    "MSG_SHUTDOWN_ABORTED",
    "MSG_SHUTDOWN_SCHEDULED",
    "CommandResult",
    "CommandResultSchema",
    "CommandSchema",
    "DirectoryListingSchema",
    "FileContentSchema",
    "FileDeleteSchema",
    "FileInfoSchema",
    "FilePickResultSchema",
    "FilePickSchema",
    "FileWriteSchema",
    "HostBridge",
    "HostBridgeConfig",
    "HostBridgeError",
    "HostBridgeProtocol",
    "HostBridgeRemoteError",
    "HostBridgeUnauthorizedError",
    "HostCommandError",
    "HostCommandTimeoutError",
    "HostFileDecodeError",
    "HostFileNotFoundError",
    "HostFileTooLargeError",
    "HostInfoSchema",
    "HostMessageSchema",
    "HostPdfSchema",
    "HostUnavailableError",
    "InvalidHostPathError",
    "PowerActionSchema",
    "RemoteHostBridge",
    "__version__",
    "ensure_path_allowed",
    "ps_single_quote",
    "run_cmd",
    "run_powershell",
    "run_subprocess",
    "to_windows_path",
    "to_wsl_path",
]
