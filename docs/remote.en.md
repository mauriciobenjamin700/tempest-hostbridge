---
description: "Use when the service runs in a container and the host is another machine: RemoteHostBridge talks HTTP to the agent, with the same methods as HostBridge."
---

# Service in a container

Inside a container there is no `powershell.exe` and no `/mnt/c`. What reaches
the host is the machine the container runs on: it runs an **agent**, and the
service holds a `RemoteHostBridge` pointed at it.

```text
container                          host (WSL)
┌──────────────────────┐   HTTP    ┌──────────────────────────────┐
│ your service         │  X-Token  │ tempest hostbridge serve     │
│   RemoteHostBridge ──┼──────────►│   HostBridge → powershell.exe│
└──────────────────────┘           └──────────────────────────────┘
```

The agent comes from `tempest-fastapi-sdk` and runs on the host; your service
does not need the SDK. How to install it, where to bind the port and the
`systemd --user` unit are in the
[SDK recipe](https://mauriciobenjamin700.github.io/tempest-fastapi-sdk/en/recipes/hostbridge/).

## The remote bridge

Same methods and same schemas; what the bridge refuses comes back in the same
class. The example swaps the network for a test `transport`; in the service,
drop that line:

```python
import asyncio

import httpx

from tempest_hostbridge import HostFileNotFoundError, RemoteHostBridge


def agent(request: httpx.Request) -> httpx.Response:
    body = {"detail": "Not there", "code": "HOST_FILE_NOT_FOUND", "details": {}}
    return httpx.Response(404, json=body)


async def main() -> None:
    async with RemoteHostBridge(
        "http://host.docker.internal:8765",
        token="the-same-secret-as-the-agent-32-chars-or-more",
        transport=httpx.MockTransport(agent),
    ) as bridge:
        try:
            await bridge.read_text("C:\\nothing.txt")
        except HostFileNotFoundError as error:
            print(error.message)  # Not there


asyncio.run(main())
```

A failure comes back as the class `HostBridge` would raise, by the envelope's
`code`. These situations belong to the wire:

| Situation | Exception |
| --- | --- |
| agent down, connection dropped | `HostUnavailableError` |
| the agent accepted and did not answer in time | `HostCommandTimeoutError` |
| token refused (`401`/`403`) | `HostBridgeUnauthorizedError` |
| unknown code, a write route on a read-only agent, an answer that is not the agent's (a proxy in between) | `HostBridgeRemoteError` |
| what would be the system's `OSError` on `HostBridge` | `HostBridgeRemoteError` |

!!! info "The sentence is the agent's"
    The envelope carries `detail`, `code` and `details`, but not
    `message_params`: on the service side it is empty, and `message` has the
    agent's sentence.

## Writing for both

Annotate with `HostBridgeProtocol` and take either one. Both have `aclose()`;
on `HostBridge` it does nothing:

```python
from tempest_hostbridge import HostBridge, HostBridgeProtocol, RemoteHostBridge


def build(url: str, token: str) -> HostBridge | RemoteHostBridge:
    return RemoteHostBridge(url, token=token) if url else HostBridge()


print(isinstance(build("", ""), HostBridgeProtocol))  # True
print(isinstance(build("http://agent", "t" * 32), HostBridgeProtocol))  # True
```

## Time limits

The command is killed on the host at its own time; `RemoteHostBridge` waits
that long **plus** `timeout_margin` (10 s), so the agent's answer arrives before
the client gives up. `host_info` and the power actions wait
`default_command_timeout` (30 s) plus the margin. The file methods use
`request_timeout` (60 s), which counts the silence between two pieces of the
answer, not the whole call.

!!! danger "The token is the only thing between the network and a shell"
    The transport is plain HTTP. Keep the agent on loopback or `docker0`, and
    its host in `NO_PROXY`. See [Security](security.md#what-the-operator-has-to-restrict).

## Recap

- Agent on the host, `RemoteHostBridge` in the container.
- An empty token is refused at construction.
- `HostBridgeProtocol` hides the difference.
