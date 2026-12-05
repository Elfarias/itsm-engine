<div align="center">

# ITSM Agent

**Triagem de chamados de TI em que a IA sugere e regras claras decidem.**

![Versão](https://img.shields.io/badge/versão-0.1-blue)
![Status](https://img.shields.io/badge/status-MVP%20verificado-brightgreen)
![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)
[![Licença: MIT](https://img.shields.io/badge/licença-MIT-yellow)](LICENSE)

[Começar](#-começar-em-5-minutos) ·
[Como funciona](#-como-funciona) ·
[Documentação](#-documentação) ·
[Roadmap](ROADMAP.md)

</div>

---

## 🎯 O problema

Quando algo de TI quebra, alguém abre um **chamado**. Antes de um técnico
começar a resolver, outra pessoa precisa fazer a **triagem**: entender o
texto, descobrir o serviço afetado, decidir a **prioridade** e escolher a
**equipe certa**.

Feita à mão, a triagem é **lenta**, **inconsistente** (cada analista decide
de um jeito) e **difícil de auditar**. Entregar tudo a uma IA também não
serve: ela pode inventar dados, decidir de forma imprevisível e ser
manipulada pelo próprio texto do chamado.

## 💡 A solução: dividir o trabalho, como num pronto-socorro

| No pronto-socorro | No ITSM Agent |
| --- | --- |
| A enfermeira anota os sinais do paciente | A **IA** lê o chamado e **sugere** serviço, impacto e urgência |
| O médico confirma | Uma **pessoa** revisa e confirma os fatos |
| O **protocolo** define a cor da pulseira | **Regras fixas** definem a prioridade (P1–P4) e a equipe |
| "Já vimos esse caso; o tratamento é X" | A **base de erros conhecidos** (KEDB) sugere uma solução de contorno |
| O prontuário registra tudo | A **auditoria** guarda cada decisão, e não pode ser apagada |

Resultado: a velocidade da IA **com** a previsibilidade de regras que
qualquer pessoa consegue ler e auditar.
[Entenda o problema em detalhes →](docs/01-o-problema.md)

## ✨ Destaques

- 🤖 **IA como assistente, não como juiz.** A sugestão da IA nunca é
  gravada nem decide sozinha.
- 📏 **Decisão determinística.** Os mesmos fatos sempre geram a mesma
  prioridade e a mesma equipe.
- 🧾 **Auditoria à prova de alteração.** A aplicação não tem permissão
  para editar nem apagar o histórico.
- 🔁 **Seguro contra cliques repetidos.** Repetir uma requisição não
  duplica efeitos.
- 👥 **Seguro contra edição simultânea.** Duas pessoas editando o mesmo
  chamado recebem um conflito explícito, e nada é sobrescrito.
- 🛡️ **Protegido contra *prompt injection*.** O texto do chamado é
  tratado como dado e a resposta da IA é validada por schema.
- 📚 **Catálogo versionado.** É possível saber qual versão das regras
  gerou cada decisão.

## 🔄 Como funciona

```mermaid
flowchart LR
    A([👤 Usuário abre<br/>o chamado]) --> B[POST /tickets<br/>estado NOVO]
    B --> C[POST /interpretation<br/>🤖 IA sugere fatos<br/>📚 KEDB sugere solução]
    C -. proposta,<br/>nada é gravado .-> D{👤 Pessoa<br/>confirma os fatos}
    B --> D
    D --> E[POST /triage<br/>📏 regras decidem]
    E -->|fatos completos| F([✅ EM_TRIAGEM<br/>prioridade + equipe])
    E -->|faltam dados| G([⏸️ PENDENTE_INFORMACAO])
```

A prioridade vem de uma matriz simples de **impacto × urgência**:

| Impacto \ Urgência | ALTA | MÉDIA | BAIXA |
| :--- | :---: | :---: | :---: |
| **ALTO** | 🔴 P1 | 🟠 P2 | 🟠 P2 |
| **MÉDIO** | 🟠 P2 | 🟡 P3 | 🟡 P3 |
| **BAIXO** | 🟡 P3 | 🟢 P4 | 🟢 P4 |

A equipe vem do catálogo: cada serviço tem um time responsável.
[Veja o funcionamento por dentro →](docs/04-como-funciona.md)

## 🚀 Começar em 5 minutos

**Você vai precisar de:** [Docker Desktop](https://www.docker.com/products/docker-desktop/),
[Python 3.12+](https://www.python.org/downloads/) e [Git](https://git-scm.com/).

```powershell
git clone https://github.com/Elfarias/itsm-engine.git
cd itsm-engine
Copy-Item .env.example .env        # edite as senhas dentro do .env
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[test]"
.\start-dev.ps1                    # sobe o banco, cria as tabelas e inicia a API
```

Pronto! Abra **<http://127.0.0.1:8000/docs>** e teste todas as rotas pelo
navegador.

> 🧭 **Primeira vez?** O [guia de instalação](docs/02-instalacao.md) explica
> cada passo (Windows, Linux e Mac) e o [tutorial](docs/03-tutorial.md) leva
> você por 7 cenários em 20 minutos.

<details>
<summary><b>Exemplo: um chamado do começo ao fim</b></summary>

```powershell
# 1. Criar o chamado
$ticket = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/tickets" `
  -ContentType "application/json" -Body '{"description":"Notebook não liga"}'

# 2. Fazer a triagem com os fatos confirmados
$body = @{
  expected_revision = 0
  facts = @{ service_id = "service-endpoint"; asset_id = "asset-laptop-001";
             impact = "ALTO"; urgency = "ALTA" }
} | ConvertTo-Json -Depth 3

Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/tickets/$($ticket.id)/triage" `
  -ContentType "application/json" -Body $body
```

Resposta (resumida):

```json
{
  "status": "EM_TRIAGEM",
  "priority": "P1",
  "target_team": "team-workplace",
  "catalog_version": "catalog-v1",
  "facts_revision": 1
}
```

Todas as rotas e códigos de resposta estão na
[referência da API](docs/06-referencia-api.md).

</details>

<details>
<summary><b>Comandos do dia a dia</b></summary>

| Para... | Rode |
| --- | --- |
| Iniciar banco e API | `.\start-dev.ps1` |
| Parar tudo | `.\stop-dev.ps1` |
| Rodar os testes | `.venv\Scripts\python.exe -m pytest` |
| Aplicar migrações novas | `.venv\Scripts\python.exe -m app.migrate` |
| Apagar o banco local e recomeçar | `docker compose down -v` |

</details>

## 📖 Documentação

| | Documento | Para quem |
| :---: | --- | --- |
| 🎯 | [O problema](docs/01-o-problema.md) | Todos: o que é triagem e por que a IA sozinha não basta |
| 🛠️ | [Instalação](docs/02-instalacao.md) | Quem vai instalar, passo a passo |
| 🎓 | [Tutorial](docs/03-tutorial.md) | Quem quer aprender usando: 7 cenários guiados |
| ⚙️ | [Como funciona](docs/04-como-funciona.md) | Quem vai mexer no código |
| 🗂️ | [Adaptar os dados](docs/05-adaptar-dados.md) | Quem vai usar o catálogo e a KEDB da empresa |
| 🔌 | [Referência da API](docs/06-referencia-api.md) | Quem vai chamar as rotas |
| 🔗 | [Integrações](docs/integracoes/) | Quem vai conectar ao GLPI ou ServiceNow |
| 🆘 | [Problemas comuns](docs/problemas-comuns.md) | Quem travou em algum erro |
| 📘 | [Glossário](docs/glossario.md) | Termos de ITSM em linguagem simples |
| 🏛️ | [Arquitetura](ARCHITECTURE.md) · [Escopo](PROJECT.md) · [Tecnologias](TECHNOLOGY-STACK.md) | Referência técnica |

## 🗺️ Roadmap

```mermaid
flowchart LR
    V01([v0.1 ✅]) --> F1[F1<br/>Instalação<br/>com 1 comando]
    F1 --> F2[F2<br/>Triagem<br/>assistida]
    F2 --> F3[F3<br/>Base de<br/>integração]
    F3 --> F4[F4<br/>GLPI e<br/>ServiceNow]
    F4 --> F5[F5<br/>Ciclo<br/>operacional]
    F4 --> F6[F6<br/>Autoatendimento<br/>com IA]
    F5 --> F7[F7<br/>Produção]
    F6 --> F7
```

Cada fase tem o problema que resolve, o desenho da arquitetura, o passo a
passo e o critério de "pronto". [Ver o roadmap completo →](ROADMAP.md)

## ⚠️ Limitações conhecidas da v0.1

- A KEDB só encontra erros cujo texto coincide **exatamente** com o sugerido pela IA.
- Traduzir a sugestão da IA ("VPN corporativa") para o ID do catálogo é manual.
- A equipe é escolhida só pelo serviço; ainda não há dono por ativo (CMDB) nem criticidade.
- Roda apenas localmente (`127.0.0.1`), sem autenticação e sem integração com ITSM de mercado.
- Catálogo e KEDB têm dados de exemplo.

Todas têm solução planejada no [roadmap](ROADMAP.md).

## 🧱 Tecnologias

**Python 3.12** · **FastAPI** · **Pydantic** · **PostgreSQL 17** ·
**psycopg 3** · **Docker Compose** · **OpenRouter** (acesso a vários
modelos de IA) · **pytest** com banco real em container.
Os motivos de cada escolha estão em [TECHNOLOGY-STACK.md](TECHNOLOGY-STACK.md).

## 🔒 Segurança

- A IA recebe **somente** a descrição do chamado; não acessa o banco nem executa ações.
- A aplicação usa um usuário de banco com permissões mínimas.
- Segredos ficam no `.env`, que está fora do Git. Não reutilize as senhas de exemplo.
- Não exponha a API à internet nesta versão.

## 📄 Licença

Distribuído sob a licença [MIT](LICENSE): você pode usar, copiar, modificar
e distribuir, desde que mantenha o aviso de copyright.
