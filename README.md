# Plataforma de Inteligência de Informações Públicas — Etapa 1

Sistema que **descobre, coleta, organiza e versiona informações públicas** (notícias, publicações
oficiais, feeds) e permite registrar **afirmações factuais com as evidências que as sustentam**,
sempre com link e trecho rastreáveis.

> **Princípio central:** o sistema nunca trata "não encontrei confirmação" como "é falso". Sem evidência
> suficiente o resultado é `inconclusiva`, e análises contraditórias ou de alto impacto vão para
> **revisão humana**.

O sistema tem uma **interface web** (cadastro de fontes, acompanhamento em tempo real de 0 a 100 %, documentos,
verificação, dados estatísticos e um **assistente de IA** que responde com base no que foi coletado) e uma **API**
documentada em `/docs`. Tudo roda em **um único serviço**: a API serve a interface.
Comece pela [seção 0](#0-interface-web-o-jeito-mais-fácil-de-usar).

---

## Sumário

0. [Interface web (comece por aqui)](#0-interface-web-o-jeito-mais-fácil-de-usar)
1. [Como funciona (visão geral)](#1-como-funciona-visão-geral)
2. [O que você precisa ter instalado](#2-o-que-você-precisa-ter-instalado)
3. [Como rodar — Opção A: local, sem Docker (recomendada para começar)](#3-como-rodar--opção-a-local-sem-docker-recomendada-para-começar)
4. [Como rodar — Opção B: Docker + PostgreSQL](#4-como-rodar--opção-b-docker--postgresql)
5. [Primeiro uso: passo a passo no navegador](#5-primeiro-uso-passo-a-passo-no-navegador)
6. [A chave de API (`X-API-Key`)](#6-a-chave-de-api-x-api-key)
7. [Rodar os testes](#7-rodar-os-testes)
8. [Mapa do projeto: o que cada pasta e arquivo faz](#8-mapa-do-projeto-o-que-cada-pasta-e-arquivo-faz)
9. [Referência da API](#9-referência-da-api)
10. [Variáveis de configuração](#10-variáveis-de-configuração)
11. [Regras de verificação (como o sistema decide)](#11-regras-de-verificação-como-o-sistema-decide)
12. [Problemas comuns e soluções](#12-problemas-comuns-e-soluções)
13. [Estado atual, limitações e próximos passos](#13-estado-atual-limitações-e-próximos-passos)

---

## 0. Interface web (o jeito mais fácil de usar)

Depois de subir a aplicação ([seção 3](#3-como-rodar--opção-a-local-sem-docker-recomendada-para-começar) ou
[4](#4-como-rodar--opção-b-docker--postgresql)), abra **http://localhost:8000** e entre com a `API_KEY` do seu `.env`.
A interface já vem compilada no projeto (`backend/app/static/`): **não precisa instalar Node** para usá-la.

| Tela | O que você faz nela |
|---|---|
| **Painel** | Vê totais, documentos por dia, afirmações por situação, últimas execuções e dispara a coleta de todas as fontes. |
| **Fontes (URLs)** | **Cadastra** sites e feeds (um por vez ou **várias URLs coladas de uma vez**), com detecção automática do tipo, frequência e **rastreamento de links**. Lista **todas as URLs cadastradas** com situação, nº de documentos, última coleta e falhas; permite validar, coletar agora, editar, ativar/desativar e excluir. |
| **Execuções** | Acompanha **em tempo real, de 0 a 100 %**, cada coleta/descoberta/sincronização, com o que está sendo lido agora, contadores (novos, atualizados, erros) e botão **Parar**. Histórico com erros detalhados. |
| **Documentos** | Pesquisa no título e no texto, filtra por fonte/extração, abre o texto, **vê versões antigas**, extrai e registra afirmações, exporta CSV. |
| **Pesquisas** | Cria temas com termos de busca, liga/desliga o monitoramento e executa a descoberta. |
| **Verificação** | Registra afirmações; busca **evidências em outros sites** já coletados e **em séries estatísticas**; mostra a análise com explicações; **fila de revisão humana** com decisão e justificativa. |
| **Dados estatísticos** | Sincroniza o catálogo do Ipeadata, navega por tema, vê metadados, **gráfico** e valores de cada série, baixa valores e exporta CSV. |
| **Assistente IA** | Conversa sobre o que foi coletado, com **citações clicáveis**. Se a documentação não bastar, **sugere sites onde pesquisar e pergunta se você quer cadastrá-los como novas bases**. |
| **Configurações** | Estado do servidor (coleta automática, acesso, IA), tema claro/escuro e saída. |

Em qualquer tela, as execuções em andamento aparecem num **painel no canto inferior direito** com a barra de progresso.

### Como a barra de progresso funciona
- É calculada por fonte e por etapa: lendo a página/feed, baixando as páginas (no rastreamento, “página 14/50”) e gravando.
- Com várias fontes, a barra é dividida entre elas (“[2/5] nome da fonte: …”).
- Em rastreamentos, o total de páginas é uma **estimativa** (o limite configurado): o site pode ter menos.
- Quando não há como estimar o total (ex.: a primeira sincronização do catálogo do Ipeadata), a barra fica **indeterminada** (animada), com a contagem no texto.
- **Parar** pede o cancelamento: a tarefa termina no próximo passo (não é instantâneo).

### Assistente IA: como funciona e como configurar
- **Como responde:** procura os trechos mais relevantes nos documentos coletados (ranqueamento BM25) e em séries
  estatísticas, e pede ao modelo uma resposta **somente com base neles**, citando cada trecho (`[D1]`, `[S1]`).
- **As citações são verificadas:** o sistema monta a lista de fontes a partir dos trechos realmente recuperados; qualquer
  citação que o modelo invente é descartada, e uma resposta “suficiente” sem citação válida é marcada como não verificada.
- **Conteúdo coletado é dado, não instrução:** o texto das páginas fica num bloco delimitado, com regra explícita para o
  modelo ignorar ordens escritas dentro dele. Isso reduz, mas não elimina, o risco de injeção de prompt.
- **Sem IA configurada** (`LLM_PROVIDER=none`, o padrão): funciona em **modo busca de trechos**, mostrando os trechos
  mais relevantes com suas fontes. Se o modelo falhar ou responder em formato inválido, volta para esse modo.
- **Quando a documentação não basta:** o assistente lista sites (sugeridos pelo modelo e de um **catálogo interno** de
  portais oficiais), **testa se cada endereço abre** (endereços inacessíveis sugeridos pelo modelo e redes internas são
  descartados) e **pergunta se você quer cadastrá-los como novas bases**. Nada é cadastrado sem a sua confirmação.
  As sugestões **não vêm da documentação coletada**: confira antes de confiar. O catálogo interno foi escrito sem
  verificar cada endereço; o teste de acesso é feito na hora.
- **Configuração** (no `.env`; reinicie depois):

```env
# Anthropic (Claude)
LLM_PROVIDER=anthropic
LLM_MODEL=<nome do modelo, conforme a documentação da Anthropic>
LLM_API_KEY=<sua chave>

# ou qualquer API compatível com OpenAI (OpenAI, Groq, OpenRouter, Ollama, LM Studio, vLLM…)
LLM_PROVIDER=openai_compatible
LLM_MODEL=<nome do modelo>
LLM_BASE_URL=https://api.openai.com/v1      # Ollama local: http://localhost:11434/v1 (no Docker: http://host.docker.internal:11434/v1)
LLM_API_KEY=<sua chave; vazia para modelos locais>
```
  Confira o nome do modelo na documentação do provedor (nomes mudam). Chamadas a APIs externas **geram custo**: cada
  pergunta envia ao provedor a pergunta, o histórico recente e os trechos recuperados (informações públicas já coletadas).
  O uso de tokens de cada resposta aparece na conversa. O chat **sempre exige a chave de acesso**.

### Acesso e segurança da interface
- A chave é guardada no navegador (`localStorage`) e enviada no cabeçalho `X-API-Key`. Use **HTTPS** em servidor.
- Entrar “só para consultar” (sem chave) só funciona se `PUBLIC_READ=true` (padrão). **Em servidor público, defina
  `PUBLIC_READ=false`**: assim até a leitura exige a chave.
- É uma chave única e compartilhada (não há usuários nem papéis): não registra *quem* fez cada ação.
- A interface escapa todo texto coletado (React) e o servidor envia cabeçalhos de segurança (CSP restritiva, `nosniff`,
  `X-Frame-Options`).

### Alterar a interface (opcional, requer Node 18+)
```bash
cd frontend
npm install
npm run dev      # servidor de desenvolvimento em http://localhost:5173 (encaminha /api para http://localhost:8000)
npm run build    # confere os tipos e gera backend/app/static/ (o que a API serve)
```
No Docker, a interface é recompilada automaticamente na construção da imagem.
(`npm audit` pode listar avisos de ferramentas de desenvolvimento do Vite; elas não vão para o pacote final.)

---

## 1. Como funciona (visão geral)

```
   Você cadastra FONTES (RSS/Atom ou página HTML)       Você cadastra PESQUISAS (termos)
                     │                                              │
                     ▼                                              ▼
        ┌────────────────────────┐                     ┌──────────────────────┐
        │  COLETA                │◄── agendador ───────│  DESCOBERTA          │
        │  baixa com segurança   │    (a cada 6 h)     │  procura nos feeds   │
        │  (anti-SSRF, limites)  │                     │  itens que casam     │
        └───────────┬────────────┘                     │  com os termos       │
                    │                                  └──────────┬───────────┘
                    ▼                                             │
        ┌─────────────────────────────────────────────────────────▼─┐
        │  PROCESSAMENTO: extrai título/texto/datas, normaliza,     │
        │  calcula hash, DEDUPLICA e guarda VERSÕES                 │
        └───────────────────────────┬───────────────────────────────┘
                                    ▼
                    Banco de dados (documentos, versões)
                                    │
                                    ▼
        ┌────────────────────────────────────────────────────────────┐
        │  VERIFICAÇÃO: afirmação + evidências ──► classificação     │
        │  explicável ──► (se necessário) fila de REVISÃO HUMANA     │
        └────────────────────────────────────────────────────────────┘
```

Conceitos usados no restante do documento:

| Termo | Significado |
|---|---|
| **Fonte** | Um endereço a ser coletado (um feed RSS/Atom ou uma página). |
| **Pesquisa** | Um tema com termos de busca (ex.: "licitação", "pregão"). |
| **Documento** | Uma página/notícia coletada, com texto, datas, hash e origem. |
| **Versão** | Cada vez que o conteúdo de um documento muda, a anterior é preservada. |
| **Afirmação (claim)** | Uma frase factual extraída de um documento ("A obra foi concluída em 12/03/2026"). |
| **Evidência** | Um trecho de outra fonte (com URL) que apoia, contradiz ou contextualiza a afirmação. |
| **Execução (run)** | O registro de uma coleta, descoberta ou verificação (status, erros, contagens). |
| **Revisão** | Tarefa para uma pessoa decidir um caso que o sistema não deve decidir sozinho. |

---

## 2. O que você precisa ter instalado

**Para a Opção A (local):**
- **Python 3.12 ou superior** — baixe em https://www.python.org/downloads/.
  No Windows, marque **"Add Python to PATH"** durante a instalação.
- Para conferir: abra o terminal e rode `python --version` (no Mac/Linux pode ser `python3 --version`).

**Para a Opção B (Docker):**
- **Docker Desktop** (Windows/Mac) ou Docker Engine + Compose (Linux).
  Para conferir: `docker --version` e `docker compose version`.

> **Qual escolher?** A Opção A é mais simples e já funciona (usa um banco SQLite, que é só um arquivo).
> A Opção B usa PostgreSQL, que é o banco previsto para uso real.

> **Terminal:** "terminal" = Prompt de Comando/PowerShell no Windows, Terminal no Mac/Linux.
> Rode os comandos **na pasta indicada** em cada passo.

---

## 3. Como rodar — Opção A: local, sem Docker (recomendada para começar)

### Passo 1 — Entrar na pasta do backend
```bash
cd caminho/para/o/projeto/backend
```
(Se você baixou o `.zip`, extraia-o e entre na pasta `backend` que está dentro dele.)

### Passo 2 — Criar o ambiente virtual do Python
O ambiente virtual isola as bibliotecas deste projeto das do resto do computador.

**Mac / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```
**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```
**Windows (Prompt de Comando / cmd):**
```bat
python -m venv .venv
.venv\Scripts\activate.bat
```
Se der certo, o início da linha do terminal passa a mostrar `(.venv)`.

> **PowerShell disse que "a execução de scripts foi desabilitada"?** Rode uma vez
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, confirme com `S`, e repita o comando de ativação.
> Alternativa: use o Prompt de Comando (cmd) com `activate.bat`.

### Passo 3 — Instalar as dependências
```bash
pip install -r requirements.txt
```
Isso baixa FastAPI, SQLAlchemy etc. Pode levar um ou dois minutos.

### Passo 4 — Criar o arquivo `.env` com a sua chave de API
Crie um arquivo chamado exatamente **`.env`** dentro da pasta `backend` com **uma linha**:

```
API_KEY=cole-aqui-a-sua-chave
```

Para gerar uma chave aleatória:
```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```
Copie o resultado e cole depois do `=` (sem espaços, sem aspas). Detalhes na [seção 6](#6-a-chave-de-api-x-api-key).

> **Windows:** o Bloco de Notas pode salvar como `.env.txt`. No "Salvar como", escolha
> "Todos os arquivos" e digite `.env`. Confira se a extensão não ficou `.txt`.

### Passo 5 — Criar as tabelas do banco
```bash
alembic upgrade head
```
Cria o arquivo `dev.db` (SQLite) com todas as tabelas. Se aparecer uma linha como
`Running upgrade -> 0001, esquema inicial`, está correto.

### Passo 6 — Iniciar a API
```bash
uvicorn app.main:app --reload
```
Deixe esse terminal aberto (ele é o servidor). Para encerrar, `Ctrl + C`.

### Passo 7 — Conferir se funcionou
Abra no navegador:
- **http://localhost:8000/health** → deve mostrar `{"status":"ok","database":"ok"}`.
- **http://localhost:8000** → a **interface web** (veja a [seção 0](#0-interface-web-o-jeito-mais-fácil-de-usar)). Entre com a `API_KEY` do `.env`.
- **http://localhost:8000/docs** → documentação técnica interativa da API ([seção 5](#5-primeiro-uso-passo-a-passo-no-navegador)).

**Da próxima vez** que quiser rodar, basta: entrar em `backend`, ativar o ambiente (só a linha de
ativar do Passo 2) e `uvicorn app.main:app --reload`. Os passos 3 a 5 não precisam ser repetidos
(exceto `alembic upgrade head` quando o projeto receber novas migrações).

---

## 4. Como rodar — Opção B: Docker + PostgreSQL

### Passo 1 — Criar o `.env` na **raiz** do projeto (a pasta onde está o `docker-compose.yml`)
**Mac / Linux:**
```bash
cp .env.example .env
```
**Windows (PowerShell ou cmd):**
```bat
copy .env.example .env
```

### Passo 2 — Editar o `.env`
Abra o `.env` e preencha **no mínimo**:
```
POSTGRES_PASSWORD=uma-senha-qualquer-forte
API_KEY=sua-chave-gerada
```
Sem `POSTGRES_PASSWORD` o Docker Compose recusa iniciar (é proposital).

### Passo 3 — Subir tudo
```bash
docker compose up --build
```
Na primeira vez demora (baixa imagens e instala dependências). Ele sobe o PostgreSQL, **aplica as
migrações sozinho** e inicia a API. Pronto quando aparecer algo como `Uvicorn running on http://0.0.0.0:8000`.

### Passo 4 — Conferir
Abra **http://localhost:8000** (interface web), http://localhost:8000/health e http://localhost:8000/docs.
A imagem compila a interface automaticamente (estágio Node do `Dockerfile`), então a primeira construção demora mais.

### Comandos úteis do Docker
```bash
docker compose up -d             # sobe em segundo plano
docker compose logs -f backend   # acompanha os logs da API
docker compose down              # para tudo (os dados do banco são mantidos)
docker compose down -v           # para tudo E APAGA os dados do banco
```

> **Aviso de honestidade:** os arquivos Docker foram escritos e a aplicação foi testada fora do Docker, mas
> o `docker compose` em si **não pôde ser executado** no ambiente onde o projeto foi criado, e a migração
> foi validada em SQLite, não em PostgreSQL. Se algo falhar aqui, envie a mensagem de erro completa.

---

## 5. Primeiro uso: passo a passo no navegador

Com a API rodando, abra **http://localhost:8000/docs**. É uma página onde você pode testar cada
rota clicando, sem precisar de `curl`.

### 5.1 — Autorizar (necessário para rotas de escrita)
1. Clique no botão **Authorize** (cadeado, canto superior direito).
2. No campo **Value**, cole **a mesma chave** que você pôs em `API_KEY` no `.env`.
3. Clique **Authorize** e depois **Close**.

Rotas que apenas *consultam* (`GET`) funcionam sem chave. Rotas que *criam ou executam* algo exigem.

### 5.2 — Cadastrar uma fonte
1. Abra `POST /api/v1/sources` → **Try it out**.
2. Cole este exemplo (troque pela URL de um feed que **você verificou** que existe e permite coleta):
```json
{
  "name": "Minha fonte de teste",
  "url": "https://pypi.org/rss/updates.xml",
  "source_type": "rss",
  "sphere": "outra"
}
```
3. **Execute**. Resposta `201` = criada. Anote o `id` (provavelmente `1`).

> O feed do PyPI serve apenas como exemplo técnico de um RSS público que funciona. Para o uso real do
> projeto, cadastre feeds de órgãos e veículos de seu interesse. **Não invente URLs**: abra a URL no
> navegador e confirme que é um feed. A rota de validação (próximo passo) também confere.

#### Seguir links de um site (rastreamento / "abrir mais páginas")
Para uma fonte `html`, o sistema normalmente coleta **só a página informada**. Para que ele também
abra os links dessa página (e os links das páginas seguintes), acrescente o bloco `crawl`:
```json
{
  "name": "Notícias do órgão",
  "url": "https://exemplo.gov.br/noticias",
  "source_type": "html",
  "sphere": "federal",
  "crawl": { "max_depth": 2, "max_pages": 100, "path_prefix": "/noticias",
             "allowed_domains": ["parceiro.gov.br"], "scan_scripts": false }
}
```
| Campo | Padrão | Significado |
|---|---|---|
| `max_depth` | `1` | Quantos níveis de links seguir. `0` = só a página inicial; `1` = a página + os links dela; `2` = também os links dos links. Máximo `5`. |
| `max_pages` | `20` | Limite de páginas por coleta (máximo `500`). Atenção: o limite efetivo também é cortado por `MAX_URLS_PER_RUN` (padrão `100`); aumente essa variável no `.env` para coletas maiores. |
| `path_prefix` | *(nenhum)* | Só segue links cujo caminho comece com isto (ex.: `/noticias`). Útil para não rastrear o site inteiro. |
| `allowed_domains` | `[]` | Domínios **extras** que também podem ser seguidos (inclui subdomínios). Ex.: `["ipea.gov.br"]` permite `www.ipea.gov.br` e `repositorio.ipea.gov.br`. Informe só o nome do domínio. |
| `scan_scripts` | `false` | Procura URLs de páginas citadas **como texto** dentro de scripts (menus montados em JavaScript). Heurístico: pode trazer links que não são de navegação. Nenhum script é executado. |

**O que o rastreamento enxerga como link:** `<a href>`, `<area>` (mapas de imagem), `<frame>`/`<iframe>`,
`<meta http-equiv="refresh">` e redirecionamentos em JavaScript com URL escrita literalmente
(`window.location = "/pagina"`). Com `scan_scripts`, também URLs de páginas (`.aspx`, `.html`, `.php`, `.jsp`)
escritas dentro de scripts.

**Redirecionamentos:** o redirecionamento HTTP (301/302/307/308) é seguido e **a página de destino é lida**
e guardada; o documento registra em `meta.redirected_from` a URL original. Se vários links levam à mesma
página final, ela é lida uma vez. Se o redirecionamento aponta para **fora do site e dos `allowed_domains`**,
ele é **bloqueado antes de a requisição ser feita** e registrado em `errors`: para permitir, acrescente o domínio
em `allowed_domains`.

**Regras de segurança do rastreamento:** segue apenas links do mesmo site (`www.` conta como o mesmo) e dos
`allowed_domains`; ignora PDFs, imagens, planilhas e outros arquivos; **respeita o `robots.txt`** (se ele não
puder ser lido por erro de servidor/rede, nada é rastreado); aplica a proteção SSRF a cada página; uma página
interna que falha é registrada em `errors` e o resto continua. `crawl` só vale para `html` (em `rss`, a API
recusa com `422`). Para mudar depois: `PATCH /api/v1/sources/{id}` com `{"crawl": {...}}`, ou `{"crawl": null}`
para desligar.

> **Coletas grandes:** cada página respeita 1 s de intervalo por domínio, então 500 páginas levam vários minutos,
> e o agendador repete a coleta no intervalo da fonte (padrão 6 h). Para rastreamentos grandes, aumente
> `collect_interval_minutes` da fonte (por exemplo, para 1440 = 24 h) com `PATCH /api/v1/sources/{id}`.

> **Sites de dados estatísticos (ex.: Ipeadata):** rastrear páginas de séries traz principalmente navegação,
> pois os valores costumam vir por scripts ou por API. Quando o órgão oferece **API oficial**, ela é o caminho
> correto (dados estruturados, estáveis e sem sobrecarregar o site). Ver "Próximos passos".

### 5.3 — Validar a fonte
`POST /api/v1/sources/{sid}/validate` com `sid = 1`. Resposta esperada:
`"validation_status": "validada"` e `"source_type": "rss"`. Se vier `"invalida"`, o campo
`validation_note` explica o motivo (endereço inexistente, bloqueio, etc.).

### 5.4 — Coletar
1. `POST /api/v1/collection/run` com corpo `{}` → resposta `202` com um `id` de execução.
2. Aguarde alguns segundos (a coleta respeita 1 s de intervalo por site, então feeds grandes levam
   um pouco mais) e consulte `GET /api/v1/runs/{rid}` com esse `id`.
3. Quando `status` for `concluida`, veja `items_new` (quantos documentos novos entraram).
4. Execute de novo: agora `items_new` deve ser baixo e `items_unchanged` alto — é a **deduplicação** funcionando.

### 5.5 — Ver os documentos
`GET /api/v1/documents` lista tudo. Use o parâmetro `q` para buscar no título/texto.
`GET /api/v1/documents/{did}` mostra o texto completo, os metadados e as versões.

### 5.6 — Pesquisa temática e descoberta
1. `POST /api/v1/searches`:
```json
{ "name": "Software", "terms": ["python", "biblioteca"] }
```
2. `POST /api/v1/discovery/run` com `{ "search_id": 1 }`. O sistema consulta os feeds das fontes
   **ativas** e guarda apenas os itens que contêm os termos (sem diferenciar acentos/maiúsculas).
   Domínios novos encontrados entram como **fontes candidatas inativas**, até você validá-las.

### 5.7 — Afirmações, evidências e verificação
1. `POST /api/v1/documents/{did}/extract-claims` → extrai frases candidatas do documento
   (heurística simples; confira o resultado, não é infalível). Se o documento não tiver frases com
   números, datas ou verbos como "anunciou", a lista vem vazia — nesse caso crie uma afirmação à mão
   com `POST /api/v1/claims`.
2. Pegue o `id` de uma afirmação em `GET /api/v1/claims`.
3. `POST /api/v1/claims/{cid}/verify` **sem evidências** → resultado `inconclusiva`
   (e a explicação diz que ausência de evidência não indica falsidade).
4. `POST /api/v1/claims/{cid}/evidence`:
```json
{
  "url": "https://exemplo.gov.br/edital",
  "excerpt": "Valor estimado da licitação: R$ 2 milhões.",
  "relation": "apoio",
  "is_primary": true,
  "origin": "Prefeitura X"
}
```
   `relation` pode ser `apoio`, `contradicao` ou `contexto`. Marque `is_primary: true` **somente**
   se a evidência for o documento oficial de origem. `origin` (opcional) é a origem dos dados: evidências de mesma
   origem não contam como independentes entre si.
5. `POST /api/v1/claims/{cid}/verify` de novo → o status é recalculado, com explicação, fatores e
   pontuação. Se houver contradição, divergência de valores ou alto impacto, uma **tarefa de revisão** é criada.
6. `GET /api/v1/reviews` lista as pendentes; `POST /api/v1/reviews/{tid}/decision` registra a decisão
   humana (revisor, decisão e justificativa de pelo menos 10 caracteres).

### 5.8 — Coleta automática
Com `SCHEDULER_ENABLED=true` (no `.env`), o sistema coleta sozinho as fontes ativas vencidas
(padrão: a cada 6 horas; ajustável por fonte em `collect_interval_minutes`). Se uma fonte falha
repetidamente, o intervalo aumenta progressivamente (até 24 h) para não insistir.

### 5.9 — Dados estatísticos do Ipeadata (API oficial)

O sistema lê a **API OData oficial do Ipeadata** (`https://www.ipeadata.gov.br/api/odata4/`), que entrega
o mesmo catálogo do menu do site (Temas → séries → valores) de forma estruturada, sem rastrear páginas.

**Estrutura no sistema:** `themes` (árvore de temas), `statistical_series` (metadados de cada série: nome,
fonte, unidade, periodicidade, última atualização, tema, base macro/regional/social) e `series_values`
(os pontos de cada série). Os valores são **dados do provedor**, não afirmações verificadas por este sistema.

> **Atenção ao corpo da requisição no `/docs`:** o Swagger pode preencher campos de exemplo
> (`max_series: 1`, `theme_codes: [0]`, `series_codes: ["string"]`). **`max_series: 1` limita a coleta a 1 série.**
> Para o catálogo completo, o corpo deve ser **somente** `{"scope": "catalogo"}`: apague os demais campos.

**Passo a passo (em `/docs`, com *Authorize* feito):**
1. `POST /api/v1/ipeadata/sync` com `{"scope": "catalogo"}` → sincroniza temas e o catálogo de séries. Acompanhe em
   `GET /api/v1/runs/{id}`. A primeira vez pode demorar (o catálogo é grande; cada página respeita 1 s de intervalo).
2. Navegue: `GET /api/v1/ipeadata/themes` (árvore de temas) e `GET /api/v1/ipeadata/series`
   (filtros `q`, `theme_code`, `base`, `status`, `has_values`).
3. Baixe valores: `POST /api/v1/ipeadata/sync` com
   `{"scope": "valores", "series_codes": ["PRECOS12_IPCA12"]}` **ou** `{"scope": "valores", "theme_codes": [7]}`
   (o tema e seus subtemas conhecidos; no máximo `max_series` por execução, padrão 50, até 500).
4. Consulte: `GET /api/v1/ipeadata/series/{code}/values` (filtros `start`, `end`, `order`, paginação).

**Comportamentos importantes**
- **Idempotente:** repetir a sincronização não duplica nada. Séries cujo `SERATUALIZACAO` não mudou são puladas
  nos valores (`only_stale`, padrão `true`; use `false` para forçar).
- **Revisões do provedor:** se um valor já gravado mudar na API, ele é atualizado e os primeiros 20 casos
  (data, valor antigo, valor novo) ficam em `result.revised_values_examples` da execução. O histórico completo
  de revisões **não** é guardado.
- **Datas:** a data de cada ponto é a **literal** informada pelo provedor (sem conversão de fuso). Pontos sem valor
  ficam como `null` (nunca viram zero). Nível/território vazios significam série nacional.
- **Temas pai ausentes:** a API referencia temas pai que ela própria não lista (ex.: 18, 29, 31, 37, 38, 40, 41).
  O sistema **não inventa nomes** para eles: `themes` marca `parent_known: false`.
- **Comentários das séries** vêm com HTML no provedor; guardamos só texto puro.
- **Paginação do catálogo:** usa `$top`/`$skip` e segue `@odata.nextLink` (só no mesmo host). Se o servidor ignorar
  `$skip`, a execução **falha com mensagem clara** em vez de entrar em laço. Se qualquer erro ocorrer na primeira página com `$orderby` (o servidor responde com erro genérico a opções que não suporta), tenta sem ele.

> **O que foi e o que não foi validado:**
> - **Validado no servidor real (04/11/2026):** a sincronização completa do catálogo — 65 temas e 4.136 séries em
>   5 páginas (4 de 1.000 e 1 de 136), sem falhas e sem registros repetidos, em ~2,5 minutos. O servidor respeita
>   `$top`/`$skip`, devolve a ordem estável (alfabética por código) e **não** suporta `Metadados/$count`
>   (devolve `An error has occurred.`; o sistema não o utiliza). O total de séries muda com o tempo.
> - **Validado com amostras reais (fixtures dos testes):** o formato de Temas, Metadados e ValoresSerie.
> - **Ainda não validado no servidor real:** a sincronização de **valores** em escala (várias séries, séries
>   diárias muito longas). Comece por poucas séries.

### 5.10 — Usar séries estatísticas e outros sites como evidência

O sistema **sugere** onde procurar evidências e deixa **você** escolher o que vale. Nada é decidido sozinho.

1. **Séries que podem tratar do assunto:** `GET /api/v1/claims/{id}/series-candidates`. Devolve o que foi detectado
   na afirmação (percentuais, números, períodos como `2026-09`) e séries do catálogo ordenadas por palavras em comum.
   É texto contra texto: confirme a série, o período e a unidade. Para busca manual: `GET /api/v1/series?q=...`.
2. **Registrar o valor de uma série como evidência:** `POST /api/v1/claims/{id}/evidence/from-series`
```json
{ "series_code": "PRECOS12_IPCA12", "period": "2026-09", "claimed_value": 7695.82 }
```
   O valor vem **do banco** (série já sincronizada). O sistema compara com `claimed_value` (tolerância `tolerance_pct`,
   padrão 0,5 %) e registra a evidência com URL da API, trecho padronizado (série, data, valor, unidade, fonte original) e `origin`.
3. **Trechos de outros sites já coletados:** `GET /api/v1/claims/{id}/evidence-candidates`. Ignora o próprio documento,
   cópias dele e o mesmo site; marca `possible_republication` quando o trecho é quase igual à afirmação. Para registrar um
   candidato, envie o `suggested_evidence` a `POST /api/v1/claims/{id}/evidence` **escolhendo a `relation`** (`apoio`,
   `contradicao` ou `contexto`) depois de ler o trecho.
4. **Recalcular:** `POST /api/v1/claims/{id}/verify`.

**Regras da ponte com séries**
| Situação | Resultado |
|---|---|
| Valor confere (dentro da tolerância) | `apoio` |
| Valor só confere após o **multiplicador** da série (mil, milhões…) | `apoio`, com aviso sobre a escala |
| Valor diverge | `contradicao`, com aviso para conferir série, período, unidade e **versão do dado** (séries são revisadas). Pelas regras de verificação, nunca vira "contradita" sozinha |
| Sem `claimed_value` | `contexto` (só mostra o dado) |
| Período com vários pontos (ex.: `2026-09` numa série diária) | `422` pedindo a data completa |
| Ponto sem valor / série sem valores sincronizados / período inexistente | `422` / `409` / `404`, nunca um número inventado |
| `is_primary` | **`false` por padrão**: um agregador como o Ipeadata não é o documento original. Use `true` só se o provedor for quem produz o dado |

**Independência por origem dos dados.** Cada evidência pode ter `origin` (ex.: `IBGE`). O Ipeadata republica dados do
IBGE, do Banco Central etc., então "Ipeadata + site do IBGE" é **uma** confirmação, não duas. Evidências com a mesma
origem (ignorando maiúsculas e acentos) contam como um único grupo independente. Nas evidências de série, a `origin`
é preenchida com a fonte original da série; nas demais, informe-a no campo `origin`.

---

### Como adicionar outra fonte de informação

| Tipo de fonte | O que fazer |
|---|---|
| **Texto** (notícias, diários oficiais, portais de órgãos) | Cadastre em `POST /api/v1/sources` (`rss` ou `html`, com `crawl` se quiser seguir links). Os documentos coletados passam a aparecer **automaticamente** em `evidence-candidates`. Não exige código novo. |
| **Dados numéricos** (API estatística: BCB, IBGE/SIDRA, portais de transparência…) | Escreva um conector (modelo: `collectors/ipeadata.py` + `services/ipeadata_sync.py`) que grave em `statistical_series` e `series_values` com `provider="<id>"` e códigos prefixados `"<id>:<código>"` (evita colisão com outros provedores). Depois registre-o em `app/providers.py` (rótulo e URL de citação). A ponte, os candidatos, `GET /api/v1/series` e a independência por origem funcionam sem outras mudanças. |

**Para eu construir um conector novo**, envie: o link da documentação oficial; uma resposta real de exemplo salva em arquivo
(como foi feito com o Ipeadata); o que você quer extrair; e se exige chave/cadastro (a chave fica só no seu `.env`).

---

## 6. A chave de API (`X-API-Key`)

É uma "senha" que protege as rotas que **criam ou executam** algo. Quem não a envia recebe erro `401`.

| Situação | Resposta |
|---|---|
| Chave correta | Operação executada |
| Chave ausente ou errada | `401` — chave ausente ou inválida |
| `API_KEY` não definida no servidor | `503` — escrita desabilitada (por segurança, o sistema "fecha") |

- **Onde definir:** na linha `API_KEY=...` do arquivo `.env` (em `backend/` na Opção A; na raiz na Opção B).
- **Como enviar:** no `/docs`, pelo botão *Authorize*; em `curl`, com o cabeçalho `-H "X-API-Key: sua-chave"`.
- **Depois de alterar o `.env`, reinicie o servidor** para valer.
- **Segurança:** nunca coloque a chave no código nem no Git (o `.gitignore` já ignora o `.env`),
  e use HTTPS ao expor a API na internet. É uma chave única e compartilhada: não identifica *quem* fez
  cada ação. Uma autenticação por usuário é um dos próximos passos.

---

## 7. Rodar os testes

Com o ambiente virtual ativo, dentro de `backend`:
```bash
pip install -r requirements-dev.txt
python -m pytest -q
```
Resultado esperado: `177 passed`. Os testes **não usam a internet**: simulam respostas HTTP,
então funcionam offline e não dependem de nenhum site estar no ar.

Para rodar um arquivo só: `python -m pytest tests/test_verification.py -q`.

---

## 8. Mapa do projeto: o que cada pasta e arquivo faz

```
projeto/
├── README.md                  este guia
├── Dockerfile                 imagem única: compila a interface (Node) e empacota a API (Python)
├── docker-compose.yml         define os serviços do Docker (banco + aplicação)
├── frontend/                  interface web (React + TypeScript + Vite)
├── tools/ui-e2e/              roteiro opcional de verificação da interface em navegador
├── .env.example               modelo de configuração (copie para .env)
├── .gitignore                 o que o Git deve ignorar (.env, bancos, caches)
└── backend/                   toda a aplicação (Python)
    ├── requirements.txt       bibliotecas necessárias para rodar
    ├── requirements-dev.txt   o mesmo + pytest (para testes)
    ├── pyproject.toml         metadados do projeto Python e config do pytest
    ├── alembic.ini            configuração das migrações do banco
    ├── migrations/            histórico versionado da estrutura do banco
    ├── app/                   o código da aplicação (inclui static/ = interface compilada)
    └── tests/                 testes automatizados
```

### Raiz do projeto

| Arquivo | Função |
|---|---|
| `docker-compose.yml` | Sobe o PostgreSQL (com *health check* e volume persistente) e a API, esperando o banco ficar pronto antes de iniciar. Monta a `DATABASE_URL` a partir das variáveis do `.env`. |
| `.env.example` | Lista as variáveis configuráveis, com valores seguros por padrão. Você copia para `.env` e preenche. Não contém segredos reais. |
| `.gitignore` | Impede que `.env` (segredos), bancos `*.db`, `.venv` e caches sejam enviados ao Git. |

### `backend/` (arquivos de configuração e build)

| Arquivo | Função |
|---|---|
| `requirements.txt` | Lista de bibliotecas: `fastapi` (API), `uvicorn` (servidor), `sqlalchemy` + `alembic` (banco e migrações), `httpx` (requisições HTTP), `beautifulsoup4` + `trafilatura` (extração de texto de páginas), `feedparser` (RSS/Atom), `pydantic-settings` (configuração), `python-dateutil` (datas), `psycopg` (driver do PostgreSQL). |
| `requirements-dev.txt` | Inclui o anterior e acrescenta `pytest`. |
| `pyproject.toml` | Metadados do pacote Python e configuração do pytest. |
| `Dockerfile` | Imagem baseada em Python 3.12: instala dependências, copia o código, roda como usuário sem privilégios e, ao iniciar, executa as migrações e a API. |
| `.dockerignore` | Evita copiar `.venv`, `.env`, bancos e caches para dentro da imagem. |
| `alembic.ini` | Configuração do Alembic (ferramenta de migrações). A URL do banco vem das variáveis de ambiente, não deste arquivo. |

### `backend/migrations/` — estrutura do banco

| Arquivo | Função |
|---|---|
| `env.py` | Liga o Alembic aos modelos e à `DATABASE_URL`. |
| `script.py.mako` | Modelo usado para gerar novas migrações. |
| `versions/0002_series_estatisticas_ipeadata.py` | Cria `themes`, `statistical_series` e `series_values`. |
| `versions/0001_esquema_inicial.py` | Cria as tabelas principais (fontes, documentos, afirmações, evidências, execuções…). Funciona em SQLite e PostgreSQL (em PostgreSQL usa `JSONB` para metadados). |

### `backend/app/` — a aplicação

**Arquivos na raiz de `app/`**

| Arquivo | Função |
|---|---|
| `main.py` | Cria a aplicação FastAPI: conecta ao banco, registra as rotas, expõe `/health` e liga o agendador se configurado. É o ponto de entrada (`uvicorn app.main:app`). |
| `models.py` | Define as **tabelas** (SQLAlchemy): `sources`, `searches`, `documents`, `document_versions`, `claims`, `evidence`, `runs`, `review_tasks`, `themes`, `statistical_series`, `series_values`, com chaves estrangeiras, índices e restrições de unicidade (evitam duplicatas). |
| `providers.py` | **Registro de provedores de séries**: rótulo e URL de citação de cada fonte numérica. Ponto único para plugar uma nova. |
| `schemas.py` | Define o **formato e a validação** dos dados que entram e saem da API (Pydantic). É aqui que, por exemplo, uma URL inválida ou um nome curto demais é rejeitado com erro `422`. |

**`app/core/` — configuração e segurança básica**

| Arquivo | Função |
|---|---|
| `config.py` | Lê as variáveis de ambiente/`.env` e as expõe como configurações tipadas (limites de coleta, intervalos, chave de API etc.). |
| `security.py` | Implementa a verificação da `X-API-Key` e o botão *Authorize* do `/docs`. |
| `logging.py` | Logs em formato JSON (uma linha por evento), fáceis de filtrar e sem expor credenciais. |

**`app/db/` — conexão com o banco**

| Arquivo | Função |
|---|---|
| `base.py` | Classe base dos modelos e campos de data de criação/atualização padronizados (UTC). |
| `session.py` | Cria a conexão (engine) e as sessões. Trata SQLite e PostgreSQL. |

**`app/api/` — rotas HTTP**

| Arquivo | Função |
|---|---|
| `deps.py` | Entrega, a cada requisição, uma sessão de banco e o coletor de páginas. |
| `v1/series.py` | Consulta de séries independente de provedor (`/api/v1/series`). |
| `v1/bridge.py` | Candidatos de evidência e ponte série → evidência. |
| `v1/ipeadata.py` | Rotas `/api/v1/ipeadata/...`: sincronização, temas, séries e valores. |
| `v1/routes.py` | **Todas as rotas** `/api/v1/...` (fontes, pesquisas, execuções, documentos, afirmações, evidências, verificação, revisões). Rotas demoradas retornam `202` + id da execução e rodam em segundo plano. |

**`app/collectors/` — buscar e extrair conteúdo**

| Arquivo | Função |
|---|---|
| `safe_fetch.py` | O **download seguro**. Bloqueia endereços privados/locais/internos (proteção SSRF), valida cada redirecionamento, limita tamanho e tempo, faz novas tentativas com espera, respeita intervalo mínimo por site e usa `ETag`/`Last-Modified` para não rebaixar o que não mudou. |
| `normalize.py` | Normaliza URLs (remove `utm_*`, fragmentos etc.), normaliza texto, calcula o **hash** do conteúdo e interpreta datas — datas inválidas viram "ausente", nunca inventadas. |
| `base.py` | Define o formato comum (`RawDocument`) que todo coletor devolve. É o contrato para adicionar novos coletores. |
| `rss.py` | Lê feeds RSS/Atom. |
| `ipeadata.py` | **Cliente da API OData do Ipeadata**: lê e valida Temas, Metadados e ValoresSerie, com paginação defensiva e proteção SSRF. |
| `robots.py` | Consulta o `robots.txt` de cada site antes de rastrear (política conservadora: erro ao lê-lo = não rastrear). |
| `html.py` | Lê páginas HTML, extrai o texto principal (sem executar scripts) e os **links** da página, e **descarta páginas de bloqueio/anti-bot** em vez de gravá-las como conteúdo. |

**`app/services/` — regras de negócio da coleta**

| Arquivo | Função |
|---|---|
| `ingest.py` | Guarda documentos: **deduplica** por URL canônica e por hash, cria **versões** quando o conteúdo muda e marca cópias do mesmo texto em outra URL como duplicatas (sem apagar nada). |
| `collection.py` | Orquestra a coleta das fontes (inclusive o **rastreamento** de sites: busca em largura limitada por profundidade e nº de páginas), isolando falhas (uma fonte fora do ar não impede as outras) e calcula quais fontes estão **vencidas**, com recuo progressivo após falhas. |
| `ipeadata_sync.py` | Grava temas, catálogo e valores do Ipeadata no banco de forma idempotente e registra revisões de valores. |
| `runs.py` | Ciclo de vida das execuções: cria sem duplicar execuções idênticas ativas, registra tentativas e erros e recupera execuções interrompidas por reinício. |

**`app/discovery/` — descoberta de fontes e itens**

| Arquivo | Função |
|---|---|
| `service.py` | Procura nos feeds das fontes ativas os itens que casam com os termos de uma pesquisa, registra domínios novos como fontes *candidatas* e valida fontes (acessibilidade/formato — **não** a veracidade do que publicam). Define a interface `DiscoveryProvider` para futuros provedores (ex.: APIs de busca). |
| `matching.py` | Comparação de termos ignorando acentos e maiúsculas. |

**`app/verification/` — afirmações e evidências**

| Arquivo | Função |
|---|---|
| `extractor.py` | Extrai **frases candidatas** a afirmação factual (valores, datas, verbos como "anunciou", "aprovou"), ignorando perguntas e marcando trechos com hesitação/opinião. É heurística, sem IA. |
| `deterministic.py` | Compara **valores em R$ e datas** entre afirmação e evidência (entende "2 milhões" = "R$ 2.000.000,00"). Divergência **sinaliza**, não prova falsidade. |
| `assess.py` | O **núcleo da classificação**: agrupa evidências não independentes (republicações), aplica as regras da [seção 11](#11-regras-de-verificação-como-o-sistema-decide) e calcula status, explicação e pontuação. |
| `numbers.py` | Extrai percentuais, números (formato BR) e períodos (`AAAA`, `AAAA-MM`, datas) de uma afirmação, sem assumir o que não está escrito. |
| `candidates.py` | Sugere séries e trechos de documentos de **outros sites** para uma afirmação (por sobreposição de palavras/números). Só sugere. |
| `series_bridge.py` | Lê o valor de uma série num período, compara com o número citado (com escala e tolerância) e registra a evidência. |
| `service.py` | Cria afirmações, registra evidências (sem duplicar), executa a verificação, abre tarefas de revisão e aplica a decisão humana. |

**`app/workers/` — automação**

| Arquivo | Função |
|---|---|
| `scheduler.py` | O **agendador interno**: a cada intervalo, cria execuções de coleta para fontes vencidas. Roda dentro da própria aplicação (sem n8n, sem Redis nesta etapa). |

*(Os arquivos `__init__.py` existentes em cada pasta são vazios: apenas marcam a pasta como pacote Python.)*

### `frontend/` — interface web

| Arquivo | Função |
|---|---|
| `package.json`, `package-lock.json` | Dependências fixadas: React 18, TypeScript 5, Vite 5. |
| `vite.config.ts` | Gera a interface em `backend/app/static/` e, em desenvolvimento, encaminha `/api` para a API. |
| `src/main.tsx`, `src/App.tsx` | Ponto de entrada; layout, navegação, login por chave e tema. |
| `src/api.ts`, `src/types.ts` | Cliente HTTP (envia a chave, trata erros) e tipos de todas as respostas da API. |
| `src/runs.tsx` | Acompanhamento das execuções em tempo real e o painel flutuante de progresso. |
| `src/ui.tsx`, `src/charts.tsx`, `src/styles.css` | Componentes (botões, modais, barra de progresso…), gráficos em SVG e estilos claro/escuro. |
| `src/hooks.ts`, `src/utils.ts` | Carregamento de dados, atualização periódica, formatação, exportação CSV. |
| `src/pages/*.tsx` | Uma tela por arquivo: Dashboard, Sources, Runs, Documents, Searches, Verification, Data, Assistant, Settings. |

### `backend/app/ai/` — assistente de IA

| Arquivo | Função |
|---|---|
| `llm.py` | Clientes HTTP para Anthropic e APIs compatíveis com OpenAI (sem SDKs); erros nunca expõem a chave. |
| `retrieval.py` | Recupera trechos dos documentos coletados (BM25) e fatos de séries estatísticas. |
| `agent.py` | Monta o prompt, valida a resposta do modelo (JSON), constrói as citações a partir de trechos reais, cai no modo sem IA em caso de falha e **testa os sites sugeridos**. |
| `catalog.py` | Catálogo interno de portais oficiais para sugerir onde pesquisar (edite à vontade). |

Rotas do chat: `app/api/v1/chat.py`; estatísticas, configuração pública e verificação de chave: `app/api/v1/system.py`.

### `backend/tests/` — testes

| Arquivo | O que cobre |
|---|---|
| `conftest.py` | Prepara o ambiente de teste: banco em memória e uma "internet falsa" controlada, para os testes não dependerem de sites reais. |
| `test_normalize.py` | URLs, hash, datas ausentes/inválidas/com fuso. |
| `test_ssrf_fetch.py` | Bloqueio de endereços locais/privados/metadados de nuvem, redirecionamentos, limite de tamanho, erros HTTP, falha de DNS e de conexão. |
| `test_collectors_ingest.py` | Leitura de RSS/HTML, deduplicação por URL e por hash, versionamento, páginas de bloqueio. |
| `test_system.py` | Progresso e cancelamento de execuções, exclusão de fontes, edição de pesquisas, filtros, estatísticas, modo de leitura privada, cabeçalhos de segurança e entrega da interface. |
| `test_agent.py` | Recuperação de trechos, modo sem IA, modo IA (JSON, retentativa, citações inventadas descartadas), injeção de prompt, sugestões de sites verificadas, clientes de LLM e API do chat. |
| `test_bridge.py` | Números e períodos, comparação com escala, independência por origem, ponte série → evidência (apoio, divergência, escala, período ambíguo, sem valor, provedor sem URL), candidatos de séries e de documentos, rotas genéricas de séries. |
| `test_ipeadata.py` | Conector Ipeadata com **amostras reais** da API como fixtures: leitura, hierarquia de temas, datas anteriores a 1990, nulos, paginação (página limitada, nextLink, `$skip` ignorado, `$orderby` rejeitado), idempotência, revisões de valores, validação e SSRF. |
| `fixtures/ipeadata/` | Amostras reais da API (temas completo, 5 séries, 15 pontos do IPCA). |
| `test_crawl.py` | Rastreamento: só links do mesmo site, profundidade, limite de páginas, prefixo de caminho, `robots.txt`, falha em subpágina, recoleta idempotente, bloqueio de hosts privados, redirecionamentos (HTTP, meta refresh, frames, JS), domínios permitidos, menus em scripts. |
| `test_api.py` | A API de ponta a ponta: autenticação, validação de entrada, cadastro, coleta repetida, descoberta, validação de fontes. |
| `test_verification.py` | Regras de classificação (inclusive "sem evidência = inconclusiva"), republicações, conflito entre fontes, valores/datas, revisão humana. |
| `test_scheduler.py` | Cálculo de fontes vencidas, recuo após falhas, execução automática, recuperação de execuções interrompidas. |

### Arquivos que aparecem ao rodar (não vêm no projeto)

| Arquivo | Origem |
|---|---|
| `backend/.env` | Você cria (Opção A). Contém sua `API_KEY`. |
| `backend/dev.db` | Banco SQLite criado pelo `alembic upgrade head` (Opção A). Para recomeçar do zero, apague-o e rode o comando de novo. |
| `backend/.venv/` | Ambiente virtual do Python. |

---

## 9. Referência da API

Prefixo `/api/v1`. 🔒 = exige `X-API-Key`. A documentação interativa completa está em `/docs`.

| Método e rota | 🔒 | O que faz |
|---|---|---|
| `GET /health` (sem prefixo) | | Verifica se a API e o banco respondem (`503` se o banco cair). |
| `POST /sources` | 🔒 | Cadastra uma fonte (opcionalmente com `crawl`, para `html`). `409` se a URL já existir. |
| `GET /sources` | | Lista fontes (filtros `sphere`, `active`; paginação `limit`/`offset`). |
| `PATCH /sources/{id}` | 🔒 | Altera nome, esfera, intervalo, ativa/desativa e a configuração `crawl`. |
| `POST /sources/{id}/validate` | 🔒 | Testa acessibilidade e detecta se é feed ou página. |
| `POST /searches` | 🔒 | Cria uma pesquisa temática (nome + termos). |
| `GET /searches` | | Lista as pesquisas. |
| `POST /discovery/run` | 🔒 | Inicia a descoberta (`search_id` ou `terms`). Retorna `202` + execução. |
| `POST /collection/run` | 🔒 | Inicia a coleta (todas as fontes ativas, ou `source_ids`). Retorna `202`. |
| `GET /runs` e `GET /runs/{id}` | | Histórico e detalhes das execuções (status, contagens, erros). |
| `GET /documents` | | Lista/busca documentos (`q`, `source_id`, paginação). |
| `GET /documents/{id}` | | Documento completo com texto, metadados e versões. |
| `POST /documents/{id}/extract-claims` | 🔒 | Extrai afirmações candidatas do documento. |
| `POST /claims` | 🔒 | Registra uma afirmação manualmente. |
| `GET /claims`, `GET /claims/{id}` | | Lista/consulta afirmações (filtros `status`, `document_id`). |
| `POST /claims/{id}/evidence` | 🔒 | Registra uma evidência (apoio, contradição ou contexto). |
| `GET /claims/{id}/evidence` | | Lista as evidências, com URL e trecho. |
| `POST /claims/{id}/verify` | 🔒 | Calcula o status a partir das evidências registradas. |
| `GET /series`, `/series/{code}`, `/series/{code}/values`, `/series/providers` | | Consulta séries de **qualquer provedor** (filtro `provider`). |
| `GET /claims/{id}/series-candidates` | | Séries que podem tratar do assunto da afirmação (sugestão). |
| `GET /claims/{id}/evidence-candidates` | | Trechos de outros documentos coletados (de outros sites), como candidatos. |
| `POST /claims/{id}/evidence/from-series` | 🔒 | Registra o valor de uma série num período como evidência, comparando com o número citado. |
| `POST /ipeadata/sync` | 🔒 | Sincroniza o catálogo (`scope: catalogo`) ou valores de séries/temas (`scope: valores`). |
| `GET /ipeadata/themes`, `/ipeadata/series`, `/ipeadata/series/{code}`, `/ipeadata/series/{code}/values` | | Consulta temas, séries e valores sincronizados. |
| `GET /config/public` | | Estado do servidor e da IA (sem expor chaves). Sempre público. |
| `GET /auth/check` | 🔒 | Confirma se a chave de acesso é válida. |
| `GET /stats/overview` | | Totais, documentos por dia, afirmações por situação e últimas execuções (painel). |
| `POST /runs/{id}/cancel` | 🔒 | Pede o cancelamento de uma execução em andamento. `GET /runs` aceita `kind`, `status` e `active`. |
| `DELETE /sources/{id}` | 🔒 | Exclui uma fonte **sem documentos** (com documentos: `409`, desative-a). |
| `PATCH /searches/{id}`, `DELETE /searches/{id}` | 🔒 | Edita ou exclui uma pesquisa temática. |
| `GET /documents/{id}/versions/{vid}` | | Texto de uma versão antiga do documento. |
| `GET/POST /chat/sessions`, `GET/PATCH/DELETE /chat/sessions/{id}`, `POST /chat/sessions/{id}/messages` | 🔒 | Conversas do assistente (**sempre exigem a chave**, mesmo com `PUBLIC_READ=true`). |
| `GET /reviews` | | Lista tarefas de revisão (padrão: pendentes). |
| `POST /reviews/{id}/decision` | 🔒 | Registra a decisão humana com justificativa. |

**Status possíveis de uma afirmação:** `nao_verificada`, `corroborada`, `contradita`,
`parcialmente_corroborada`, `fora_de_contexto`, `desatualizada`, `inconclusiva`, `aguardando_revisao`.

**Status de uma execução:** `pendente`, `executando`, `concluida`, `concluida_com_erros`, `falhou`, `interrompida`.

---

## 10. Variáveis de configuração

Definidas no `.env` (ou no ambiente). Todas têm valor padrão, exceto onde indicado.

| Variável | Padrão | Descrição |
|---|---|---|
| `API_KEY` | *(vazio)* | **Obrigatória para escrita.** Vazia = rotas de escrita bloqueadas. |
| `DATABASE_URL` | `sqlite:///./dev.db` | Banco de dados. No Docker é montada automaticamente para o PostgreSQL. |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `app` / *(obrigatória)* / `inteligencia` | Só para o Docker Compose. |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`. |
| `SCHEDULER_ENABLED` | `false` | `true` liga a coleta automática. |
| `SCHEDULER_TICK_SECONDS` | `60` | De quanto em quanto tempo o agendador procura fontes vencidas. |
| `DEFAULT_COLLECT_INTERVAL_MINUTES` | `360` | Intervalo padrão de coleta (6 h). |
| `HTTP_TIMEOUT_SECONDS` | `15` | Tempo máximo por requisição. |
| `HTTP_MAX_BYTES` | `5000000` | Tamanho máximo de uma resposta (5 MB). |
| `HTTP_MAX_REDIRECTS` | `5` | Máximo de redirecionamentos seguidos. |
| `HTTP_USER_AGENT` | `InteligenciaPublicaBot/0.1 ...` | Identificação do coletor. **Coloque um contato real** seu. |
| `DOMAIN_MIN_DELAY_SECONDS` | `1.0` | Intervalo mínimo entre requisições ao mesmo site. |
| `MAX_ITEMS_PER_FEED` | `50` | Máximo de itens lidos por feed. |
| `MAX_URLS_PER_RUN` | `100` | Máximo de páginas completas buscadas por execução. |
| `IPEADATA_BASE_URL` | `https://www.ipeadata.gov.br/api/odata4` | Endereço da API do Ipeadata. |
| `IPEADATA_PAGE_SIZE` | `1000` | Registros pedidos por página do catálogo. |
| `IPEADATA_MAX_SERIES` | `100000` | Teto de séries lidas por sincronização do catálogo. |
| `IPEADATA_TIMEOUT_SECONDS` | `90` | Tempo máximo por requisição ao Ipeadata (páginas grandes do catálogo podem demorar mais que os 15 s das páginas web). |
| `IPEADATA_MAX_BYTES` | `40000000` | Tamanho máximo de resposta para o Ipeadata (séries longas). |
| `PUBLIC_READ` | `true` | `false` exige a chave também para **ler** os dados (recomendado em servidor público). |
| `LLM_PROVIDER` | `none` | Assistente de IA: `none` (só busca de trechos), `anthropic` ou `openai_compatible`. |
| `LLM_MODEL` / `LLM_API_KEY` / `LLM_BASE_URL` | *(vazios)* | Modelo, chave e (só `openai_compatible`) endereço da API. Ver seção 0. |
| `LLM_TIMEOUT_SECONDS` / `LLM_MAX_TOKENS` / `LLM_TEMPERATURE` | `90` / `1500` / `0.2` | Limites e temperatura das chamadas ao modelo. |
| `CHAT_MAX_HISTORY` / `CHAT_MAX_QUESTION_CHARS` | `6` / `2000` | Mensagens anteriores enviadas ao modelo e tamanho máximo da pergunta. |
| `ALLOW_PRIVATE_HOSTS` | `false` | **Nunca use `true` em produção**: desliga a proteção contra SSRF. |

---

## 11. Regras de verificação (como o sistema decide)

A verificação é feita por **regras explícitas e explicáveis** (não por IA nesta etapa), com base **somente
nas evidências que você registrou**:

| Situação | Resultado |
|---|---|
| Nenhuma evidência | `inconclusiva` — "ausência de evidência não indica falsidade". |
| Só evidência de apoio de **uma** fonte independente, sem documento primário | `inconclusiva`. |
| Vários sites copiando o mesmo comunicado | Contam como **uma** fonte (mesmo domínio ou texto quase idêntico). |
| Apoio por documento primário **ou** ≥ 2 fontes independentes | `corroborada`. |
| Apoio + contradição (as duas preservadas) | `aguardando_revisao`, com motivo "divergência entre fontes". |
| Contradição por documento primário ou ≥ 2 fontes independentes | `aguardando_revisao` (sugestão: `contradita`) — **nunca** automático. |
| Contradição de uma única fonte secundária | `inconclusiva`. |
| Valores (R$) ou datas diferentes entre afirmação e evidência de apoio | `aguardando_revisao` — conferir período, escopo e versão. |
| Afirmação marcada como `high_impact` | Sempre passa por revisão humana. |
| Evidências de sites diferentes com a **mesma origem dos dados** (ex.: ambas do IBGE) | Contam como **uma** só fonte independente. |

A **pontuação** (`evidence_strength`, 0 a 1) é um indicador operacional da força das evidências.
**Não é a probabilidade de a afirmação ser verdadeira.** Os fatores que a compõem são devolvidos junto.

A **validação de fonte** mede só acessibilidade e formato: uma fonte "validada" **não** tem suas
afirmações consideradas verdadeiras.

---

## 12. Problemas comuns e soluções

| Sintoma | Causa provável | Solução |
|---|---|---|
| `Multiple top-level packages discovered...` ao instalar | Uso de `pip install -e ".[dev]"` na versão antiga do projeto | Use `pip install -r requirements.txt` (corrigido nesta versão). |
| `python` ou `pip` "não é reconhecido" | Python fora do PATH | Reinstale marcando "Add Python to PATH"; no Mac/Linux use `python3`. |
| `(.venv)` não aparece / ativação falha no PowerShell | Política de execução | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, ou use `cmd`. |
| `ModuleNotFoundError: No module named 'fastapi'` | Ambiente virtual não ativado, ou passo 3 não feito | Ative o `.venv` e rode `pip install -r requirements.txt`. |
| `ModuleNotFoundError: No module named 'app'` | Comando rodado na pasta errada | Entre em `backend/` antes de rodar `uvicorn`/`alembic`/`pytest`. |
| `no such table: sources` | Migrações não aplicadas | Rode `alembic upgrade head` em `backend/`. |
| Erro `503` "API_KEY não configurada" | `.env` ausente, no lugar errado ou com nome errado (`.env.txt`) | Crie `backend/.env` com `API_KEY=...` e **reinicie** o servidor. |
| Erro `401` "Chave de API ausente ou inválida" | Chave diferente da do `.env`, ou não autorizada no `/docs` | Clique *Authorize* e cole a chave exata (sem espaços/aspas). |
| Porta 8000 ocupada (`address already in use`) | Outro programa usa a porta | `uvicorn app.main:app --port 8001` e acesse `localhost:8001`. |
| Docker: `permission denied while trying to connect to the docker API at unix:///var/run/docker.sock` | (Linux) usuário sem permissão no Docker, ou serviço parado | `sudo systemctl start docker`; depois `sudo usermod -aG docker $USER` e **faça logout/login** (ou `newgrp docker`). Teste com `docker ps`. Alternativa: `sudo docker compose up --build`. |
| Docker: `variable POSTGRES_PASSWORD is not set` | `.env` não criado na raiz ou sem a senha | Crie o `.env` na raiz (onde está o `docker-compose.yml`) e preencha. |
| Docker: porta 8000 em uso | Conflito de portas | Altere o mapeamento `ports` no `docker-compose.yml` (ex.: `"8001:8000"`). |
| Execução termina `concluida_com_erros` | Alguma fonte falhou | Veja `GET /runs/{id}` → campo `errors`: traz a fonte e o motivo. |
| Erro "Destino bloqueado (endereço não público)" | Proteção SSRF funcionando | Esperado para `localhost`/IPs internos. Não desative em produção. |
| Erro "Página de desafio/bloqueio detectada" | O site exige verificação anti-bot | O sistema **não contorna** isso. Procure um feed/API oficial ou outra fonte. |
| A tela mostra “Interface web não construída” (JSON em `/`) | `backend/app/static/` ausente | Rode `cd frontend && npm install && npm run build`, ou use o pacote com a pasta `static` incluída. |
| Volto sempre para a tela de login | Chave incorreta, ou servidor reiniciado com outra `API_KEY` | Informe a chave atual do `.env`. |
| O assistente responde “modo busca de trechos” | Nenhum modelo configurado | Defina `LLM_PROVIDER`, `LLM_MODEL` e `LLM_API_KEY` no `.env` e reinicie (seção 0). |
| O assistente diz “IA indisponível” | Chave/modelo/endereço errados ou provedor fora do ar | Veja a mensagem completa na resposta; confira `LLM_MODEL` e `LLM_BASE_URL`. O sistema continua mostrando os trechos. |
| Barra de progresso “indeterminada” (animada) | O total não é conhecido de antemão | Normal na 1ª sincronização do catálogo; acompanhe a contagem no texto. |
| Coleta lenta | Intervalo de 1 s por site | Normal. Ajuste `DOMAIN_MIN_DELAY_SECONDS` **com cuidado** (respeite os sites). |

Se o problema persistir, copie a mensagem de erro **completa** (do terminal) e informe: sistema
operacional, opção (A ou B) e o último comando executado.

---

## 13. Estado atual, limitações e próximos passos

**Funcional e testado (177 testes de backend + verificação da interface em navegador):** interface web completa; assistente de IA; API completa; coleta RSS/HTML com proteção SSRF; deduplicação e
versionamento; descoberta sobre feeds registrados; verificação por regras com fila de revisão humana;
agendador interno; logs estruturados. Testado também com coleta real de um feed público.

**Parcial**
- O rastreamento lê o HTML recebido (links em tags, frames, meta refresh, redirecionamentos JS literais e, opcionalmente, URLs em scripts). Ele **não executa JavaScript**: menus e conteúdos gerados dinamicamente no navegador, ou que exigem login, podem não ser alcançados.
- Busca textual usa `ILIKE` (sem busca de texto completo do PostgreSQL). Sem filtros por tema/estado/município.
- Extração de afirmações é por regras simples, sem IA.
- Tarefas rodam em *threads* do próprio processo (sem Redis/Celery).
- Leitura da API é pública por padrão (`PUBLIC_READ=false` para exigir chave); escrita usa uma única chave compartilhada.
- **Interface:** verificada num Chromium (Linux) e em tela de celular; **não foi testada em Safari/Firefox**. Não há testes unitários do frontend (só o roteiro de navegador em `tools/ui-e2e/`). O progresso é consultado a cada ~1 s (não usa WebSocket).
- **Assistente:** a busca é por palavras (BM25), sem embeddings: não entende sinônimos (ex.: “inflação” → “IPCA”). A qualidade da resposta depende do modelo; o conteúdo coletado é tratado como dado, mas nenhuma defesa contra injeção de prompt é infalível. Testado com um servidor de IA **simulado**; as chamadas reais a Anthropic/OpenAI/Ollama não foram executadas no desenvolvimento.

**Não implementado nesta etapa**
- Provedores de busca na web, conectores específicos de APIs
  oficiais (Câmara, Senado, TSE, PNCP, Portal da Transparência…), PDF/OCR, sitemaps, entidades e temas,
  métricas/alertas e política de retenção de dados.
- Os conectores oficiais **não foram escritos de propósito**: seus endpoints precisam ser conferidos na
  documentação atual de cada serviço, e inventá-los quebraria a regra do projeto de não simular integrações.

**Limitações conhecidas**
- *DNS rebinding:* há uma janela entre validar o IP e conectar. Em produção, use também um firewall de saída.
- O `robots.txt` só é consultado no **rastreamento** (`crawl`); coleta de feed RSS e de página única não o consulta. A biblioteca usada não interpreta curingas (`*`, `$`) dentro dos caminhos, então regras assim não são honradas à risca. O sistema também não avalia os termos de uso de cada site — verifique antes de cadastrar fontes.
- Não há teste de estresse de concorrência. A migração foi validada em SQLite; o Docker/PostgreSQL ainda
  precisam ser validados no seu ambiente.
- **LGPD e direitos autorais:** informação pública não significa que qualquer armazenamento ou cruzamento
  seja permitido. Defina finalidade e prazo de retenção antes de coletar em escala.

**Próximos passos sugeridos:** validar a sincronização completa do catálogo do Ipeadata no seu ambiente; (a ligação de valores de séries à verificação já existe: ver 5.10); (1) validar o Docker/PostgreSQL no seu ambiente; (2) cadastrar 2–3 feeds
oficiais verificados; (3) primeiro conector oficial (Câmara ou Senado) seguindo a documentação atual;
(4) autenticação por usuário e papéis; (5) busca semântica (embeddings) no assistente; (7) segundo conector numérico (ex.: BCB/IBGE), seguindo "Como adicionar outra fonte".
