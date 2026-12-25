---
description: "Para quem já usa tempest_fastapi_sdk.hostbridge: o que mora aqui, o que ficou no SDK (router, agente, settings, CLI) e o que mudou nas exceções."
---

# Vindo do tempest-fastapi-sdk

O núcleo de `tempest_fastapi_sdk.hostbridge` mora aqui. Se o seu serviço é
FastAPI e usa o SDK, **não mude nada**: o desenho é o SDK depender deste pacote
e continuar exportando os mesmos nomes. Instale o `tempest-hostbridge` direto
quando o projeto não é FastAPI: Django, um worker, um script.

| No SDK | Aqui |
| --- | --- |
| `from tempest_fastapi_sdk.hostbridge import X` | `from tempest_hostbridge import X` |
| `tempest_fastapi_sdk.pdf.PdfExtractorEnum` | `tempest_common.pdf.PdfExtractorEnum` |
| extras `[pdf-read]`, `[pdf-layout]` | extras de mesmo nome |

## O que ficou no SDK

| Ficou no SDK | Por quê |
| --- | --- |
| `make_hostbridge_router` | router FastAPI |
| `make_hostbridge_agent_app`, `validate_agent_token`, `MIN_AGENT_TOKEN_LENGTH` | a app FastAPI do agente |
| `hostbridge_from_settings`, `HostBridgeSettings` | leem as variáveis `HOST_*` pelos settings do SDK |
| `tempest hostbridge serve` | o CLI do SDK |

## O que mudou

As exceções não herdam mais de `AppException` nem de `HTTPException`: herdam de
`HostBridgeError`. O `code`, o `status_code` e a mensagem são os mesmos. Use
`error.message` onde usava `error.detail`, e `status_code` para montar a
resposta — veja [Erros](errors.md).

O `HostBridge` daqui também se comporta diferente do que está no SDK 1.9.0:

| Chamada | SDK 1.9.0 | Aqui |
| --- | --- | --- |
| `HostBridgeConfig` com limite menor que 1 | aceita | `ValueError` |
| `read_text` num arquivo com `\r\n` | devolve `\n` | devolve `\r\n` |
| `write_text` com caractere que a codificação não tem | esvazia o arquivo e levanta | levanta e deixa o arquivo como estava |
| `delete` num link | apaga o alvo | apaga o link |
| `delete` com espaço no fim do caminho | o espaço some | o espaço fica |
| caminho com byte NUL, ou `~` de usuário que não existe | `ValueError`, `RuntimeError` | `InvalidHostPathError` |
| cancelar uma chamada | o processo continua | o processo é morto |

## Recapitulando

- No SDK, nada muda.
- Fora do FastAPI, troque o prefixo do import.
- Router, agente, settings e CLI continuam no SDK.
