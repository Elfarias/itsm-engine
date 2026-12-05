# Problemas comuns e soluções

Procure pela mensagem que apareceu (Ctrl+F).

## Instalação e inicialização

### "docker: command not found" / "docker não é reconhecido"

O Docker Desktop não está instalado ou não está aberto. Abra-o e espere
o ícone da baleia parar de animar. Depois rode o comando de novo.

### "error during connect" / "Cannot connect to the Docker daemon"

O Docker está instalado, mas o motor dele não está rodando. Abra o
Docker Desktop. No Windows, se ele pedir o WSL 2, siga as instruções e
reinicie o computador.

### "Bind for 127.0.0.1:55432 failed: port is already allocated"

Outro programa já usa a porta 55432. Troque `POSTGRES_PORT` no `.env`
(por exemplo, para `55433`) e **também** a porta dentro de `DATABASE_URL`.

### "Set POSTGRES_OWNER_PASSWORD in .env or the environment"

O arquivo `.env` não existe ou está sem as senhas. Veja a seção 2.3 da
[instalação](02-instalacao.md).

### "A execução de scripts foi desabilitada neste sistema" (start-dev.ps1)

Política de segurança do PowerShell. Rode:
`powershell -ExecutionPolicy Bypass -File .\start-dev.ps1`

### "DATABASE_URL não está configurada" (ao iniciar a API)

A API foi iniciada fora da pasta do projeto ou sem `.env`. Rode os
comandos **dentro** da pasta `itsm-engine` e confira se o `.env` existe.

### "requires a different Python" ao instalar

O Python é anterior à 3.12. Instale uma versão mais nova e recrie o
ambiente: apague a pasta `.venv` e repita a seção 2.4.

## Banco de dados e migrações

### "password authentication failed for user itsm_runtime"

A senha em `DATABASE_URL` é diferente de `POSTGRES_RUNTIME_PASSWORD`,
**ou** você mudou as senhas depois que o banco já tinha sido criado. As
senhas só são lidas na **primeira** vez que o banco sobe.

Solução (apaga os dados locais):

```powershell
docker compose down -v
.\start-dev.ps1
```

### "O banco já tem tabelas, mas não tem o controle de migrações"

O banco foi criado antes do `app/migrate.py` existir, com as migrações
aplicadas à mão. Recrie o banco de desenvolvimento com
`docker compose down -v` e inicie de novo. Isso apaga os dados locais.

### "não foi possível conectar ao PostgreSQL"

O container não está rodando. Confira com `docker compose ps`. Se ele
não aparecer como `healthy`, rode `docker compose up -d --wait` e veja
os logs com `docker compose logs postgres`.

### Erro numa migração que eu criei

A migração roda numa transação: se der erro, **nada** é gravado. Leia a
mensagem (geralmente *duplicate key* ou *foreign key*), corrija o
arquivo e rode `python -m app.migrate` de novo. Veja
[05-adaptar-dados.md](05-adaptar-dados.md).

## Uso da API

### A rota /interpretation responde 503

Faltam `OPENROUTER_API_KEY` ou `OPENROUTER_MODEL` no `.env`, a chave é
inválida, acabaram os créditos, o provedor está fora do ar ou o tempo
limite (30 s) foi atingido. Confira o `.env` e **reinicie a API**, porque
o `.env` só é lido na inicialização.

### A rota /interpretation responde 502

O modelo devolveu algo fora do formato exigido. Geralmente o modelo
escolhido não suporta saída estruturada (JSON Schema). Escolha outro no
OpenRouter.

### O bloco "kedb" vem com "matches": []

É o comportamento esperado quando o texto da IA não coincide exatamente
com o cadastrado. Veja a limitação descrita em
[05-adaptar-dados.md §5.3](05-adaptar-dados.md#53-passo-a-passo-erros-conhecidos-kedb).

### A triagem responde 409

- Você usou um `expected_revision` antigo: consulte o resultado da última
  triagem e use o `facts_revision` dele; ou
- o chamado já está `EM_TRIAGEM` e você mandou fatos diferentes, o que
  não é permitido na v0.1.

### A triagem responde 422 "Invalid triage facts"

O `service_id` ou o `asset_id` não existe no catálogo ativo. Os IDs de
exemplo estão no [tutorial](03-tutorial.md#30-como-usar-a-página-docs).

### A triagem responde 503 "Ticket triage unavailable"

O banco está fora do ar ou não há catálogo ativo. Confira
`docker compose ps` e a tabela `catalog_versions`.

## Testes

### Os testes de integração falham com erro de Docker

Eles precisam do Docker Desktop aberto, porque sobem um banco
temporário. Abra-o e rode de novo.

### Ficou um container "itsm-test-..." para trás

Acontece se os testes forem interrompidos no meio (Ctrl+C). Remova com:
`docker compose -p <nome-do-projeto> down -v`. O nome aparece em
`docker ps -a`.
