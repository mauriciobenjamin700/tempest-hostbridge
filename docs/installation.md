---
description: "Como instalar o tempest-hostbridge com uv ou pip, o que vem na base, os extras de PDF e o que o host precisa ter (PowerShell, wslpath)."
---

# Instalação

```bash
uv add tempest-hostbridge
```

Python 3.12 ou mais novo. A base traz `httpx` (o `RemoteHostBridge`),
`pydantic` (os schemas) e `tempest-common` (erros, `BaseSchema` e leitura de
PDF).

| Extra | Para quê |
| --- | --- |
| `[pdf-read]` | `read_pdf` com `PdfExtractorEnum.TEXT` (`pypdf`) |
| `[pdf-layout]` | `read_pdf` com `PdfExtractorEnum.LAYOUT` (`pdfplumber`), com colunas e tabelas |

## O que o host precisa ter

| Chamada | Executável |
| --- | --- |
| caminho na forma `C:\...`, `initial_dir` do `pick_file` | `wslpath` |
| `host_info`, `pick_file`, `run_command` com `shell="powershell"` | `powershell.exe` |
| `run_command` com `shell="cmd"` | `cmd.exe` |
| `shutdown`, `restart`, `abort_shutdown`, `logoff` | `shutdown.exe` |
| `lock` | `rundll32.exe` |

Arquivo na forma `/mnt/c/...` ou `/home/...` não precisa de nenhum deles. Falta
o executável de uma chamada? Ela levanta `HostUnavailableError`:

```python
import asyncio

import tempest_hostbridge
from tempest_hostbridge import HostBridge, HostBridgeConfig, HostUnavailableError


async def main() -> None:
    bridge = HostBridge(HostBridgeConfig(powershell_binary="pwsh-que-nao-existe"))
    try:
        await bridge.host_info()
    except HostUnavailableError as error:
        print(error.code)  # HOST_UNAVAILABLE


asyncio.run(main())
print(isinstance(tempest_hostbridge.__version__, str))  # True
```

## Recapitulando

- `uv add tempest-hostbridge`; PDF pede um extra.
- Cada chamada diz qual executável falta, em vez de falhar de um jeito genérico.
