# CLAUDE.md — tempest-hostbridge

Pacote PyPI com o **controle do host** do `tempest-fastapi-sdk`
(`tempest_fastapi_sdk.hostbridge`), sem framework, para um projeto Django ou um
script usar (issue #1240 do SDK). Segue as regras do SDK — leia o `CLAUDE.md`,
o `tests/CLAUDE.md` e o `docs/CLAUDE.md` do repositório `tempest-fastapi-sdk` —
e o global. Aqui fica só o que difere. Base: `tempest-common`; o molde é o
`tempest-geo`.

## Este pacote executa shell e escreve no host

- **Validação, limite e recusa não se afrouxam sem decisão do dono.** São a
  razão de o pacote existir separado: `allowed_base_paths` vazio nega tudo,
  string ou entrada vazia nele é erro, resolver antes de conferir, `max_file_read_bytes`, `delete` não recursivo,
  faixas de tempo dos schemas, `ps_single_quote` com as cinco aspas,
  `-EncodedCommand` no seletor.
- **`docs/security.md` é contrato testado.** Cada comportamento citado lá, a
  recusa e também o limite que o pacote **não** cobre, tem teste em
  `tests/hostbridge/` (a maioria em `test_security_posture.py`). Mudou um lado,
  muda o outro, o README e o espelho em inglês.
- **Todo processo passa por `shell.run_subprocess`**, inclusive o `wslpath`, com
  lista de argumentos. `create_subprocess_shell`, `shell=True` e valor do
  chamador interpolado em script sem `ps_single_quote` são defeito.
- **Todo método de arquivo começa por `HostBridge._resolve`.** Caminho que
  chega ao disco sem ele é escape de confinamento. O `delete` é a exceção: ele
  confere o alvo **e** a pasta do link com `ensure_path_allowed`, porque
  resolver primeiro apagaria o alvo no lugar do link. Sem guard: é revisão.

## O que é diferente do SDK

- **Nenhum import de framework**, nem do `tempest_fastapi_sdk`. Guard:
  `tests/test_no_framework_import_guard.py`.
- **Os nomes públicos são os do SDK**, e o SDK vai reexportar os mesmos
  objetos. Renomear aqui quebra o SDK. `HostBridgeError` é o único nome novo.
- **Erro sai por `make_host_error`** (`exceptions.py`), nunca por `raise
  Classe(...)`: ele passa pelo `make_error` do `tempest-common`, que troca a
  classe pela subclasse registrada, e depois põe `message_key` e
  `message_params` na instância, porque o `make_error` só repassa `message`,
  `code` e `details`. Sem isso o SDK perderia a frase traduzida com o caminho.
  Sem guard; `test_a_registered_subclass_is_what_gets_raised` cobre um caso.
- **A raiz é preguiçosa** (`_LAZY_ATTRIBUTES` + `TYPE_CHECKING` + `__all__`).
  Guard: `tests/test_lazy_init_guard.py`.
- **O que é borda fica no SDK:** `agent.py`, `router.py`, `factory.py`,
  `HostBridgeSettings`, o catálogo de frases e `tempest hostbridge serve`.
- **O agente dos testes é um dublê.** `tests/hostbridge/agent_helpers.py`
  responde o contrato do router por `httpx.MockTransport`; o `RemoteHostBridge`
  contra o agente FastAPI de verdade é testado no SDK. Mudou rota, envelope ou
  cabeçalho do router lá, mude o dublê aqui.
- **A suíte não alcança o Windows.** `tests/conftest.py` tira `/mnt/` do `PATH`
  e põe substitutos (saída 99) no lugar dos quatro executáveis que o pacote
  chama; um deles é o `shutdown.exe`, que desliga a máquina de quem roda. Guard:
  `tests/test_windows_isolation.py`. Ponto cego: executável chamado pelo caminho
  completo. `test_windows_live.py` só roda com
  `TEMPEST_HOSTBRIDGE_LIVE_WINDOWS=1`; rode-o antes de mudar o que a doc afirma
  sobre o Windows.
- **Exemplo de doc roda de verdade** (`tests/test_docs_examples_guard.py`). Só
  o bloco que precisa de um host Windows usa
  `# docs-example: skip (needs a Windows host)`.

## Release

Igual ao `tempest-common`, local: `make release VERSION=X.Y.Z SUBJECT="..."`
→ `git push origin main && git push origin vX.Y.Z` → `make publish
VERSION=X.Y.Z` → `make docs-deploy`. O token do PyPI é digitado no prompt oculto
ou chega por uma linha do stdin, e **nunca é exportado**: o script recusa
começar com `UV_PUBLISH_TOKEN` no ambiente (também com `DRY_RUN=1`), porque o
audit, o build e o `twine` rodam código que o `uv.lock` não fixa e leriam o
token pelo `/proc/<pid>/environ`. Ele fica em memória e só o filho `uv
publish` o recebe; todo outro filho nasce sem a variável e com `/dev/null` no
stdin, e o smoke da publicação instala as dependências de um `uv export
--locked` com `--require-hashes` e a wheel com `--no-deps`. Guards:
`tests/test_publish_guard.py` e `tests/test_publish_token_guard.py` (porte do
SDK, auditoria run-2). `make publish DRY_RUN=1` ensaia sem token. `make smoke`
instala o wheel numa venv limpa e roda `scripts/smoke.py` (frameworks
recusados, raiz sem submódulo, todo módulo importa, o bridge padrão nega
tudo e o configurado não sai da base). Sem `.github/workflows/` e sem Dependabot
(`tests/test_release_flow_guard.py`); o Actions do repo fica ligado só para o
`pages-build-deployment` do Pages.
