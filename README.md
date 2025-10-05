# Projeto — Análise de Gastos de Deputados (Dados Abertos Câmara)

## Descrição
Script em Python que consulta a API de Dados Abertos da Câmara dos Deputados, coleta as despesas (`valorLiquido`) por deputado para um ano (ex.: 2025), persiste os resultados em um banco PostgreSQL e gera gráficos (Top10 por gasto, média por partido, média por UF e histograma de distribuição).

Fluxo principal:
1. Busca lista de deputados (paginação).
2. Para cada deputado, busca suas despesas no ano desejado (paginação) e soma `valorLiquido`.
3. Paraleliza buscas com `ThreadPoolExecutor`.
4. Persiste/atualiza resultados em uma tabela PostgreSQL.
5. Gera e mostra gráficos com `matplotlib`, e salva em `/outputs`.

---

## Estrutura sugerida do repositório
```
/renovabr-challenge/
  README.md
  LICENSE.md
  main.py
  requirements.txt
  outputs/
```

---

## Dependências (requirements.txt)
```
requests
matplotlib
psycopg2
```

---

## Instalação (ambiente virtual recomendado)

```bash
git clone <seu-repo>
cd renovabr-challenge

python3 -m venv .venv
source .venv/bin/activate  # Linux/macOS
# ou no Windows PowerShell
# .venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

---

## Configuração do Banco PostgreSQL

### Criar usuário e banco
```sql
CREATE USER renovabr WITH PASSWORD 'sua_senha_forte';
CREATE DATABASE renovabr OWNER renovabr;
GRANT ALL PRIVILEGES ON DATABASE renovabr TO renovabr;
```

### Acesso remoto
- Configure `postgresql.conf` (`listen_addresses='*'`)
- Configure `pg_hba.conf` para permitir acesso remoto
- Libere a porta `5432` no firewall, se necessário

---

## Configuração de conexão no script

### Opção A — editar diretamente
```python
dbname="postgres"
user="postgres"
password="postgres"
host="127.0.0.1"
port=5432
```

### Opção B — usar variáveis de ambiente
Substituir as linhas da opção A por:
```python
import os

dbname = os.getenv("DB_NAME", "postgres")
user = os.getenv("DB_USER", "postgres")
password = os.getenv("DB_PASS", "postgres")
host = os.getenv("DB_HOST", "127.0.0.1")
port = int(os.getenv("DB_PORT", 5432))
```

Terminal:
```bash
export DB_NAME=renovabr
export DB_USER=renovabr
export DB_PASS='sua_senha'
export DB_HOST='ip.do.servidor'
python main.py
```

---

## Como rodar

```bash
python main.py
```

O script:
- Busca e insere dados no banco
- Cria a tabela `deputados_despesas` se não existir
- Gera, exibe e salva gráficos com `matplotlib`

---

## Esquema da tabela

```sql
CREATE TABLE IF NOT EXISTS deputados_despesas (
    id INT PRIMARY KEY,
    nome TEXT NOT NULL,
    partido TEXT,
    uf TEXT,
    despesa_total NUMERIC
);
```

---

## Explicação resumida
- `safe_get`: GET com timeout e retry linear
- `fetch_all_deputados`: obtém todos os deputados (paginação)
- `fetch_despesas_dep`: soma despesas anuais (`valorLiquido`)
- `ThreadPoolExecutor`: paraleliza downloads
- `psycopg2`: salva dados no PostgreSQL
- `matplotlib`: gera 4 gráficos

---

## Boas práticas
- Use variáveis de ambiente para credenciais
- Reduza `max_workers` se tiver timeouts
- Evite exceder limites da API


---


## Licença e Créditos
- Dados: [Dados Abertos Câmara dos Deputados](https://dadosabertos.camara.leg.br/)
- Código: MIT License
