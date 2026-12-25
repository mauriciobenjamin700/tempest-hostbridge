"""Run a process on the host and capture what it said.

Every process in this package, ``wslpath`` included, funnels through
:func:`run_subprocess`, which means three properties hold everywhere and not
per call site: the argument list is passed to ``execve`` without a shell in
between, the process this module started is killed when it outlives its timeout
or when the call is cancelled, and a missing executable is reported as
:class:`HostUnavailableError` rather than as a command that failed.

Output is decoded as UTF-8. A Windows program writes in the console's code
page unless told otherwise, so an accent comes back as U+FFFD: start a
PowerShell command with
``[Console]::OutputEncoding = [Text.Encoding]::UTF8;`` to keep it.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from dataclasses import dataclass
from typing import Final

from tempest_hostbridge.config import HostBridgeConfig
from tempest_hostbridge.exceptions import (
    HostCommandError,
    HostCommandTimeoutError,
    HostUnavailableError,
    make_host_error,
)

_KILL_WAIT_SECONDS: Final[float] = 2.0
"""Seconds a killed process is waited for before the call ends.

``Process.wait`` resolves once the pipes close, not when the process dies, and
a child the command left in the background holds them open for as long as it
lives. Unbounded, that wait would replace the caller's timeout.
"""


@dataclass(frozen=True, slots=True)
class CommandResult:
    """What a finished subprocess produced.

    Attributes:
        return_code (int): The process's exit status, or ``-1`` when it ended
            without one.
        stdout (str): Standard output, decoded with ``errors="replace"``.
        stderr (str): Standard error, decoded the same way.
        duration_seconds (float): Wall-clock time the process ran.
    """

    return_code: int
    stdout: str
    stderr: str
    duration_seconds: float


async def _kill(process: asyncio.subprocess.Process) -> None:
    """Kill a process and give the event loop a moment to reap it.

    Args:
        process (asyncio.subprocess.Process): The process to end. One that
            already ended is left alone.
    """
    with contextlib.suppress(ProcessLookupError):
        process.kill()
    with contextlib.suppress(TimeoutError):
        await asyncio.wait_for(process.wait(), timeout=_KILL_WAIT_SECONDS)


async def run_subprocess(
    args: list[str],
    *,
    timeout: int | None = None,
    config: HostBridgeConfig | None = None,
) -> CommandResult:
    """Run a process and capture its output.

    Args:
        args (list[str]): Executable followed by its arguments. Passed to
            ``execve`` as a list — no shell parses it, so a value carrying a
            space or a quote is one argument and not an injection.
        timeout (int | None): Seconds the process may run, applied as given.
            ``None`` uses the config's default.
        config (HostBridgeConfig | None): Source of the default timeout.
            ``None`` uses a default-constructed config.

    Returns:
        CommandResult: The finished process's exit status, output and duration.

    Raises:
        HostUnavailableError: When the executable is not on ``PATH``.
        HostCommandError: When the operating system refuses to start it for
            another reason, such as a command line too long for it.
        HostCommandTimeoutError: When the process outlives the timeout. That
            process is killed before this raises; a process it started on its
            own is not, and can outlive the call.
        asyncio.CancelledError: When the caller cancels. The process is killed
            the same way first.
    """
    effective_config: HostBridgeConfig = config or HostBridgeConfig()
    effective_timeout: int = (
        timeout if timeout is not None else effective_config.default_command_timeout
    )
    start: float = time.perf_counter()
    try:
        process = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except (FileNotFoundError, NotADirectoryError, PermissionError) as exc:
        raise make_host_error(
            HostUnavailableError,
            message_params={"binary": args[0]},
            details={"reason": str(exc)},
        ) from exc
    except OSError as exc:
        raise make_host_error(
            HostCommandError, details={"reason": f"could not start: {exc.strerror}"}
        ) from exc
    try:
        stdout_bytes, stderr_bytes = await asyncio.wait_for(
            process.communicate(), timeout=effective_timeout
        )
    except TimeoutError as exc:
        await _kill(process)
        raise make_host_error(
            HostCommandTimeoutError, message_params={"seconds": effective_timeout}
        ) from exc
    except asyncio.CancelledError:
        await _kill(process)
        raise
    return CommandResult(
        return_code=process.returncode if process.returncode is not None else -1,
        stdout=stdout_bytes.decode(errors="replace"),
        stderr=stderr_bytes.decode(errors="replace"),
        duration_seconds=time.perf_counter() - start,
    )


async def run_powershell(
    command: str,
    *,
    timeout: int | None = None,
    config: HostBridgeConfig | None = None,
) -> CommandResult:
    """Run a PowerShell statement on the host.

    The interpreter is started with ``-NoProfile -NonInteractive``: a profile
    would let whatever the host user configured change the output this
    package parses, and an interactive prompt would hang the call until the
    timeout rather than failing.

    Args:
        command (str): The ``-Command`` payload.
        timeout (int | None): Seconds the command may run.
        config (HostBridgeConfig | None): Source of the binary and the
            default timeout.

    Returns:
        CommandResult: The finished process's output.

    Raises:
        HostUnavailableError: When PowerShell is not on ``PATH``.
        HostCommandTimeoutError: When the command outlives the timeout.
    """
    effective_config: HostBridgeConfig = config or HostBridgeConfig()
    return await run_subprocess(
        [
            effective_config.powershell_binary,
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            command,
        ],
        timeout=timeout,
        config=effective_config,
    )


async def run_cmd(
    command: str,
    *,
    timeout: int | None = None,
    config: HostBridgeConfig | None = None,
) -> CommandResult:
    """Run a ``cmd.exe`` command on the host.

    Args:
        command (str): The command to run after ``cmd.exe /c``.
        timeout (int | None): Seconds the command may run.
        config (HostBridgeConfig | None): Source of the binary and the
            default timeout.

    Returns:
        CommandResult: The finished process's output.

    Raises:
        HostUnavailableError: When ``cmd.exe`` is not on ``PATH``.
        HostCommandTimeoutError: When the command outlives the timeout.
    """
    effective_config: HostBridgeConfig = config or HostBridgeConfig()
    return await run_subprocess(
        [effective_config.cmd_binary, "/c", command],
        timeout=timeout,
        config=effective_config,
    )


_PS_SINGLE_QUOTE_CHARS: Final[frozenset[str]] = frozenset(
    {"\u0027", "\u2018", "\u2019", "\u201a", "\u201b"},
)
"""Every character PowerShell's lexer reads as a single quote.

The PowerShell language specification lists the ASCII apostrophe and the
four typographic quotes U+2018, U+2019, U+201A and U+201B as interchangeable
single-quote characters: any of them opens or closes a single-quoted literal.
Ported from PowerShell's ``CharExtensions.IsSingleQuote``
(``src/System.Management.Automation/engine/parser/CharTraits.cs``); its own
escaper, ``CodeGeneration.EscapeSingleQuotedStringContent``
(``engine/lang/codegen.cs``), doubles every one of them.
"""


def ps_single_quote(value: str) -> str:
    """Quote a value as a PowerShell single-quoted literal.

    PowerShell's single-quoted string has exactly one escape: a doubled
    quote. Nothing else inside is interpreted — no ``$`` expansion, no
    backtick escapes — which is what makes this a safe way to put a
    caller-supplied title or path into a generated script.

    "Quote" means every character in ``_PS_SINGLE_QUOTE_CHARS``, not only
    the ASCII apostrophe: the lexer ends a literal on a typographic quote
    (U+2019) just as it does on ``'``, so each one is doubled the way
    PowerShell's own escaper doubles it.

    Args:
        value (str): The raw value.

    Returns:
        str: The value wrapped in single quotes, with every inner
        single-quote character doubled.
    """
    escaped: str = "".join(
        char * 2 if char in _PS_SINGLE_QUOTE_CHARS else char for char in value
    )
    return "'" + escaped + "'"


__all__: list[str] = [
    "CommandResult",
    "ps_single_quote",
    "run_cmd",
    "run_powershell",
    "run_subprocess",
]
