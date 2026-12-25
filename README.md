# tempest-hostbridge

> **Docs:** [PT-BR](https://mauriciobenjamin700.github.io/tempest-hostbridge/) · [EN-US](https://mauriciobenjamin700.github.io/tempest-hostbridge/en/)

Control the host a Python process runs on — confined file access, PDF reading,
commands, power and the native file picker — from inside WSL, or over HTTP to an
agent on the host. No FastAPI, Starlette or SQLAlchemy: it runs the same in a
FastAPI service, a Django view or a plain script.

On Windows itself only the commands, the power actions and the picker work: a
path with a drive letter needs `wslpath`, which exists only under WSL.

> [!CAUTION]
> **This package executes shell commands and writes to the host's disk.**
> Whoever reaches its methods has the powers of the host user: under WSL, the
> Windows account of the session, not the Linux account of the process.
> It authenticates nobody. Read [Security posture](#security-posture) before
> wiring any method to a route, a chat tool or an AI agent.

## Install

```bash
uv add tempest-hostbridge
```

Python 3.12+. `[pdf-read]` adds PDF text, `[pdf-layout]` adds columns and tables.

## Example

```python
import asyncio
import tempfile
from pathlib import Path

from tempest_hostbridge import HostBridge, HostBridgeConfig, InvalidHostPathError


async def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "notes.txt").write_text("buy bread", encoding="utf-8")
        bridge = HostBridge(HostBridgeConfig(allowed_base_paths=(folder,)))

        print((await bridge.read_text(f"{folder}/notes.txt")).content)  # buy bread
        try:
            await bridge.read_text(f"{folder}/../../etc/passwd")
        except InvalidHostPathError as error:
            print(error.code)  # HOST_INVALID_PATH


asyncio.run(main())
```

`HostBridge` acts on this machine. `RemoteHostBridge` has the same methods and
schemas, raises the same class for what the bridge refuses, and talks to an
agent on the host, for a service inside a container. Code typed against `HostBridgeProtocol` takes either.

## Security posture

**What it allows**, as the host user: any command in PowerShell
or `cmd`; reading, writing and deleting files under `allowed_base_paths`;
powering off, restarting, locking and logging off; opening a dialog on the
screen.

**What it refuses on its own:**

- every path, until `allowed_base_paths` is configured;
- an `allowed_base_paths` that is one string, or has an empty entry;
- a path that leaves the base through `..` or a symlink: it is resolved before
  it is checked, in every file operation;
- a file over `max_file_read_bytes` (10 MiB), and a recursive delete;
- a `CommandSchema` with a timeout outside 1–600 s;
- an empty token on `RemoteHostBridge`, which also follows no redirect.

**What it does not cover:**

- `allowed_base_paths` confines files, **not commands**: `run_command` reaches
  whatever the user can;
- a command inherits the process environment, secrets included (under WSL, a
  Windows command sees only what `WSLENV` lists);
- command output has no size ceiling;
- on timeout, only the process that was started is killed, not its children;
- the check and the open are two steps, so a folder untrusted people write to
  must not be an allowed base;
- the remote transport is plain HTTP, honours `HTTP_PROXY`, and carries the
  password of a PDF in the URL.

**What you have to restrict:** who calls (authenticate before the bridge), what
a person confirms (commands, writes, deletes and power), the folders (the
smallest that does the job), the account (unprivileged; under WSL, the Windows
one), and the network (loopback or the Docker bridge, `NO_PROXY` for the
agent). The
[security page](https://mauriciobenjamin700.github.io/tempest-hostbridge/en/security/)
details each one.

## Coming from tempest-fastapi-sdk

This is the framework-free core of `tempest_fastapi_sdk.hostbridge`. The
router, the agent app, the settings and `tempest hostbridge serve` stay in the
SDK. See
[Coming from tempest-fastapi-sdk](https://mauriciobenjamin700.github.io/tempest-hostbridge/en/from-sdk/).

## Development

```bash
make install     # uv sync with every extra and the docs group
make check       # ruff + format check + mypy --strict + pytest
make docs-build  # mkdocs build --strict, both locales
make smoke       # build the wheel, install it in a clean venv, run the refusals
```

Releases run locally (`make release`, `make publish`, `make docs-deploy`);
nothing depends on GitHub Actions.

## License

MIT.
