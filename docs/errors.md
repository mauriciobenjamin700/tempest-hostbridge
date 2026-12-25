---
description: "Os erros do tempest-hostbridge: code, status HTTP sugerido, message_params para traduzir, e como registrar a exceção do seu framework no lugar."
---

# Erros

Toda falha do bridge herda de `HostBridgeError`, que herda do `TempestError` do
`tempest-common`. Cada classe tem um `code` estável e um `status_code` que o seu
framework usa se quiser:

| Classe | `code` | Status | Quando |
| --- | --- | --- | --- |
| `InvalidHostPathError` | `HOST_INVALID_PATH` | 400 | fora das bases, ou intraduzível |
| `HostFileNotFoundError` | `HOST_FILE_NOT_FOUND` | 404 | não existe arquivo ali |
| `HostFileTooLargeError` | `HOST_FILE_TOO_LARGE` | 413 | acima de `max_file_read_bytes` |
| `HostFileDecodeError` | `HOST_FILE_DECODE_FAILED` | 400 | os bytes não são texto naquela codificação |
| `HostCommandError` | `HOST_COMMAND_FAILED` | 500 | ação de energia, `host_info` ou seletor falhou, ou o sistema não iniciou o processo |
| `HostCommandTimeoutError` | `HOST_COMMAND_TIMEOUT` | 504 | passou do tempo, no host ou esperando o agente |
| `HostUnavailableError` | `HOST_UNAVAILABLE` | 503 | falta o executável, ou não há conexão com o agente |
| `HostBridgeUnauthorizedError` | `HOST_BRIDGE_UNAUTHORIZED` | 503 | o agente recusou o token |
| `HostBridgeRemoteError` | `HOST_BRIDGE_REMOTE_ERROR` | 502 | o agente respondeu algo desconhecido |

## O que tem classe própria

Nem tudo herda de `HostBridgeError`:

| Exceção | Quando |
| --- | --- |
| `OSError` | o sistema recusou o arquivo: sem permissão, disco cheio, pasta com conteúdo no `delete` |
| `UnicodeEncodeError`, `LookupError` | `write_text` com um caractere que a codificação não tem, ou com uma codificação que não existe; o arquivo fica como estava |
| `PdfDecryptError`, `PdfExtractError` | senha errada, ou PDF que não abre (`tempest_common.pdf`) |
| `ImportError` | `read_pdf` sem o extra; a mensagem diz qual instalar |

No `RemoteHostBridge`, as duas primeiras chegam como `HostBridgeRemoteError`.

## A mensagem e os valores

`message` é fixa, em inglês, sem o caminho. Os valores ficam em
`message_params`, para você montar a frase na língua do leitor:

```python
import asyncio

from tempest_hostbridge import HostBridge, HostBridgeConfig, HostFileNotFoundError

FRASES: dict[str, str] = {"HOST_FILE_NOT_FOUND": "Não achei {path}"}


async def main() -> None:
    bridge = HostBridge(HostBridgeConfig(allowed_base_paths=("/nao-existe",)))
    try:
        await bridge.read_text("/nao-existe/a.txt")
    except HostFileNotFoundError as error:
        print(error.message)  # File not found on host.
        frase = FRASES[error.message_key or error.code]
        print(frase.format(**error.message_params))  # Não achei /nao-existe/a.txt


asyncio.run(main())
```

`message_key` é uma chave mais específica que o `code`; hoje são
`HOST_WSLPATH_MISSING`, `HOST_PATH_TRANSLATION_FAILED` e
`HOST_BRIDGE_UNREACHABLE`.

## A exceção do seu framework

Registre uma subclasse e o bridge passa a levantar a sua, com `code`, `details`
e `message_params` preenchidos. O `except` da classe original continua pegando:

```python
import asyncio

from tempest_common.errors import register_error_class

from tempest_hostbridge import HostBridge, InvalidHostPathError


class MyPathError(InvalidHostPathError):
    """A exceção que o seu projeto traduz em resposta."""


async def main() -> None:
    register_error_class(InvalidHostPathError, MyPathError)
    try:
        await HostBridge().read_text("/etc/passwd")
    except InvalidHostPathError as error:
        print(type(error).__name__)  # MyPathError


asyncio.run(main())
```

## Recapitulando

- `except HostBridgeError` pega o que o bridge recusa e o que o host não fez; o
  `OSError` do sistema e os erros de PDF têm classe própria.
- O `code` é o contrato; a frase é sua.
