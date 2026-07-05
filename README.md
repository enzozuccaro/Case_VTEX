# Motor de Consolidação Cambial para Tesouraria

Serviço em Python que recebe uma lista de **exposições cambiais** (contas a pagar,
a receber e transferências intercompany em moeda estrangeira), busca cotações em
**duas fontes independentes** — **PTAX (Banco Central do Brasil)** e **Frankfurter
(referência do BCE)** — converte tudo para **BRL** pelas duas, e produz uma
**visão consolidada** com desvios, posição líquida e alertas.

---

## Jeito mais fácil (dois cliques)

**Pré-requisito:** ter o Python 3.11+ instalado no Windows.

Dê **dois cliques em `Abrir Dashboard.bat`**. Na primeira vez ele cria o ambiente
virtual (`venv`) e instala as dependências **sozinho**; depois abre o dashboard
numa janela nativa (sem navegador). Nas próximas vezes, abre direto.

> Todo o resto abaixo (comandos) é o mesmo, para quem prefere o terminal.

## Como rodar pelo terminal (< 5 minutos)

**Pré-requisito:** Python 3.11+ instalado. Tudo o mais é isolado num ambiente
virtual — **nada é instalado no seu Python global.**

### Windows (PowerShell)

```powershell
# 1. Criar o ambiente virtual na raiz do projeto
python -m venv venv

# 2. Instalar as dependências DENTRO do venv
venv\Scripts\python.exe -m pip install -r requirements.txt

# 3. Rodar os testes (não acessam a rede — usam dados simulados)
venv\Scripts\python.exe -m pytest

# 4. Rodar a aplicação em terminal (busca cotações reais nas duas APIs)
venv\Scripts\python.exe cli.py --live

# 5. OU abrir a interface gráfica (dashboard no navegador)
venv\Scripts\python.exe -m streamlit run app.py
```

### Linux / macOS

```bash
python3 -m venv venv
venv/bin/python -m pip install -r requirements.txt
venv/bin/python -m pytest
venv/bin/python cli.py --live
venv/bin/python -m streamlit run app.py
```

Pronto. Em terminal, o relatório sai na tela e um JSON de consolidação é salvo em
`output/`.

## Interface gráfica (Streamlit)

Duas formas de abrir:

```powershell
# Janela nativa (sem navegador) — igual ao "Abrir Dashboard.bat"
venv\Scripts\python.exe desktop.py

# OU no navegador
venv\Scripts\python.exe -m streamlit run app.py
```

A GUI tem **duas páginas** (navegação na barra lateral) e é só apresentação —
chama o mesmo `ConsolidationEngine` do core:

- **Exposições** — editor em tela cheia: adicionar (+), editar e remover linhas;
  `Salvar` grava de volta em `data/exposures.json`; IDs duplicados são detectados
  (mantém o primeiro). Tipo é dropdown; vencimento é seletor de data.
- **Dashboard** — KPIs (posição líquida PTAX/Frankfurter, diferença, alertas) e
  cinco abas:
  - **Por exposição** — taxa/tipo/BRL das **duas** fontes, desvio, vencimento e
    situação (vencida / a vencer); alertas em âmbar, fonte indisponível em vermelho.
  - **Consolidação** — por moeda e por natureza + gráfico de desvio % + posição líquida.
  - **Top 3 & Alertas**.
  - **Auditoria** — rastreabilidade: fonte, data solicitada, **data efetiva**,
    fallback, tipo de taxa, taxa e boletim (uma linha por conversão).
  - **Decisões** — o raciocínio financeiro.

Na barra lateral: **data de valoração** (padrão: último dia útil com cotação),
limites de alerta e seletor de tema (claro/escuro, cores VTEX).

---

## Uso da linha de comando

```powershell
# Valora TODAS as exposições no último dia útil disponível (padrão); usa cache
venv\Scripts\python.exe cli.py

# Força busca fresca nas APIs (ignora o cache na leitura) — "modo live"
venv\Scripts\python.exe cli.py --live

# Escolhe a DATA DE VALORAÇÃO (marca todas nesta data; ex.: fechamento de mês)
venv\Scripts\python.exe cli.py --date 2026-06-30

# Ajusta os limites de alerta (desvio % e desvio absoluto em BRL)
venv\Scripts\python.exe cli.py --alert-pct 1.0 --alert-abs 5000

# Usa outro arquivo de exposições
venv\Scripts\python.exe cli.py --input data/exposures.json
```

> O **modo live** (`--live`) ignora o cache e busca dados frescos nas duas APIs. O mesmo mecanismo também
> está disponível na GUI (checkbox "Modo live" na sidebar do Dashboard).

> **Dica de demonstração:** valorando na data **2026-06-05** (vencimento da fatura
> AWS: `cli.py --date 2026-06-05`), o maior desvio é o dessa exposição (~R$ 8.062 /
> 1,26%), abaixo dos limites padrão. Rode com `--alert-abs 5000` para ver a regra
> de alerta disparando nesse cenário.

---

## O que a solução entrega

- **Lista de exposições** com valor original, taxa aplicada e valor em BRL pelas duas fontes.
- **Comparação PTAX × Frankfurter** por posição (desvio absoluto e percentual; a **PTAX é a referência** do %).
- **Consolidação por moeda** e **posição por natureza** (payable / receivable / intercompany).
- **Posição líquida de caixa** (receivables − payables; **intercompany fica de fora** — movimentação interna).
- **Top 3** exposições com maior diferença financeira entre as fontes.
- **Alertas** configuráveis (desvio > 1,5% **ou** > BRL 10.000).
- **Data de valoração** escolhível (padrão: último dia útil publicado) — marca todas as exposições na mesma data.
- **Rastreabilidade** por conversão (fonte, data efetiva, tipo de taxa, fallback, boletim) — na aba Auditoria e no JSON.
- **Persistência** em `output/consolidation_<data>.json` e **cache** em `output/quote_cache.json`.

---

## Decisões financeiras

### Qual taxa do BCB em cada cenário?

| Natureza | Taxa PTAX | Por quê |
|---|---|---|
| **payable** | `cotacaoVenda` | Para pagar, a empresa **compra** a moeda do banco, que a vende pela cotação de **venda** (mais alta). Conservador do ponto de vista da **saída de caixa** — não subestima o passivo. |
| **receivable** | `cotacaoCompra` | Ao receber, a empresa **vende** a moeda ao banco, que a compra pela cotação de **compra** (mais baixa). Não superestima a **entrada de caixa**. |
| **intercompany** | `mid` (média) | Transferência interna não passa pelo mercado com spread; o ponto médio é a escolha neutra e defensável. |

### PTAX e Frankfurter são equivalentes? Não.

O desvio entre as duas **não é apenas diferença de mercado**. Ele é majoritariamente
**metodológico**:

1. **Bid/ask:** a PTAX tem compra e venda; a Frankfurter é **mid-market único** (sem spread). Parte do desvio observado é justamente esse spread ausente.
2. **Mercado de origem:** PTAX = interbancário **brasileiro**; Frankfurter/BCE = **europeu**.
3. **Momento do dia:** fechamento oficial da PTAX no Brasil vs. fixing das **16h CET** do BCE.

Por isso uma tesouraria **compara fontes**: a divergência vira uma **métrica de risco
de modelo**, não uma verdade única de mercado.

### Como evitamos resultados enganosos?

- **`Decimal`, nunca `float`** para dinheiro (sem erro de arredondamento acumulado).
- **Rastreabilidade total:** cada conversão registra fonte, tipo de taxa, taxa, data
  solicitada, **data efetiva** e se houve fallback.
- **Fallback rastreável:** sem cotação na data (fim de semana/feriado), retrocede-se
  para o último dia útil e isso fica **explícito** no resultado.
- **Falha isolada:** se uma fonte não tem a moeda (ex.: ARS na Frankfurter), a outra
  segue e o erro é registrado — nada é silenciosamente inventado.

---

## Arquitetura

```
fxcore/         # núcleo, sem nenhuma dependência de interface
  money         # Decimal e arredondamento
  models        # Exposure, Quote, Conversion, Report...
  clients/      # PTAX, Frankfurter e a camada HTTP (transport)
  cache         # cache de cotações + modo live
  converter     # seleção de taxa + conversão para BRL  (coração financeiro)
  consolidation # agregações (por moeda, por natureza, líquido, top 3)
  alerts        # regras de alerta
  engine        # orquestra tudo -> Report
  reporting     # Report -> JSON / texto
cli.py          # interface de terminal (argparse)  — casca sobre o core
app.py          # interface gráfica (Streamlit, 2 páginas) — casca sobre o core
desktop.py      # abre a GUI em janela nativa (pywebview)
runtime_paths.py# resolução de caminhos (dev e .exe empacotado)
tests/          # 38 testes, sem rede
```

**Princípio:** toda regra de negócio vive em `fxcore`. As duas interfaces — CLI e
GUI — apenas chamam `ConsolidationEngine.run(...)` e formatam o `Report`. A GUI foi
adicionada **sem tocar no core** — a prova de que a separação funciona.

---

## Testes

38 testes cobrindo as partes críticas — cálculo monetário, seleção de taxa,
parsing dos dois clientes (incluindo fim de semana e moeda ausente), consolidação,
alertas, cache e o motor ponta a ponta (com verificação de **idempotência**). Não
acessam a rede: usam um transporte HTTP simulado.

```powershell
venv\Scripts\python.exe -m pytest
```

---

## O que eu faria diferente com mais tempo (produção)

- **Calendário de feriados** (BR e zona do euro) para o fallback distinguir feriado de erro de dados, em vez de só retroceder dia a dia.
- **Persistência real** (banco/tabela de auditoria) em vez de arquivos JSON, com histórico versionado de cada consolidação.
- **Taxa operacional** (com spread comercial + IOF), além da taxa de referência, para separar "marcação" de "execução".
- **Isolar o spread:** reportar separadamente PTAX-mid × Frankfurter-mid (diferença de mercado "pura") e o custo do bid/ask, hoje embutidos no desvio.
- **Desvio líquido pela interseção:** comparar as duas fontes só nas exposições presentes em ambas (hoje uma moeda coberta por uma fonte e não pela outra pode distorcer a "diferença entre fontes" no líquido).
- **Observabilidade:** logs estruturados, métricas de latência/erro das APIs e retry com backoff exponencial.
- **Executável assinado:** o empacotamento em `.exe` funciona, mas o Windows (Smart App Control) bloqueia binário não assinado — em produção, assinar o código.

---

## Uso de IA generativa

O desenvolvimento usou IA generativa (Claude) como par de programação: estruturação
da arquitetura, geração de *boilerplate* dos clientes e da suíte de testes, e revisão.
As **decisões financeiras** (escolha de compra/venda por natureza, tratamento do
spread, política de fallback e arredondamento) foram tomadas e validadas manualmente.
