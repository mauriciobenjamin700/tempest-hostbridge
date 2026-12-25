---
description: "Use to run PowerShell or cmd on the host, power it off, lock it and open the file picker, with a person confirming each action first."
---

# Commands and power

```python
# docs-example: skip (needs a Windows host)
import asyncio

from tempest_hostbridge import CommandSchema, HostBridge


async def main() -> None:
    result = await HostBridge().run_command(
        CommandSchema(command="Get-Date -Format o", timeout=10),
    )
    print(result.return_code, result.stdout.strip())


asyncio.run(main())
```

`run_command` does not go through `allowed_base_paths`: notice that the bridge
above allows no folder and the command runs. Read
[Security](security.md#what-it-does-not-cover).

- A non-zero exit is **not** an exception: it comes in `return_code`. Which
  codes are failures is yours to know.
- `shell="cmd"` uses `cmd.exe`; the default is PowerShell, with `-NoProfile`
  and `-NonInteractive`.
- Past the `timeout`, the process is killed and `HostCommandTimeoutError` is
  raised. Cancelling the call kills the process too.
- The output is read as UTF-8, and the Windows console writes in its own code
  page (850 on a Portuguese Windows): an accent comes back as `�`. Start the
  command with `[Console]::OutputEncoding = [Text.Encoding]::UTF8;` to keep it.

## Power

`shutdown`, `restart`, `abort_shutdown`, `lock` and `logoff` return a sentence
and raise `HostCommandError` when Windows refuses. `PowerActionSchema` carries
the delay, the message and `force`, off by default because it closes programs
without saving.

!!! warning "`force=False` only protects an immediate action"
    With `seconds` above `0`, Windows closes programs without asking, with or
    without `force`. Want to give time to save? Warn the person before calling.

## Confirm before acting

An assistant that runs without asking deletes the wrong folder only once. Hold
the call until the person approves **that** command:

```python
import asyncio
from collections.abc import Awaitable, Callable

from tempest_hostbridge import (
    CommandResultSchema,
    CommandSchema,
    HostBridge,
    HostBridgeProtocol,
)

Confirm = Callable[[str], Awaitable[bool]]


async def run_if_approved(
    bridge: HostBridgeProtocol, command: CommandSchema, confirm: Confirm
) -> CommandResultSchema | None:
    if not await confirm(f"Run in {command.shell}: {command.command}"):
        return None
    return await bridge.run_command(command)


async def refuse(question: str) -> bool:
    print(question)  # Run in powershell: Remove-Item C:\temp -Recurse
    return False


async def main() -> None:
    command = CommandSchema(command="Remove-Item C:\\temp -Recurse")
    print(await run_if_approved(HostBridge(), command, refuse))  # None


asyncio.run(main())
```

Show the exact text that will run, not a summary the model wrote.

## File picker

`pick_file` opens the native window and waits for the person. Closing it with
no choice is `cancelled=True`, not an error. The chosen path comes back in the
Windows form and is **not** checked against `allowed_base_paths` — reading the
file afterwards is.

## Recap

- A command is not confined; your confirmation and the host user are the limit.
- An exit code is data, not an exception.
- Elevation (UAC) does not happen from here: a command that asks for an
  administrator fails.
