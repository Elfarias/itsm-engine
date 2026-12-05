# 5. Adaptar o catálogo e a KEDB para os seus dados

> Os dados que vêm instalados são **de exemplo** (serviços "Synthetic ...").
> Este guia mostra como cadastrar os serviços, ativos, equipes e erros
> conhecidos da sua empresa **sem apagar o histórico**.

## 5.1 Regra de ouro: nunca editar, sempre criar uma nova versão

Cada chamado triado guarda a **versão do catálogo** que usou
(`catalog_version`). Se você alterar ou apagar a versão antiga, perde a
explicação das decisões passadas. O próprio banco impede isso: as chaves
estrangeiras usam `ON DELETE RESTRICT`.

O caminho correto é:

```text
catalog-v1 (ativo)  ──►  cria catalog-v2 (inativo)  ──►  ativa v2 e desativa v1
                         com os dados novos              na mesma transação
```

Toda mudança de dados é feita por uma **migração nova** em
`migrations/`, aplicada com `python -m app.migrate`. Assim a mudança fica
registrada no Git e é reproduzível em qualquer computador.

## 5.2 Passo a passo: novo catálogo

1. Crie o arquivo `migrations/004_catalog_v2.sql`. O número define a
   ordem, e o nome é livre.
2. Use este modelo, trocando os dados de exemplo pelos seus:

```sql
-- 1. Nova versão, ainda inativa
INSERT INTO catalog_versions (version_id, is_active) VALUES ('catalog-v2', FALSE);

-- 2. Serviços
INSERT INTO cmdb_services (version_id, service_id, name) VALUES
    ('catalog-v2', 'svc-vpn',      'Acesso remoto (VPN)'),
    ('catalog-v2', 'svc-erp-fiscal', 'ERP - Módulo fiscal'),
    ('catalog-v2', 'svc-estacao',  'Estações de trabalho');

-- 3. Equipes
INSERT INTO support_teams (version_id, team_id, name) VALUES
    ('catalog-v2', 'team-redes',    'Redes e Telecom'),
    ('catalog-v2', 'team-sistemas', 'Sistemas Corporativos'),
    ('catalog-v2', 'team-suporte',  'Suporte Local');

-- 4. Qual equipe atende cada serviço (exatamente uma por serviço)
INSERT INTO service_team_mappings (version_id, service_id, team_id) VALUES
    ('catalog-v2', 'svc-vpn',        'team-redes'),
    ('catalog-v2', 'svc-erp-fiscal', 'team-sistemas'),
    ('catalog-v2', 'svc-estacao',    'team-suporte');

-- 5. Ativos e o serviço de cada um
INSERT INTO cmdb_assets (version_id, asset_id, service_id, name) VALUES
    ('catalog-v2', 'fw-matriz-01',  'svc-vpn',        'Firewall/VPN da matriz'),
    ('catalog-v2', 'srv-erp-01',    'svc-erp-fiscal', 'Servidor de aplicação ERP'),
    ('catalog-v2', 'nb-fin-0042',   'svc-estacao',    'Notebook Financeiro 42');

-- 6. Troca da versão ativa: primeiro desativa, depois ativa
UPDATE catalog_versions SET is_active = FALSE WHERE is_active;
UPDATE catalog_versions SET is_active = TRUE  WHERE version_id = 'catalog-v2';
```

3. Aplique e confira:

```powershell
.venv\Scripts\python.exe -m app.migrate
docker compose exec postgres psql -U itsm_owner -d itsm -c "SELECT version_id, is_active FROM catalog_versions;"
```

**Esperado:** `catalog-v2` com `is_active = t` e as anteriores com `f`.
As próximas triagens já usam os novos IDs.

**Se der erro**, a migração inteira é desfeita, porque ela roda numa
única transação. Corrija o arquivo e rode de novo. Erros comuns:

- *duplicate key*: um ID repetido na mesma versão.
- *violates foreign key*: um mapeamento ou ativo aponta para um serviço
  ou equipe que não foi cadastrado na **mesma versão**.

## 5.3 Passo a passo: erros conhecidos (KEDB)

A KEDB não é versionada; novas entradas valem imediatamente. Crie, por
exemplo, `migrations/005_kedb_minha_empresa.sql`:

```sql
INSERT INTO kedb_entries (error_id, title, summary, service_candidate, symptoms, workaround) VALUES
(
    'KE-2027-001',
    'VPN recusa conexão após troca de senha',
    'O cliente VPN mantém a senha antiga em cache e o diretório bloqueia após 3 tentativas.',
    'vpn corporativa',
    ARRAY['falha de autenticacao', 'conta bloqueada', 'timeout vpn'],
    'Apagar a credencial salva no cliente VPN e aguardar 15 minutos pelo desbloqueio automático.'
);
```

**Importante:** escreva `service_candidate` e `symptoms` em **minúsculas,
sem acentos e com espaços simples**. A busca normaliza o texto que vem da
IA dessa forma e o compara **exatamente** com o que está cadastrado. Por
exemplo, `"Falha de Autenticação"` vindo da IA vira `falha de autenticacao`
e encontra a entrada acima.

Como a comparação é exata, cadastre **várias formas** do mesmo sintoma
(`timeout vpn`, `vpn timeout`, `vpn nao conecta`). A busca por
semelhança, que resolve isso, está planejada no [ROADMAP](../ROADMAP.md).

## 5.4 Mudar a matriz de prioridade

Na v0.1 a matriz está no código, em `app/triage/rules.py`
(`_PRIORITIES`). Para alterá-la:

1. Edite a tabela `_PRIORITIES`.
2. Atualize os testes em `tests/unit/test_triage_rules.py`.
3. Atualize as tabelas de matriz no `README.md` e no `ARCHITECTURE.md`.

A matriz configurável por versão de catálogo está no ROADMAP.

## 5.5 E os testes automatizados?

Os testes de integração aplicam **todas** as migrações num banco
temporário e esperam encontrar o catálogo de exemplo `catalog-v1`
**ativo**. Se você adicionar uma migração que ativa outro catálogo,
alguns testes vão falhar. Isso é esperado. Há duas saídas:

- **Demonstração com seus dados:** faça as migrações num *branch* Git
  separado (por exemplo `dados-empresa`) e ajuste nele os testes que
  citam os IDs de exemplo. O branch principal continua com os dados de
  exemplo e todos os testes passando.
- **Evolução do produto:** a importação de catálogo por CSV, prevista no
  ROADMAP, separa os dados de exemplo (usados pelos testes) dos dados
  reais, que deixam de exigir migração.
