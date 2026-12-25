---
description: "What tempest-hostbridge is: control the host of a process (files, PDF, commands, power) with no web framework, in-process under WSL or over HTTP."
---

# tempest-hostbridge

**Control the machine your process runs on, with no web framework.**

A local assistant in Python runs inside WSL and has to act on the Windows that
hosts it: read a file under `C:\Users\...`, run a PowerShell command, open the
native file picker, power the computer off at the end of the day.
`tempest-hostbridge` is that layer, for FastAPI, Django or a script.

!!! danger "This is a shell on that machine"
    Whoever reaches these methods runs commands as the host user and powers the
    computer off. The package **authenticates nobody**: deciding who calls, and
    what a person confirms first, is up to your code. Read
    [Security](security.md) before exposing any method.

```python
import asyncio
import tempfile
from pathlib import Path

from tempest_hostbridge import HostBridge, HostBridgeConfig, InvalidHostPathError


async def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "notes.txt").write_text("buy bread", encoding="utf-8")
        bridge = HostBridge(HostBridgeConfig(allowed_base_paths=(folder,)))

        file = await bridge.read_text(f"{folder}/notes.txt")
        print(file.content)  # buy bread

        try:
            await bridge.read_text(f"{folder}/../../etc/passwd")
        except InvalidHostPathError as error:
            print(error.code)  # HOST_INVALID_PATH


asyncio.run(main())
```

The second path starts with the allowed folder and ends outside it. It is
resolved **before** it is checked, which is why it is refused.

## Where to start

1. [Installation](installation.md).
2. [Security](security.md) — what the package allows and what you restrict.
3. [Files and PDF](files.md).
4. [Commands and power](commands.md).
5. [Service in a container](remote.md) — the same bridge, over HTTP.
6. [Errors](errors.md).

!!! info "Coming from `tempest-fastapi-sdk`?"
    See [Coming from tempest-fastapi-sdk](from-sdk.md): the names are the same,
    and the router, the agent and `tempest hostbridge serve` stay there.

## Recap

- `HostBridge` acts on this machine; `RemoteHostBridge` acts on another one,
  through the agent.
- Both satisfy `HostBridgeProtocol`.
- With no configuration, no path is allowed.
