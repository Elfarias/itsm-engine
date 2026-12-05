# 6. Referência da API

Todas as rotas, o que enviar e o que cada resposta significa. O jeito mais
fácil de testar é pela página **<http://127.0.0.1:8000/docs>** (veja o
[tutorial](03-tutorial.md)). Os exemplos abaixo usam PowerShell; os
equivalentes com `curl` estão no tutorial.

| Rota | O que faz |
| --- | --- |
| `POST /tickets` | Cria um chamado |
| `GET /tickets/{id}` | Consulta um chamado |
| `POST /tickets/{id}/interpretation` | Pede à IA uma sugestão de fatos (nada é gravado) |
| `POST /tickets/{id}/triage` | Aplica as regras e define prioridade e equipe |

## 6.1 Criar e consultar um chamado

```powershell
$ticket = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/tickets" `
  -ContentType "application/json" `
  -Body '{"description":"Falha no endpoint"}'

Invoke-RestMethod -Uri "http://127.0.0.1:8000/tickets/$($ticket.id)"
```

A descrição deve ter de 1 a 4000 caracteres e não pode ser só espaços. A
resposta `201` traz `id`, `description`, `status` (`NOVO`) e `created_at`.

| Resposta | Quando |
| --- | --- |
| `201` | Chamado criado |
| `404` | Chamado inexistente (na consulta) |
| `422` | Descrição vazia, longa demais ou campo desconhecido |
| `503` | Banco indisponível |

## 6.2 Interpretação pela IA

Configure `OPENROUTER_API_KEY` e `OPENROUTER_MODEL` no `.env` (nunca na
requisição). Com um chamado criado, peça a proposta sem enviar corpo:

```powershell
$proposal = Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/tickets/$($ticket.id)/interpretation"
```

**O que vai para a IA:** somente a descrição já persistida do chamado. O provedor não
recebe o ID, outros campos, o catálogo nem a KEDB.

**O que volta:** candidatos em texto para serviço e ativo, impacto,
urgência, sintomas, evidências, informações ausentes, incertezas, um
resumo técnico e o bloco `kedb`, com os erros conhecidos que coincidiram
e suas soluções de contorno. Campos que a IA não conseguiu determinar
vêm nulos.

**O que não acontece:** a proposta não é persistida, não muda o estado nem a
revisão do chamado, não entra na auditoria e não calcula prioridade nem
equipe. Depois de revisar, confirme os fatos em
`POST /tickets/{ticket_id}/triage` ([6.3](#63-triagem-determinística)).

| Resposta | Quando |
| --- | --- |
| `200` | Proposta gerada |
| `404` | Chamado inexistente |
| `502` | A IA respondeu fora do formato exigido |
| `503` | Configuração ausente, provedor fora do ar, tempo esgotado (30 s) ou limite de uso |

Não há nova tentativa automática. Se só a consulta à KEDB falhar, a
proposta volta mesmo assim, com `kedb.status` igual a `UNAVAILABLE`.

> A rota não tem autenticação. Use-a apenas com o servidor em
> `127.0.0.1`; não a exponha à rede.

## 6.3 Triagem determinística

Envie os fatos confirmados, com os IDs do catálogo:

```powershell
$body = @{
  expected_revision = 0
  facts = @{
    service_id = "service-endpoint"
    asset_id   = "asset-laptop-001"
    impact     = "ALTO"
    urgency    = "ALTA"
  }
} | ConvertTo-Json -Depth 3

Invoke-RestMethod -Method Post `
  -Uri "http://127.0.0.1:8000/tickets/$($ticket.id)/triage" `
  -ContentType "application/json" `
  -Body $body
```

- `expected_revision` é a última revisão que você viu (começa em `0`).
  Ela impede que duas pessoas sobrescrevam o trabalho uma da outra.
- `facts` é o retrato **completo**: um campo omitido fica vazio, não
  herda o valor anterior.
- Impacto: `ALTO`, `MEDIO`, `BAIXO`. Urgência: `ALTA`, `MEDIA`, `BAIXA`.

| Resposta | Quando |
| --- | --- |
| `200` + `EM_TRIAGEM` | Fatos completos e consistentes: vem com `priority` e `target_team` |
| `200` + `PENDENTE_INFORMACAO` | Falta algum fato, ou o ativo não pertence ao serviço |
| `404` | Chamado não existe |
| `409` | Revisão desatualizada, ou chamado já triado recebendo fatos diferentes |
| `422` | Corpo inválido, valor fora da lista ou serviço/ativo inexistente no catálogo |
| `503` | Banco indisponível ou nenhum catálogo ativo |

**Matriz de prioridade**

| Impacto \ Urgência | ALTA | MEDIA | BAIXA |
| --- | --- | --- | --- |
| **ALTO** | P1 | P2 | P2 |
| **MEDIO** | P2 | P3 | P3 |
| **BAIXO** | P3 | P4 | P4 |

A equipe vem do mapeamento serviço → equipe do catálogo ativo; quem chama
a API não escolhe a equipe.

## 6.4 Estados do chamado

| Estado | Significado | Usado na v0.1? |
| --- | --- | --- |
| `NOVO` | Criado, ainda sem triagem | Sim |
| `EM_TRIAGEM` | Triado: tem prioridade e equipe | Sim |
| `PENDENTE_INFORMACAO` | Faltam dados para decidir | Sim |
| `CLASSIFICADO` | Resultado enviado a um ITSM externo | Reservado ([ROADMAP](../ROADMAP.md)) |
| `ERRO_INTEGRACAO` | Falha ao enviar ao ITSM externo | Reservado ([ROADMAP](../ROADMAP.md)) |
