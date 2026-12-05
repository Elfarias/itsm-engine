# ITSM Agent

**Triagem de chamados de TI em que a IA sugere e regras claras decidem.**

> **Versão 0.1 — concluída e verificada.** Funciona localmente, com
> dados de exemplo. A evolução (integração com GLPI e ServiceNow,
> roteamento pelo CMDB etc.) está planejada no [ROADMAP.md](ROADMAP.md).

## O problema em 1 minuto

Quando algo de TI quebra, alguém abre um **chamado**. Antes de um técnico
começar a resolver, outra pessoa precisa fazer a **triagem**: entender o
texto, descobrir qual serviço foi afetado, decidir a **prioridade**
(P1 crítico … P4 baixo) e mandar para a **equipe certa**.

Feita à mão, a triagem é **lenta** (o chamado espera na fila só para ser
classificado), **inconsistente** (cada analista decide de um jeito) e
**difícil de auditar** (ninguém sabe dizer depois por que virou P2).

Usar só uma IA também não serve: ela pode inventar dados, decidir de
forma imprevisível e ser manipulada pelo texto do chamado.

**A ideia do projeto é dividir o trabalho, como na triagem de um pronto-socorro:**

| Pronto-socorro | ITSM Agent |
| --- | --- |
| A enfermeira anota os sinais do paciente | A **IA** lê o texto e **sugere** os fatos (serviço, impacto, urgência) |
| O médico confirma | Uma **pessoa** (ou sistema) confirma os fatos |
| O **protocolo** define a cor da pulseira | **Regras fixas** definem a prioridade e a equipe |
| "Esse caso já vimos; o tratamento é X" | A **KEDB** (base de erros conhecidos) sugere uma solução de contorno |
| O prontuário registra tudo | A **auditoria** registra cada decisão |

Explicação completa: [docs/01-o-problema.md](docs/01-o-problema.md).

## O que a versão 0.1 faz

```text
 1. Criar chamado          POST /tickets
                              │  grava o chamado (estado NOVO) + auditoria
                              ▼
 2. Pedir sugestão à IA    POST /tickets/{id}/interpretation      (opcional)
                              │  a IA lê a descrição e sugere fatos;
                              │  a KEDB sugere erros conhecidos.
                              │  NADA é gravado: é só uma proposta.
                              ▼
    Uma pessoa revisa e confirma os fatos (IDs do catálogo)
                              │
                              ▼
 3. Fazer a triagem        POST /tickets/{id}/triage
                              │  regras calculam prioridade e equipe
                              ▼
    EM_TRIAGEM (com prioridade e equipe)  ou  PENDENTE_INFORMACAO (faltam dados)
```

Garantias: repetir a mesma requisição não duplica efeitos; duas pessoas
editando ao mesmo tempo recebem um conflito explícito (nada é
sobrescrito); toda decisão fica na auditoria, que a aplicação não
consegue apagar nem alterar.

## Instalação rápida

Pré-requisitos: [Docker Desktop](https://www.docker.com/products/docker-desktop/),
[Python 3.12+](https://www.python.org/downloads/) e Git.
Passo a passo detalhado, com o que fazer se der erro:
[docs/02-instalacao.md](docs/02-instalacao.md).

```powershell
git clone <url-do-repositório> itsm-engine
cd itsm-engine
Copy-Item .env.example .env          # depois edite as senhas no .env
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[test]"
.\start-dev.ps1                      # sobe o banco, cria as tabelas e inicia a API
```

Abra **<http://127.0.0.1:8000/docs>**: é uma página onde dá para testar
todas as rotas pelo navegador. O [tutorial guiado](docs/03-tutorial.md)
mostra o que fazer ali, passo a passo.

Para parar: `.\stop-dev.ps1`. Para rodar os testes: `.venv\Scripts\python.exe -m pytest`.

## Documentação

| Documento | Para quem | Conteúdo |
| --- | --- | --- |
| [docs/01-o-problema.md](docs/01-o-problema.md) | Todos | O que é triagem, por que é difícil, por que IA sozinha não basta |
| [docs/02-instalacao.md](docs/02-instalacao.md) | Quem vai instalar | Passo a passo para Windows, Linux e Mac |
| [docs/03-tutorial.md](docs/03-tutorial.md) | Quem quer aprender | Roteiro guiado de 20 minutos com 5 cenários |
| [docs/04-como-funciona.md](docs/04-como-funciona.md) | Quem vai mexer no código | Fluxo, regras, estados e onde fica cada coisa |
| [docs/05-adaptar-dados.md](docs/05-adaptar-dados.md) | Quem vai implantar | Trocar o catálogo e a KEDB pelos dados da empresa |
| [docs/glossario.md](docs/glossario.md) | Todos | Termos de ITSM em linguagem simples |
| [docs/problemas-comuns.md](docs/problemas-comuns.md) | Quem travou | Erros conhecidos e como resolver |
| [ROADMAP.md](ROADMAP.md) | Quem vai evoluir o projeto | Fases futuras com arquitetura, desenho e instruções |
| [docs/integracoes/](docs/integracoes/) | Quem vai integrar | Guias verificados para GLPI e ServiceNow |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Referência técnica | Arquitetura detalhada, estados, resiliência e segurança |
| [PROJECT.md](PROJECT.md) | Referência | Escopo, requisitos e entregas verificadas |
| [TECHNOLOGY-STACK.md](TECHNOLOGY-STACK.md) | Referência | Tecnologias e justificativas |

## Uso da API

Os exemplos usam PowerShell. Em Linux/Mac, os equivalentes com `curl`
estão no [tutorial](docs/03-tutorial.md). O jeito mais fácil, porém, é
usar a página **<http://127.0.0.1:8000/docs>**.

### Criar e consultar um chamado

```powershell
$ticket = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/tickets" `
  -ContentType "application/json" `
  -Body '{"description":"Falha no endpoint"}'

Invoke-RestMethod -Uri "http://127.0.0.1:8000/tickets/$($ticket.id)"
```

A descrição deve ter de 1 a 4000 caracteres e não pode ser só espaços. A
resposta `201` traz `id`, `description`, `status` (`NOVO`) e
`created_at`. A consulta retorna `404` para chamado inexistente e `503`
se o banco estiver indisponível.

## Interpretação local por LLM

Configure `OPENROUTER_API_KEY` e `OPENROUTER_MODEL` no arquivo `.env`.
Esses valores não devem ser incluídos na requisição. Com um chamado já
criado, solicite uma proposta sem enviar outro corpo ou uma descrição:

```powershell
$proposal = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/tickets/$($ticket.id)/interpretation"

$proposal
```

A API carrega a descrição já persistida e envia somente esse texto como dado
do chamado ao OpenRouter. O provedor não recebe o ID, outros campos do
chamado, dados do catálogo ou da KEDB. A resposta contém candidatos textuais de
serviço e ativo, impacto, urgência, sintomas, evidências, informações
ausentes, incertezas, resumo técnico e o bloco consultivo `kedb` com status e
correspondências determinísticas da base de erros conhecidos (com instruções de
contorno para avaliação do operador). Campos não determinados podem ficar
nulos.

A proposta serve para revisão; ela não é persistida, não muda o estado,
classificação, revisão ou auditoria do chamado e não calcula prioridade
nem equipe. Depois de revisar e resolver os fatos, solicite separadamente
a triagem determinística em `POST /tickets/{ticket_id}/triage`.

A rota é local e não exige autenticação. Use-a somente com o servidor
ligado a `127.0.0.1`; não a exponha à rede pública. Ela retorna `404`
para um chamado inexistente, `503` se a configuração estiver ausente ou
o provedor estiver indisponível, expirar ou limitar a chamada, e `502`
se a resposta do provedor for inválida. Não há retry automático. Se o
banco falhar apenas na consulta à KEDB, a proposta é retornada mesmo
assim, com `kedb.status` igual a `UNAVAILABLE`.

## Triagem determinística

Envie os fatos confirmados, usando os IDs do catálogo:

```powershell
$body = @{
  expected_revision = 0
  facts = @{
    service_id = "service-endpoint"
    asset_id = "asset-laptop-001"
    impact = "ALTO"
    urgency = "ALTA"
  }
} | ConvertTo-Json -Depth 3

Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/tickets/$($ticket.id)/triage" `
  -ContentType "application/json" `
  -Body $body
```

- `expected_revision` é a revisão que você viu por último (começa em `0`).
  Ela impede que duas pessoas sobrescrevam o trabalho uma da outra.
- `facts` é o retrato **completo**: um campo omitido fica vazio, não
  herda o valor anterior.
- Impacto: `ALTO`, `MEDIO`, `BAIXO`. Urgência: `ALTA`, `MEDIA`, `BAIXA`.

| Resposta | Quando |
| --- | --- |
| `200` + `EM_TRIAGEM` | Fatos completos e consistentes: vem com `priority` e `target_team` |
| `200` + `PENDENTE_INFORMACAO` | Falta algum fato, ou o ativo não pertence ao serviço |
| `404` | Chamado não existe |
| `422` | Corpo inválido, valor fora da lista ou serviço/ativo inexistente no catálogo |
| `409` | Revisão desatualizada, ou chamado já triado recebendo fatos diferentes |
| `503` | Banco indisponível ou nenhum catálogo ativo |

**Matriz de prioridade:**

| Impacto \ Urgência | ALTA | MEDIA | BAIXA |
| --- | --- | --- | --- |
| **ALTO** | P1 | P2 | P2 |
| **MEDIO** | P2 | P3 | P3 |
| **BAIXO** | P3 | P4 | P4 |

A equipe vem do mapeamento serviço → equipe do catálogo ativo; quem chama
não escolhe a equipe.

## Estados do chamado

| Estado | Significado | Usado na v0.1? |
| --- | --- | --- |
| `NOVO` | Chamado criado, ainda sem triagem | Sim |
| `EM_TRIAGEM` | Triado: tem prioridade e equipe | Sim |
| `PENDENTE_INFORMACAO` | Faltam dados para decidir | Sim |
| `CLASSIFICADO` | Resultado enviado a um ITSM externo | Reservado (ROADMAP) |
| `ERRO_INTEGRACAO` | Falha ao enviar ao ITSM externo | Reservado (ROADMAP) |

## Limitações da versão 0.1

- A KEDB só encontra resultados quando o texto sugerido pela IA coincide
  exatamente com o cadastrado.
- A sugestão da IA vem em texto ("VPN corporativa"); a tradução para os
  IDs do catálogo é manual.
- A equipe é escolhida só pelo serviço; ainda não há grupo responsável
  por ativo (CMDB) nem criticidade de serviço.
- A API é local (`127.0.0.1`), sem autenticação, e não se integra a
  ferramentas ITSM de mercado.
- Os dados de catálogo e KEDB são de exemplo.

Cada item tem uma evolução planejada no [ROADMAP.md](ROADMAP.md).

## Segurança

- O LLM recebe somente a descrição do chamado; não acessa o banco nem
  executa ações.
- O texto do chamado é tratado como dado não confiável (proteção contra
  *prompt injection*) e a resposta da IA é validada por schema.
- A aplicação usa uma role de banco com permissões mínimas: ela não pode
  alterar catálogos nem apagar ou editar a auditoria.
- `.env` fica fora do Git. Não reutilize as senhas de exemplo.
