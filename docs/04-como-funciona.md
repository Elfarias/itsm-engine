# 4. Como funciona por dentro

> Para quem vai ler ou alterar o código. Pré-requisito: ter feito o
> [tutorial](03-tutorial.md). A referência técnica completa está em
> [ARCHITECTURE.md](../ARCHITECTURE.md).

## 4.1 Visão geral

```mermaid
flowchart LR
    C[Cliente<br/>navegador /docs, PowerShell, curl] -->|HTTP 127.0.0.1:8000| API

    subgraph APP[Aplicação Python - app/]
      API[Rotas FastAPI<br/>tickets/routes.py]
      TREPO[Repositório de chamados<br/>tickets/repository.py]
      INT[Interpretação<br/>triage/interpretation.py]
      OR[Cliente OpenRouter<br/>triage/openrouter_client.py]
      KEDB[Consulta KEDB<br/>triage/kedb_service.py]
      SVC[Serviço de triagem<br/>triage/service.py]
      RULES[Regras puras<br/>triage/rules.py]
      REPO[Repositório de triagem<br/>triage/repository.py]
    end

    API --> TREPO
    API --> INT --> OR -->|só a descrição| LLM[(OpenRouter)]
    API --> KEDB
    API --> SVC --> RULES
    SVC --> REPO

    TREPO --> DB[(PostgreSQL)]
    KEDB --> DB
    REPO --> DB
```

**Três ideias organizam o código:**

1. **Rotas finas.** `routes.py` só traduz HTTP: valida a entrada, chama
   um serviço e converte exceções em códigos (404, 409, 422, 503...).
2. **Regras puras.** `rules.py` não acessa banco nem rede. Recebe fatos e
   um catálogo e devolve uma decisão. Por isso é fácil de testar e de
   entender.
3. **Banco como guardião.** As permissões da role `itsm_runtime` e as
   *constraints* do PostgreSQL impedem estados inválidos mesmo se o
   código tiver um bug.

## 4.2 Fluxo 1: criar um chamado

```mermaid
sequenceDiagram
    participant C as Cliente
    participant R as routes.py
    participant T as tickets/repository.py
    participant DB as PostgreSQL
    C->>R: POST /tickets {description}
    R->>R: Pydantic valida (1..4000 chars, não vazio)
    R->>T: create_ticket()
    T->>DB: INSERT tickets (status NOVO)
    T->>DB: INSERT audit_events (TICKET_CREATED)
    Note over T,DB: mesma transação: ou grava os dois, ou nenhum
    T-->>R: chamado
    R-->>C: 201 {id, status: NOVO, ...}
```

## 4.3 Fluxo 2: interpretação (IA + KEDB)

```mermaid
sequenceDiagram
    participant C as Cliente
    participant R as routes.py
    participant I as interpretation.py
    participant O as openrouter_client.py
    participant K as kedb_service.py
    participant DB as PostgreSQL
    C->>R: POST /tickets/{id}/interpretation
    R->>DB: lê a descrição salva
    alt chamado não existe
        R-->>C: 404 (a IA nem é chamada)
    end
    R->>I: interpret_description(descrição)
    I->>O: instruções do sistema + descrição (mensagens separadas)
    O->>O: POST OpenRouter, timeout 30 s, JSON Schema estrito
    O-->>I: proposta validada pelo Pydantic
    I-->>R: proposta
    R->>K: lookup_kedb(serviço candidato, sintomas)
    K->>DB: busca por serviço; se não achar, por sintomas
    K-->>R: matches (ou UNAVAILABLE se o banco falhar)
    R-->>C: 200 proposta + kedb
    Note over R,DB: nenhuma escrita: chamado, revisão e auditoria intactos
```

Falhas: sem chave ou provedor fora do ar → `503`; resposta da IA fora do
schema → `502`. Não há nova tentativa automática.

## 4.4 Fluxo 3: triagem determinística

```mermaid
sequenceDiagram
    participant C as Cliente
    participant R as routes.py
    participant S as service.py
    participant DB as PostgreSQL
    participant RU as rules.py
    C->>R: POST /tickets/{id}/triage {expected_revision, facts}
    R->>S: evaluate_ticket()
    S->>DB: SELECT ... FOR UPDATE (trava o chamado)
    S->>S: confere estado e revisão (409 se conflitar)
    S->>DB: carrega o catálogo ativo
    S->>RU: evaluate_facts(fatos, catálogo)
    RU-->>S: decisão (EM_TRIAGEM ou PENDENTE_INFORMACAO)
    S->>DB: UPDATE tickets + INSERT audit_events
    Note over S,DB: mesma transação, revisão + 1
    S-->>R: resultado
    R-->>C: 200
```

### Como as regras decidem (`rules.py`)

```text
service_id informado e não existe no catálogo? ──────────► 422 (rejeita)
asset_id informado e não existe no catálogo?   ──────────► 422 (rejeita)
ativo pertence a OUTRO serviço?                ──────────► PENDENTE_INFORMACAO
falta service_id, impact ou urgency?           ──────────► PENDENTE_INFORMACAO
serviço sem equipe mapeada?                    ──────────► PENDENTE_INFORMACAO
caso contrário ──► EM_TRIAGEM
                   prioridade = matriz[impacto][urgência]
                   equipe     = service_team_mappings[serviço]
```

### Repetições e concorrência (`service.py`)

| Situação | Resultado |
| --- | --- |
| Chamado `EM_TRIAGEM` + fatos idênticos | Devolve o resultado salvo (repetição segura) |
| Chamado `EM_TRIAGEM` + fatos diferentes | `409` |
| `PENDENTE` + fatos idênticos + mesmo catálogo | Devolve o salvo, sem nova auditoria |
| `expected_revision` diferente da atual | `409` (alguém alterou antes) |
| Duas requisições ao mesmo tempo | A trava (`FOR UPDATE`) faz uma esperar a outra; a segunda recebe `409` |

## 4.5 Estados

```mermaid
stateDiagram-v2
    [*] --> NOVO: POST /tickets
    NOVO --> EM_TRIAGEM: fatos completos
    NOVO --> PENDENTE_INFORMACAO: fatos incompletos ou inconsistentes
    PENDENTE_INFORMACAO --> PENDENTE_INFORMACAO: ainda incompletos
    PENDENTE_INFORMACAO --> EM_TRIAGEM: completados
    EM_TRIAGEM --> CLASSIFICADO: (futuro) enviado ao ITSM
    EM_TRIAGEM --> ERRO_INTEGRACAO: (futuro) falha no envio
    ERRO_INTEGRACAO --> EM_TRIAGEM: (futuro) reprocessamento
```

## 4.6 Modelo de dados

```mermaid
erDiagram
    catalog_versions ||--o{ cmdb_services : contém
    catalog_versions ||--o{ support_teams : contém
    cmdb_services ||--o{ cmdb_assets : "tem ativos"
    cmdb_services ||--|| service_team_mappings : "atendido por"
    support_teams ||--o{ service_team_mappings : atende
    tickets ||--o{ audit_events : "histórico"
    tickets }o--o| cmdb_services : "service_id + catalog_version"
    tickets }o--o| cmdb_assets : "asset_id + catalog_version"
```

| Tabela | Papel | A aplicação pode... |
| --- | --- | --- |
| `tickets` | Chamado e seu último resultado de triagem | Ler, inserir, atualizar só as colunas de triagem |
| `audit_events` | Histórico imutável | Ler e inserir (**nunca** alterar ou apagar) |
| `catalog_versions` | Versões do catálogo; só uma ativa | Só ler |
| `cmdb_services`, `cmdb_assets` | Serviços e ativos de cada versão | Só ler |
| `support_teams`, `service_team_mappings` | Equipes e qual atende cada serviço | Só ler |
| `kedb_entries` | Erros conhecidos e soluções de contorno | Só ler |
| `schema_migrations` | Quais migrações já rodaram | Nada (só o dono do banco) |

**Por que o catálogo é versionado?** Cada chamado guarda o
`catalog_version` usado. Se amanhã o mapeamento mudar, ainda dá para
explicar por que o chamado de ontem foi para a equipe X.

## 4.7 Camadas de segurança

| Ameaça | Defesa | Onde |
| --- | --- | --- |
| Texto malicioso manipular a IA | Instruções e texto em mensagens separadas; o prompt manda ignorar comandos do texto | `interpretation.py` |
| IA devolver lixo ou inventar campos | JSON Schema estrito + Pydantic com `extra="forbid"` | `openrouter_client.py`, `interpretation_schemas.py` |
| IA decidir a prioridade | A proposta não tem campo de prioridade nem de equipe, e não grava nada | `interpretation_schemas.py` |
| Vazamento para o provedor de IA | Só a descrição é enviada: sem ID, catálogo ou KEDB | `openrouter_client.py` |
| Bug apagar ou alterar a auditoria | Role sem `UPDATE`/`DELETE` em `audit_events` | `migrations/001`, `002` |
| Acesso pela rede | Servidor e banco escutam só em `127.0.0.1` | `main.py`, `compose.yaml` |
| Configuração esquecida | A API se recusa a iniciar sem `DATABASE_URL` | `config.py` |

## 4.8 Mapa do repositório

```text
itsm-engine/
├── README.md                  Porta de entrada: o problema, a instalação rápida e o uso da API
├── ROADMAP.md                 Evolução planejada: fases, arquitetura e instruções
├── PROJECT.md                 Escopo, requisitos e painel das entregas verificadas
├── ARCHITECTURE.md            Referência técnica detalhada
├── TECHNOLOGY-STACK.md        Tecnologias escolhidas e por quê
├── IMPLEMENTATION-PLAN.md     Plano original do MVP (histórico; as fases futuras estão no ROADMAP)
│
├── app/                       CÓDIGO DA APLICAÇÃO
│   ├── main.py                Cria a API, valida a configuração e sobe o servidor em 127.0.0.1:8000
│   ├── config.py              Checagem das variáveis obrigatórias, com mensagem de ajuda
│   ├── migrate.py             Aplica migrations/*.sql uma única vez, em ordem
│   ├── tickets/
│   │   ├── routes.py          Todas as rotas HTTP e a tradução de erros em códigos
│   │   ├── repository.py      SQL de criar e consultar chamados (+ auditoria de criação)
│   │   └── schemas.py         Formatos de entrada/saída e a lista de estados
│   └── triage/
│       ├── service.py         Orquestra a triagem: trava, revisão, regras, gravação e auditoria
│       ├── rules.py           Regras puras: validação, matriz de prioridade e equipe
│       ├── repository.py      SQL da triagem: travar, ler catálogo, salvar, auditar
│       ├── schemas.py         Impacto, urgência, prioridade, fatos e erros de domínio
│       ├── api_schemas.py     Corpo da rota de triagem
│       ├── interpretation.py  Prompt do sistema (instruções para a IA)
│       ├── interpretation_schemas.py  Formato da proposta da IA
│       ├── openrouter_client.py       Chamada HTTP ao OpenRouter e validação da resposta
│       ├── kedb_service.py    Consulta à KEDB com degradação (UNAVAILABLE)
│       ├── kedb_repository.py SQL da KEDB: por serviço, depois por sintomas
│       ├── kedb_normalization.py      Minúsculas, sem acentos, espaços normalizados
│       └── kedb_schemas.py    Formato do resultado da KEDB
│
├── migrations/                ESTRUTURA E DADOS DO BANCO (aplicados por app/migrate.py)
│   ├── 001_tickets_and_audit.sql      Chamados, auditoria e permissões
│   ├── 002_ticket_triage_catalogs.sql Catálogo versionado de exemplo + colunas de triagem
│   └── 003_kedb_knowledge_base.sql    KEDB de exemplo
│
├── docker/postgres/init/001-roles.sql Cria a role itsm_runtime na 1ª subida do banco
├── compose.yaml               Define o container PostgreSQL (só em 127.0.0.1)
├── pyproject.toml             Dependências Python e configuração do pytest
├── .env.example               Modelo de configuração (copie para .env)
├── start-dev.ps1 / stop-dev.ps1   Atalhos para iniciar e parar no Windows
│
├── tests/
│   ├── unit/                  Testes sem banco: regras, schemas, cliente da IA, docs, config
│   └── integration/           Testes com PostgreSQL real e descartável (conftest.py sobe o container)
│
├── docs/                      DOCUMENTAÇÃO DIDÁTICA (esta pasta)
│   └── integracoes/           Guias verificados para GLPI e ServiceNow
│
├── .specs/features/           Evidências de cada entrega: spec, design, tarefas, provas e verificação
└── .claude/skills/            Ferramentas do assistente de IA usado no desenvolvimento (não são o produto)
```

### Onde mexer para...

| Quero... | Arquivo |
| --- | --- |
| Mudar a matriz de prioridade | `app/triage/rules.py` (`_PRIORITIES`) + testes em `tests/unit/test_triage_rules.py` |
| Mudar serviços, ativos, equipes ou KEDB | Nova migração em `migrations/`. Ver [05-adaptar-dados.md](05-adaptar-dados.md) |
| Mudar o que a IA extrai | `interpretation_schemas.py` + o prompt em `interpretation.py` |
| Trocar o provedor de IA | `openrouter_client.py`, mantendo a mesma função `request_interpretation` |
| Adicionar uma rota | `app/tickets/routes.py` + um teste em `tests/integration/` |

## 4.9 Como as entregas foram feitas

Cada funcionalidade seguiu um processo documentado em
`.specs/features/<nome>/`:

1. `spec.md`: requisitos testáveis.
2. `design.md`: como implementar (para as entregas maiores).
3. `tasks.md`: tarefas pequenas, cada uma com seu commit.
4. `proofs.md`: qual teste prova cada requisito.
5. `verification.md`: veredito de um verificador independente (`PASS`).

Use o mesmo processo nas fases do [ROADMAP](../ROADMAP.md).
