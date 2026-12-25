---
description: "Use quando o serviço roda num container e o host é outra máquina: RemoteHostBridge fala por HTTP com o agente, com os mesmos métodos do HostBridge."
---

# Serviço em container

Dentro de um container não existe `powershell.exe` nem `/mnt/c`. Quem alcança o
host é a máquina em que o container roda: ela roda um **agente**, e o serviço
segura um `RemoteHostBridge` apontado para ele.

```text
container                          host (WSL)
┌──────────────────────┐   HTTP    ┌──────────────────────────────┐
│ seu serviço          │  X-Token  │ tempest hostbridge serve     │
│   RemoteHostBridge ──┼──────────►│   HostBridge → powershell.exe│
└──────────────────────┘           └──────────────────────────────┘
```

O agente vem do `tempest-fastapi-sdk` e roda no host; o seu serviço não precisa
do SDK. Como instalar, onde ligar a porta e o `systemd --user` estão na
[receita do SDK](https://mauriciobenjamin700.github.io/tempest-fastapi-sdk/recipes/hostbridge/).

## O bridge remoto

Mesmos métodos e mesmos schemas; o que o bridge recusa volta na mesma classe. O
exemplo troca a rede por um `transport` de teste; no serviço, tire essa linha:

```python
import asyncio

import httpx

from tempest_hostbridge import HostFileNotFoundError, RemoteHostBridge


def agent(request: httpx.Request) -> httpx.Response:
    body = {"detail": "Não achei", "code": "HOST_FILE_NOT_FOUND", "details": {}}
    return httpx.Response(404, json=body)


async def main() -> None:
    async with RemoteHostBridge(
        "http://host.docker.internal:8765",
        token="o-mesmo-segredo-do-agente-com-32-ou-mais",
        transport=httpx.MockTransport(agent),
    ) as bridge:
        try:
            await bridge.read_text("C:\\nada.txt")
        except HostFileNotFoundError as error:
            print(error.message)  # Não achei


asyncio.run(main())
```

A falha volta como a classe que o `HostBridge` levantaria, pelo `code` do
envelope. Estas situações são do fio:

| Situação | Exceção |
| --- | --- |
| agente fora do ar, conexão caiu | `HostUnavailableError` |
| o agente aceitou e não respondeu no tempo | `HostCommandTimeoutError` |
| token recusado (`401`/`403`) | `HostBridgeUnauthorizedError` |
| código desconhecido, rota de escrita num agente só de leitura, resposta que não é do agente (um proxy no meio) | `HostBridgeRemoteError` |
| o que no `HostBridge` seria um `OSError` do sistema | `HostBridgeRemoteError` |

!!! info "A frase é a do agente"
    O envelope leva `detail`, `code` e `details`, mas não o `message_params`: do
    lado do serviço ele chega vazio, e `message` traz a frase do agente.

## Escrevendo para os dois

Anote com `HostBridgeProtocol` e receba qualquer um. Os dois têm `aclose()`; no
`HostBridge` ele não faz nada:

```python
from tempest_hostbridge import HostBridge, HostBridgeProtocol, RemoteHostBridge


def build(url: str, token: str) -> HostBridge | RemoteHostBridge:
    return RemoteHostBridge(url, token=token) if url else HostBridge()


print(isinstance(build("", ""), HostBridgeProtocol))  # True
print(isinstance(build("http://agent", "t" * 32), HostBridgeProtocol))  # True
```

## Tempo limite

O comando é morto no host no tempo dele; o `RemoteHostBridge` espera esse tempo
**mais** `timeout_margin` (10 s), para a resposta do agente chegar antes de o
cliente desistir. `host_info` e as ações de energia esperam
`default_command_timeout` (30 s) mais a margem. Os métodos de arquivo usam
`request_timeout` (60 s), que conta o silêncio entre dois pedaços da resposta,
não a chamada inteira.

!!! danger "O token é a única coisa entre a rede e um shell"
    O transporte é HTTP simples. Mantenha o agente no loopback ou na `docker0`,
    e o host dele em `NO_PROXY`. Veja [Segurança](security.md#o-que-o-operador-precisa-restringir).

## Recapitulando

- Agente no host, `RemoteHostBridge` no container.
- Token vazio é recusado na construção.
- `HostBridgeProtocol` esconde a diferença.
