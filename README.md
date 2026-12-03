# PDQ-Flow v2.0
## Pipeline de Dados sobre Queimadas

Pipeline que transfere automaticamente os dados abertos de focos de incêndio do INPE para um banco PostgreSQL + PostGIS, disponibiliza os dados via microserviços HTTP, servidores MCP por domínio, Dashboard interativo e Chat com IA (Google Gemini).

---

## Estrutura do projeto

```
pdqflow-v1/
├── docker-compose.yml              # Orquestração completa da stack
├── .env                            # Variáveis de ambiente (banco + GOOGLE_API_KEY)
├── .env.example                    # Modelo de configuração
│
├── banco/
│   └── sql/
│       └── init.sql                # Schema, tabelas, índices e views PostGIS
│
├── etl/
│   ├── carga.py                    # ETL: download INPE → limpeza → inserção PostGIS
│   ├── requirements.txt
│   └── Dockerfile
│
├── servicos/                       # Microserviços REST (Flask, porta interna 5000)
│   ├── config.py                   # Configuração compartilhada (DB, versão)
│   ├── requirements.txt
│   ├── Dockerfile
│   ├── focos/servico.py            # Rotas: focos individuais (host :7001)
│   ├── espacial/servico.py         # Rotas: consultas espaciais PostGIS (host :7002)
│   └── estatisticas/servico.py     # Rotas: agregações e séries temporais (host :7003)
│
├── mcp/                            # Servidores MCP por domínio (streamable-http :8000)
│   ├── requirements.txt
│   ├── Dockerfile
│   ├── focos/ferramentas.py        # Tools de focos (host :8101)
│   ├── espacial/ferramentas.py     # Tools espaciais PostGIS (host :8102)
│   └── estatisticas/ferramentas.py # Tools estatísticas (host :8103)
│
├── dashboard/                      # Interface web de visualização (host :8080)
│   ├── index.html
│   └── nginx.conf
│
└── chat/                           # Cliente MCP + Gemini + interface web (host :8081)
    ├── app.py
    ├── index.html
    ├── requirements.txt
    └── Dockerfile
```

---

## Como executar

### 1. Configurar o `.env`

Copie `.env.example` para `.env` (caso ainda não exista) e preencha sua chave do [Google AI Studio](https://aistudio.google.com/apikey) em `GOOGLE_API_KEY=`:

```env
GOOGLE_API_KEY=sua_chave_aqui
GEMINI_MODEL=gemini-2.5-flash
```

### 2. Subir toda a stack

```bash
docker compose up -d --build
```

### 3. Acessar os serviços

| Serviço | Endereço | Descrição |
|---|---|---|
| **Dashboard Web** | http://localhost:8080 | Visualização de focos, mapas e estatísticas |
| **Chat IA (MCP)** | http://localhost:8081 | Assistente conversacional conectado aos 3 MCPs |
| **API Focos** | http://localhost:7001 | Focos individuais |
| **API Espacial** | http://localhost:7002 | Consultas espaciais PostGIS |
| **API Estatísticas** | http://localhost:7003 | Agregações e séries temporais |
| **MCP Focos** | http://localhost:8101/mcp | Servidor MCP (`streamable-http`) |
| **MCP Espacial** | http://localhost:8102/mcp | Servidor MCP (`streamable-http`) |
| **MCP Estatísticas** | http://localhost:8103/mcp | Servidor MCP (`streamable-http`) |
| **pgAdmin** | http://localhost:5050 | Interface visual do PostgreSQL (`admin@pdqflow.com` / `admin123`) |

### 4. Parar tudo

```bash
docker compose down
```

Para apagar os dados do banco também:

```bash
docker compose down -v
```

---

## Rotas HTTP disponíveis

### Serviço Focos — porta 7001

| Método | Rota | Descrição |
|---|---|---|
| GET | `/` | Informações do serviço |
| GET | `/focos` | Lista focos (paginado: `?limite=&pagina=`) |
| GET | `/focos/<id_inpe>` | Foco específico pelo ID do INPE |
| GET | `/focos/estado/<estado>` | Focos de um estado (ex: `BA`, `MT`) |
| GET | `/focos/bioma/<bioma>` | Focos de um bioma (ex: `AMAZONIA`) |
| GET | `/focos/alto-risco` | Focos com `risco_fogo >= 0.8` |

### Serviço Espacial — porta 7002

| Método | Rota | Descrição |
|---|---|---|
| GET | `/` | Informações do serviço |
| GET | `/espacial/raio` | Focos em raio a partir de ponto (`?lat=&lon=&raio=km`) |
| GET | `/espacial/geojson` | Exporta focos como GeoJSON (`?estado=&bioma=`) |
| GET | `/espacial/clusters` | Agrupamento DBSCAN (`?eps=&min_pts=`) |
| GET | `/espacial/convex-hull/<estado>` | Envoltória convexa dos focos de um estado |
| GET | `/espacial/densidade` | Densidade de focos por grade de 1° × 1° |

### Serviço Estatísticas — porta 7003

| Método | Rota | Descrição |
|---|---|---|
| GET | `/` | Informações do serviço |
| GET | `/estatisticas/total` | Total de focos, datas e cobertura |
| GET | `/estatisticas/por-bioma` | Totais e centróides geográficos por bioma |
| GET | `/estatisticas/por-estado` | Totais, alto-risco e envelope por estado |
| GET | `/estatisticas/serie-temporal` | Série diária (`?dias=30`) |
| GET | `/estatisticas/por-satelite` | Distribuição por satélite detector |
| GET | `/estatisticas/log-carga` | Histórico de execuções do ETL |

---

## Fonte dos dados

**INPE — Instituto Nacional de Pesquisas Espaciais**
- Portal: https://queimadas.dgi.inpe.br/queimadas/portal-static/situacao-atual/
- CSV diário: `https://dataserver-coids.inpe.br/queimadas/queimadas/focos/csv/diario/Brasil/`

O ETL trata o valor `-999` enviado pelo INPE como dado ausente nos campos numéricos. Os dados são abertos e de domínio público (Lei n.º 12.527/2011).
