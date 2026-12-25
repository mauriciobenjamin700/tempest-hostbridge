---
description: "How to install tempest-hostbridge with uv or pip, what the base brings, the PDF extras and what the host must have (PowerShell, wslpath)."
---

# Installation

```bash
uv add tempest-hostbridge
```

Python 3.12 or newer. The base brings `httpx` (for `RemoteHostBridge`),
`pydantic` (the schemas) and `tempest-common` (errors, `BaseSchema` and PDF
reading).

| Extra | What for |
| --- | --- |
| `[pdf-read]` | `read_pdf` with `PdfExtractorEnum.TEXT` (`pypdf`) |
| `[pdf-layout]` | `read_pdf` with `PdfExtractorEnum.LAYOUT` (`pdfplumber`), with columns and tables |

## What the host must have

| Call | Executable |
| --- | --- |
| a path in the `C:\...` form, `initial_dir` of `pick_file` | `wslpath` |
| `host_info`, `pick_file`, `run_command` with `shell="powershell"` | `powershell.exe` |
| `run_command` with `shell="cmd"` | `cmd.exe` |
| `shutdown`, `restart`, `abort_shutdown`, `logoff` | `shutdown.exe` |
| `lock` | `rundll32.exe` |

A file in the `/mnt/c/...` or `/home/...` form needs none of them. When the
executable of a call is missing, the call raises `HostUnavailableError`:

```python
import asyncio

import tempest_hostbridge
from tempest_hostbridge import HostBridge, HostBridgeConfig, HostUnavailableError


async def main() -> None:
    bridge = HostBridge(HostBridgeConfig(powershell_binary="pwsh-that-does-not-exist"))
    try:
        await bridge.host_info()
    except HostUnavailableError as error:
        print(error.code)  # HOST_UNAVAILABLE


asyncio.run(main())
print(isinstance(tempest_hostbridge.__version__, str))  # True
```

## Recap

- `uv add tempest-hostbridge`; PDF asks for an extra.
- Each call says which executable is missing instead of failing generically.
