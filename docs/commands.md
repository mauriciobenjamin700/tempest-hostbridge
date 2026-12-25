---
description: "Use para rodar PowerShell ou cmd no host, desligar, bloquear e abrir o seletor de arquivos, com a confirmação de uma pessoa antes de cada ação."
---

# Comandos e energia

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

`run_command` não passa por `allowed_base_paths`: note que o bridge acima não
tem pasta nenhuma liberada e o comando roda. Leia
[Segurança](security.md#o-que-ele-nao-cobre).

- Saída diferente de zero **não** é exceção: vem em `return_code`. Quem sabe
  quais códigos são erro é você.
- `shell="cmd"` usa o `cmd.exe`; o padrão é o PowerShell, com `-NoProfile` e
  `-NonInteractive`.
- Passou do `timeout`, o processo é morto e sobe `HostCommandTimeoutError`.
  Cancelar a chamada também mata o processo.
- A saída é lida como UTF-8, e o console do Windows escreve na página de código
  dele (850 num Windows em português): acento volta como `�`. Comece o comando
  com `[Console]::OutputEncoding = [Text.Encoding]::UTF8;` para mantê-lo.

## Energia

`shutdown`, `restart`, `abort_shutdown`, `lock` e `logoff` devolvem uma frase e
levantam `HostCommandError` quando o Windows recusa. `PowerActionSchema` leva o
atraso, a mensagem e o `force`, desligado por padrão porque fecha programa sem
salvar.

!!! warning "`force=False` só protege a ação imediata"
    Com `seconds` maior que `0`, o Windows fecha os programas sem perguntar, com
    ou sem `force`. Quer dar tempo de salvar? Avise a pessoa antes de chamar.

## Confirmação antes de agir

Um assistente que executa sem perguntar apaga a pasta errada uma vez só. Segure
a chamada até a pessoa aprovar **aquele** comando:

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
    if not await confirm(f"Rodar em {command.shell}: {command.command}"):
        return None
    return await bridge.run_command(command)


async def refuse(question: str) -> bool:
    print(question)  # Rodar em powershell: Remove-Item C:\temp -Recurse
    return False


async def main() -> None:
    command = CommandSchema(command="Remove-Item C:\\temp -Recurse")
    print(await run_if_approved(HostBridge(), command, refuse))  # None


asyncio.run(main())
```

Mostre o texto exato que vai rodar, não um resumo escrito pelo modelo.

## Seletor de arquivos

`pick_file` abre a janela nativa e espera a pessoa. Fechar sem escolher é
`cancelled=True`, não um erro. O caminho escolhido volta na forma do Windows e
**não** é conferido contra `allowed_base_paths` — ler o arquivo depois é.

## Recapitulando

- Comando não é confinado; quem limita é a sua confirmação e o usuário do host.
- Código de saída é dado, não exceção.
- Elevação (UAC) não acontece daqui: comando que pede administrador falha.
