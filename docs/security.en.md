---
description: "Read before exposing tempest-hostbridge: what it allows, what it refuses on its own, the limits it does not cover and what the operator has to restrict."
---

# Security

`tempest-hostbridge` hands out command execution, disk writes and a power
switch. This page says what it refuses on its own, what it does **not** cover
and what you have to restrict. Every behaviour named here has a test in
`tests/hostbridge/`, most of them in `test_security_posture.py`.

## What it allows

Whoever can call the bridge's methods can, as the host user:

- run **any command** in `powershell.exe` or `cmd.exe` (`run_command`);
- read, write and delete files under `allowed_base_paths`;
- power off, restart, lock and log off;
- open a window on the screen of whoever is using the machine (`pick_file`).

Under WSL a command runs as the **Windows** account of the session, not as the
Linux account of the process. Changing the Linux account does not limit what a
command does.

!!! danger "The package authenticates nobody"
    There is no user, role or permission here. A bridge method wired to a route
    without authentication is remote code execution.

## What it refuses on its own

| Rule | Effect |
| --- | --- |
| empty `allowed_base_paths` | denies **every** path; there is no permissive default |
| `allowed_base_paths="/srv/a"` (a string), or an empty entry | `HostBridgeConfig` raises: the string would be read letter by letter, and `/` would become a base |
| resolve before checking | `..` and a symlink leaving the base are refused by every file operation |
| the picker's initial folder | goes through the same check |
| `max_file_read_bytes` (10 MiB) | a larger text or PDF is refused before it is read |
| regular files only | a FIFO or a directory is `HostFileNotFoundError` on a read; a FIFO, a socket or a device is `InvalidHostPathError` on a write |
| `delete` | removes a file, a link (never its target) or an **empty** directory, never a tree |
| time limits in the schemas | command from 1 to 600 s, picker from 5 to 1800 s, power from 0 to 86400 s |
| cancelling the call | kills the process that was started, as the time limit does |
| arguments as a list | no shell in between parses what you pass |
| `ps_single_quote` | doubles the five single quotes PowerShell accepts, typographic ones included |
| `RemoteHostBridge` | refuses an empty token and follows no redirect |

```python
import asyncio

from tempest_hostbridge import HostBridge, InvalidHostPathError


async def main() -> None:
    try:
        await HostBridge().list_dir("/tmp")
    except InvalidHostPathError as error:
        print(error.message_params["path"])  # /tmp


asyncio.run(main())
```

## What it does not cover

- **`allowed_base_paths` does not limit commands.** It rules the file methods.
  `run_command` reads and writes whatever the host user can.
- **A command inherits the process environment.** A password the service got in
  an environment variable is visible to the command. Under WSL, a Windows
  command only sees the variables listed in `WSLENV`.
- **The 600 s ceiling belongs to `CommandSchema`.** `default_command_timeout`,
  `run_powershell`, `run_cmd` and `run_subprocess` apply the time you give.
- **Command output has no ceiling.** `max_file_read_bytes` is for files only;
  20 MB of output come back whole, in memory.
- **Only the process that was started is killed on timeout.** A child it left
  in the background keeps running.
- **Checking and opening are two steps.** Someone who already writes inside the
  base can swap a folder for a link between them. Do not allow a folder that
  untrusted people write to.
- **A listing shows the size and date of a link's target**, even when it points
  outside the base. The content is still refused.
- **`httpx` honours `HTTP_PROXY`.** With the variable set, the token and the
  commands of `RemoteHostBridge` go through the proxy.
- **The password of a remote PDF travels in the URL.** `RemoteHostBridge.read_pdf`
  sends it in the query, and `httpx` logs the URL at `INFO`. Set the `httpx`
  logger to `WARNING` before sending one.

## What the operator has to restrict

1. **Who calls.** Authenticate before the bridge. On FastAPI, use
   `make_hostbridge_router` from `tempest-fastapi-sdk`: it refuses to mount
   without an authentication dependency and leaves the write side off by
   default. Hand it the SDK's own `HostBridge`: until the SDK depends on this
   package, the router answers `500`, not `400` or `404`, to what this bridge
   refuses.
2. **What a person confirms.** Hold `run_command`, `write_text`, `delete` and
   the power actions until someone approves **those** arguments
   ([example](commands.md#confirm-before-acting)).
3. **The folders.** Allow the smallest folder that does the job, never `/`,
   `/mnt/c` or the whole home: SSH keys and browser cookies live there.
4. **The user.** Use an unprivileged account: the bridge does what it can. Under
   WSL, the one that matters for commands is the Windows account.
5. **The environment.** Do not run the bridge in the process that holds
   secrets; with the agent, the service's secrets stay in the container.
6. **The network.** The agent listens on `127.0.0.1` or on the `docker0`
   address, never on `0.0.0.0` without a firewall. The transport is HTTP:
   outside the same machine, put TLS in front.
7. **The proxy.** Put the agent's host in `NO_PROXY`.

!!! warning "An AI agent is an untrusted caller"
    A model that reads pages, e-mails or PDFs can be instructed by them. Do not
    hand `run_command` to a model without the confirmation of item 2.

## Recap

- Closed by default for files; open by nature for commands.
- Authentication, confirmation, user and network are yours.
- When in doubt, expose the read methods only.
