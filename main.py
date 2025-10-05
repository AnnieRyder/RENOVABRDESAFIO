import time
import math
import requests
from concurrent.futures import ThreadPoolExecutor, as_completed
import matplotlib.pyplot as plt
from collections import defaultdict
import psycopg2
import os
os.makedirs("outputs", exist_ok=True) # cria diretório de outputs caso não exista

# URL da API
BASE = "https://dadosabertos.camara.leg.br/api/v2/"

# Dados para a conexão com o banco de dados

dbname="postgres"
user="postgres"
password="postgres"
host="127.0.0.1"
port=5432

# Função para buscar todos os deputados via API
def fetch_all_deputados():
    itens = 100  # número de itens por página
    pagina = 1
    todas = []   # lista acumulada de deputados
    while True:
        # Faz requisição para a API com paginação
        resp = safe_get(BASE + "deputados", params={
            "itens": itens,
            "pagina": pagina
        })
        j = resp.json()
        dados = j.get("dados", [])
        if not dados:
            break
        # Extrai apenas os campos de interesse
        todas.extend([{
            "UF": dep["siglaUf"],
            "id": dep["id"],
            "uri": dep["uri"],
            "nome": dep["nome"],
            "partido": dep["siglaPartido"]
        } for dep in dados])
        # Verifica se há próxima página
        links = j.get("links", [])
        next_exists = any(l.get("rel") == "next" for l in links)
        if not next_exists:
            break
        pagina += 1
    return todas

# Função para buscar despesas de um deputado em um ano específico
def fetch_despesas_dep(link, ano):
    itens = 100
    pagina = 1
    total = 0
    while True:
        # Faz requisição com paginação
        resp = safe_get(link, params={
            "itens": itens,
            "pagina": pagina,
            "ano": ano
        })
        j = resp.json()
        dados = j.get("dados", [])
        if not dados:
            break
        # Soma todos os valores líquidos das despesas
        total += sum(d.get("valorLiquido", 0) for d in dados)
        # Checa se existe próxima página
        links = j.get("links", [])
        next_exists = any(l.get("rel") == "next" for l in links)
        if not next_exists:
            break
        pagina += 1
    return total

# Função robusta para GET com retries e backoff linear
def safe_get(url, params=None, retries=3, backoff=1):
    for attempt in range(1, retries+1):
        try:
            # timeout=(5,30) significa 5s para conectar e 30s para resposta
            resp = requests.get(url, params=params, timeout=(5,30))
            # Trata erros de gateway (502, 503, 504)
            if resp.status_code in (502, 504, 503):
                raise requests.exceptions.HTTPError(f"Gateway error {resp.status_code}")
            resp.raise_for_status()
            return resp
        except Exception as e:
            print(f"Tentativa {attempt} falhou: {e}")
            if attempt < retries:
                sleep_time = backoff * attempt
                print(f"Tentando novamente em {sleep_time}s...")
                time.sleep(sleep_time)
            else:
                # Repassa a exceção se todas as tentativas falharem
                raise

if __name__ == "__main__":
    # Busca lista de todos deputados
    print("Buscando deputados...")
    all_deps = fetch_all_deputados()
    
    # Cria pool de threads para buscar despesas em paralelo
    print("Buscando despesas...")
    with ThreadPoolExecutor(max_workers=10) as executor:
        future_to_dep = {
            executor.submit(fetch_despesas_dep, dep["uri"] + "/despesas", 2025): dep
            for dep in all_deps
        }

        # Processa resultados conforme são concluídos
        for i, future in enumerate(as_completed(future_to_dep), 1):
            dep = future_to_dep[future]
            try:
                total = future.result()
                dep["despesaTotal"] = total
            except Exception as e:
                dep["despesaTotal"] = None
                print(f"Erro com {dep['nome']}: {e}")
            print(f"{i}/{len(all_deps)} concluídos")

    print("Inserindo em banco de dados...")

    # Conecta ao PostgreSQL
    conn = psycopg2.connect(
        dbname=dbname,
        user=user,
        password=password,
        host=host,
        port=port
    )
    cur = conn.cursor()

    # Cria tabela se não existir
    cur.execute("""
    CREATE TABLE IF NOT EXISTS deputados_despesas (
        id INT PRIMARY KEY,
        nome TEXT NOT NULL,
        partido TEXT,
        uf TEXT,
        despesa_total NUMERIC
    );
    """)

    # Insere ou atualiza dados de cada deputado
    for dep in all_deps:
        cur.execute("""
            INSERT INTO deputados_despesas (id, nome, partido, uf, despesa_total)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (id) DO UPDATE 
            SET nome = EXCLUDED.nome,
                partido = EXCLUDED.partido,
                uf = EXCLUDED.uf,
                despesa_total = EXCLUDED.despesa_total
        """, (dep["id"], dep["nome"], dep["partido"], dep["UF"], dep["despesaTotal"]))

    conn.commit()
    cur.close()
    conn.close()

    # Ordena deputados pelo total de despesas
    deps_ordem_despesa = sorted(all_deps, key=lambda d: d["despesaTotal"], reverse=True)
    top10 = deps_ordem_despesa[:10]

    # --- Gráfico Top 10 deputados ---
    nomes = [f"{d['nome']} ({d['partido']})" for d in top10]
    valores = [d['despesaTotal'] for d in top10]
    plt.figure(figsize=(10,6))
    bars = plt.barh(nomes, valores, color="steelblue")
    plt.xlabel("Despesas desde o começo de 2025 (R$)")
    plt.title("Top 10 Deputados com Maiores Gastos em 2025")
    plt.gca().invert_yaxis()  # inverte ordem para maior no topo
    for bar, valor in zip(bars, valores):
        plt.text(bar.get_width() + 500, bar.get_y() + bar.get_height()/2,
                 f"R$ {valor:,.0f}", va="center")
    plt.xlim(0, max(valores) * 1.2)
    plt.tight_layout()
    plt.savefig("outputs/top10_despesas.png", dpi=300)

    # --- Gráfico médias por partido ---
    somas = defaultdict(float)
    contagens = defaultdict(int)
    for d in all_deps:
        partido = d['partido']
        somas[partido] += d['despesaTotal']
        contagens[partido] += 1
    medias = {p: somas[p]/contagens[p] for p in somas}
    partidos_ordenados = sorted(medias.items(), key=lambda x: x[1])
    partidos = [p for p, _ in partidos_ordenados]
    valores_medias = [v for _, v in partidos_ordenados]

    plt.figure(figsize=(10,5))    
    bars2 = plt.barh(partidos, valores_medias, color="gold")
    plt.xlabel("Média de Despesas (R$)")
    plt.title("Média de Gastos de Deputados por Partido em 2025")
    for bar, valor in zip(bars2, valores_medias):
        plt.text(bar.get_width() + 500, bar.get_y() + bar.get_height()/2,
             f"R$ {valor:,.0f}", va="center")
    plt.xlim(0, max(valores_medias) * 1.2)
    plt.tight_layout()
    plt.savefig("outputs/media_por_partido.png", dpi=300)

    # --- Gráfico médias por UF ---
    somas_e = defaultdict(float)
    contagens_e = defaultdict(int)
    for d in all_deps:
        uf = d["UF"]
        somas_e[uf] += d['despesaTotal']
        contagens_e[uf] += 1
    medias_e = {e: somas_e[e]/contagens_e[e] for e in somas_e}
    estados_ordenados = sorted(medias_e.items(), key=lambda x: x[1])
    estados = [u for u,_ in estados_ordenados]
    valores_estados = [v for _, v in estados_ordenados]

    plt.figure(figsize=(10,7))
    bars3 = plt.barh(estados, valores_estados, color="darkgreen")
    plt.xlabel("Média de Despesas (R$)")
    plt.title("Média de Gastos de Deputados por UF em 2025")
    for bar, valor in zip(bars3, valores_estados):
        plt.text(bar.get_width() + 500, bar.get_y() + bar.get_height()/2,
             f"R$ {valor:,.0f}", va="center")
    plt.xlim(0, max(valores_estados) * 1.2)
    plt.tight_layout()
    plt.savefig("outputs/media_por_uf.png", dpi=300)


    # --- Gráfico de distribuição de despesas ---
    vals = [d["despesaTotal"] for d in all_deps if d["despesaTotal"] is not None]
    n = len(vals)
    media = sum(vals) / n
    variancia = sum((x - media)**2 for x in vals) / (n-1)  # amostral
    desvio = math.sqrt(variancia)
    
    plt.figure(figsize=(10,6))
    plt.hist(vals, bins=30, color="lightgreen", edgecolor="black")
    plt.axvline(media, color="red", linestyle="--", linewidth=2, label=f"Média: R$ {media:,.0f}")
    plt.axvline(media + desvio, color="orange", linestyle="--", linewidth=1, label=f"+1σ: R$ {media+desvio:,.0f}")
    plt.axvline(media - desvio, color="orange", linestyle="--", linewidth=1, label=f"-1σ: R$ {media-desvio:,.0f}")
    plt.xlabel("Despesa Total (R$)")
    plt.ylabel("Número de Deputados")
    plt.title("Distribuição das Despesas Totais dos Deputados em 2025")
    plt.legend()
    plt.tight_layout()
    plt.savefig("outputs/distribuicao_despesas.png", dpi=300)

    print("Mostrando figuras...")
    plt.show()
