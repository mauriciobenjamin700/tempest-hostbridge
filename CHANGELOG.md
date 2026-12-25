# Changelog

Todas as mudanças relevantes deste pacote. O formato segue o
[Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o versionamento,
o [SemVer](https://semver.org/lang/pt-BR/).

## [Unreleased]

### Corrigido

- A suíte não alcança o Windows de quem a roda sob WSL. O `tests/conftest.py`
  tira os discos de `/mnt/` do `PATH` e põe substitutos no lugar de
  `shutdown.exe`, `rundll32.exe`, `powershell.exe` e `cmd.exe`, também para os
  exemplos da documentação, que rodam em subprocesso
  (`tests/test_windows_isolation.py`). Os testes que medem o Windows de verdade só
  rodam com `TEMPEST_HOSTBRIDGE_LIVE_WINDOWS=1`. O pacote publicado não muda.

## [0.1.0] — 2026-12-24

### Adicionado

- Pacote `tempest_hostbridge`: o núcleo sem framework de
  `tempest_fastapi_sdk.hostbridge` do `tempest-fastapi-sdk` 1.9.0 (issue
  [#1240](https://github.com/mauriciobenjamin700/tempest-fastapi-sdk/issues/1240)
  do SDK), com os mesmos nomes, assinaturas, validações de caminho, limites e
  recusas. Módulos `bridge`, `config`, `exceptions`, `paths`, `protocol`,
  `remote`, `schemas` e `shell`. Router, agente, settings e CLI ficaram no SDK.
- `HostBridgeError`, base de toda exceção do pacote, sobre o `TempestError` do
  `tempest-common`. `code`, `status_code` e mensagem de cada classe são os do
  SDK (`tests/hostbridge/test_exceptions.py`); uma subclasse registrada por
  `register_error_class` é a que sobe, com `message_key` e `message_params`.
- Extras `[pdf-read]` e `[pdf-layout]`, que delegam aos do `tempest-common`.
- Página [Segurança](docs/security.md): o que o pacote permite, o que recusa, o
  que não cobre e o que o operador restringe. Cada limite citado tem teste em
  `tests/hostbridge/test_security_posture.py`.
- Site bilíngue (PT-BR e EN-US).

### Corrigido

- `run_subprocess` (e `run_command`, `pick_file` e as ações de energia, que
  passam por ele) volta a respeitar o tempo limite quando o comando deixa um
  filho em segundo plano segurando a saída. Depois do `kill`, a espera pelo
  processo só terminava quando os pipes fechavam: com `timeout=1` e um
  `sleep 20` em segundo plano, a chamada levava 20 s. Agora a espera tem teto de
  2 s. O filho continua vivo, como antes
  (`test_the_timeout_holds_when_a_child_keeps_the_pipe_open`).
- `HostBridgeConfig` recusa `allowed_base_paths` que é uma string só ou que tem
  uma entrada vazia, e recusa limite menor que 1.
- Cancelar a chamada mata o processo iniciado, e o `wslpath` passa a ter tempo
  limite, como os outros.
- `write_text` codifica o texto antes de abrir o arquivo: um caractere que a
  codificação não tem deixa o arquivo como estava, em vez de vazio.
- `read_text` devolve a quebra de linha como está no disco (`\r\n` não vira
  `\n`).
- `delete` num link simbólico apaga o link, não o alvo. Espaço no começo ou no
  fim do caminho faz parte do nome.
- Escrever num FIFO, socket ou dispositivo é `InvalidHostPathError`; antes, a
  chamada ficava presa até alguém abrir a outra ponta.
- `list_dir`, `write_text`, `delete` e a leitura do PDF saem do event loop.
- `pick_file` e `host_info` leem acento: o script do PowerShell escreve UTF-8 em
  vez da página de código do console.
- Byte NUL no caminho e `~` de usuário inexistente são `InvalidHostPathError`;
  processo que o sistema se recusa a iniciar (linha de comando longa demais) é
  `HostCommandError`; resposta do agente que não é a esperada (um proxy
  devolvendo HTML com `200`) é `HostBridgeRemoteError`.
- `read_pdf` sem o extra diz qual extra **deste** pacote instalar.
