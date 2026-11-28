# Jogo de Adivinhação com Docker Compose

Trabalho prático da Unidade 1 (Docker) da disciplina de Conteinerização com Kubernetes.

O jogo é o [fams/guess_game](https://github.com/fams/guess_game): backend em Flask (Python 3.12), frontend em React (Node 18) e banco Postgres. Este repositório **não altera o código da aplicação**. Ele acrescenta só a conteinerização: Dockerfiles, configuração do NGINX, `docker-compose.yml` e `.env`.

O README original do jogo está em [README-ORIGINAL.md](README-ORIGINAL.md).

## Acesso

Depois do `docker compose up`, o jogo fica em:

**http://localhost:8000**

- Frontend: `http://localhost:8000/` (rotas `/maker` e `/breaker`)
- API, pelo mesmo NGINX: `http://localhost:8000/api/...` (ex.: `http://localhost:8000/api/health`)

A porta do host é a variável `HTTP_PORT` do `.env`.

## Arquitetura

```
                 navegador
                     │  http://localhost:8000
                     ▼
        ┌──────────────────────────┐   rede "web"
        │ frontend (NGINX)         │
        │  /      → build do React │
        │  /api/  → upstream       │
        └────────────┬─────────────┘
                     │ round robin       rede "app" (internal)
        ┌────────────┼─────────────┐
        ▼            ▼             ▼
   backend-1     backend-2     backend-3     (Flask + gunicorn)
        └────────────┼─────────────┘
                     │                    rede "data" (internal)
                     ▼
               db (Postgres) ── volume "pgdata"
```

## Arquivos

| Arquivo | Para que serve |
|---|---|
| `docker-compose.yml` | Define os serviços `db`, `backend` e `frontend`, o volume e as redes. |
| `.env` | Versões das imagens, número de réplicas do backend, porta e credenciais. |
| `Dockerfile` | Imagem do backend Flask (Python 3.12, gunicorn). |
| `frontend/Dockerfile` | Imagem do frontend: build do React com Node 18 e entrega pelo NGINX. |
| `nginx/default.conf` | Proxy reverso, balanceamento de carga e entrega do frontend. |
| `scripts/healthcheck.py` | Healthcheck do backend que testa o caminho até o banco. |
| `postgres/init/01-schema.sql` | Cria a tabela do jogo quando o volume do banco é criado. |
| `.dockerignore` | Deixa fora do contexto de build o que as imagens não usam (`.git`, `node_modules`, testes). |

## Decisões de design

### Serviços

- **`db`**: imagem oficial `postgres`, com a versão no `.env`. Não publica porta no host: só o backend fala com ele.
- **`backend`**: imagem construída pelo `Dockerfile` da raiz, com `python:3.12-slim`. Roda a aplicação com o **gunicorn** (2 workers por container), servidor WSGI de produção. O `flask run` do `start-backend.sh` é o servidor de desenvolvimento do Flask. O gunicorn é instalado só na imagem; o código e o `requirements.txt` não mudam. Sobe **3 réplicas** (`deploy.replicas`, variável `BACKEND_REPLICAS`) e não publica porta: só é acessível pelo NGINX. A configuração do banco usa as variáveis `FLASK_DB_*` que a aplicação já lê.
- **`frontend`**: um único container NGINX faz três papéis: serve o build estático do React, é o proxy reverso da API e faz o balanceamento entre as réplicas do backend. A imagem tem duas etapas: `node:18` gera o build (`npm ci` + `npm run build`) e `nginx:alpine` recebe só os arquivos gerados e o `default.conf`. A imagem final não leva Node nem `node_modules`.

### Frontend chamando a API pelo mesmo endereço

O frontend chama `${REACT_APP_BACKEND_URL}/create` e `${REACT_APP_BACKEND_URL}/guess/<id>`. Essa variável é fixada no build com o valor `/api`. As chamadas vão para o mesmo NGINX que entregou a página, e o NGINX repassa ao backend tirando o prefixo: `/api/create` → `/create`. Com isso:

- não há CORS, porque página e API têm a mesma origem;
- o backend não fica exposto no host;
- as rotas do React (`/maker`, `/breaker`) não se misturam com as da API.

### Balanceamento de carga

- O `upstream backend` do NGINX aponta para `backend:5000`, o nome do serviço no Compose. O DNS interno do Docker devolve um IP por réplica.
- **Estratégia: round robin**, a padrão do NGINX. Cada requisição vai para a próxima instância. As requisições do jogo são curtas e o estado fica no banco, então qualquer instância atende qualquer jogada e não é preciso afinidade de sessão (sticky session).
- `server backend:5000 resolve` + `resolver 127.0.0.11 valid=5s`: o NGINX (1.27.3 ou mais novo) consulta o DNS do Docker a cada 5 s. Uma réplica nova (`--scale`) ou recriada, com IP novo, entra no balanceamento sem reiniciar o NGINX.
- Tolerância a falhas: `max_fails=1 fail_timeout=10s` tira por 10 s uma instância que falhou, e `proxy_next_upstream` reenvia a requisição para outra quando a conexão falha. Não há keepalive com o backend: a conexão é aberta a cada requisição, então uma instância morta falha já no connect e até um POST pode ser reenviado com segurança.
- Para conferir, o NGINX devolve o header **`X-Upstream`** com o IP da instância que respondeu, e o log de acesso registra `upstream=<ip>`.

### Volumes

- **`pgdata`** (volume nomeado, montado em `/var/lib/postgresql/data`): os dados do jogo sobrevivem a `docker compose down` e à troca de versão das imagens. Só somem com `docker compose down -v`.
- `./postgres/init` é montado em `/docker-entrypoint-initdb.d` (somente leitura). O script roda uma vez, quando o volume é criado, e cria a tabela `game`. Sem ele, as 3 réplicas subindo juntas executariam o `CREATE TABLE IF NOT EXISTS` da aplicação ao mesmo tempo, e o Postgres pode dar erro de chave duplicada nessa corrida. A tabela é a mesma que a aplicação cria; nela o comando vira no-op.

### Redes

| Rede | Quem está nela | Por quê |
|---|---|---|
| `web` | frontend | Rede de entrada; é a que publica a porta 8000 no host. |
| `app` (`internal`) | frontend, backend | Só o NGINX conversa com o backend. |
| `data` (`internal`) | backend, db | Só o backend conversa com o banco. O NGINX não enxerga o Postgres. |

As redes `internal` não têm saída para fora do Docker.

### Reinício automático e healthchecks

- Todos os serviços têm `restart: unless-stopped`: se o processo principal do container morrer, o Docker sobe o container de novo.
- Healthchecks: `pg_isready` no banco, `wget /nginx-health` no NGINX e `scripts/healthcheck.py` no backend.
- Ordem de subida: o backend espera o banco ficar `healthy` (`depends_on: condition: service_healthy`), porque a aplicação abre a conexão com o banco ao iniciar. O NGINX espera o backend ficar `healthy`.
- **Reconexão com o banco.** A aplicação abre uma única conexão com o Postgres ao subir e não reconecta. Se o banco reiniciar, o `/health` da aplicação continua "ok", mas toda jogada dá erro 500. Duas medidas cobrem isso sem mexer no código:
  - `depends_on: restart: true`: quando o Compose recria o banco (troca de versão), reinicia o backend junto.
  - `scripts/healthcheck.py`: o healthcheck do backend faz uma jogada num jogo-sentinela (`game_id = healthcheck`) pela API do próprio container, o que passa pela conexão da aplicação com o banco. Depois de 3 falhas seguidas, encerra o gunicorn; o container sai e o `restart` o sobe de novo, com uma conexão nova. Num teste reiniciando o Postgres, o jogo voltou a responder em cerca de 30 s, sem intervenção.
- Limites de memória (`deploy.resources.limits`) evitam que um container consuma a máquina toda.

### Atualização trocando a versão da imagem

Toda imagem tem a tag numa variável do `.env`:

| Componente | Variável | Imagem |
|---|---|---|
| Backend | `BACKEND_VERSION` (e `PYTHON_VERSION`, base da imagem) | `guess-game-backend:<versão>` |
| Frontend + NGINX | `FRONTEND_VERSION` (e `NODE_VERSION`, `NGINX_VERSION`, bases da imagem) | `guess-game-frontend:<versão>` |
| Banco | `POSTGRES_VERSION` | `postgres:<versão>` |

Ao trocar uma tag e rodar `docker compose up -d`, o Compose compara a imagem de cada serviço com a do container que está rodando e **recria só o serviço que mudou**. As versões das imagens base estão fixadas (`3.12.16-slim`, `18.17.0-alpine`, `1.28.3-alpine`, `16.16-alpine`) para o build ser reproduzível: o mesmo `.env` gera as mesmas imagens.

## Como instalar

Pré-requisitos: Docker com o plugin Compose v2 (Docker Desktop no Windows ou macOS, Docker Engine no Linux) e Git.

```bash
git clone https://github.com/gabrielf54/guess-game-docker.git
cd guess-game-docker
```

No Windows, se o Git estiver convertendo fins de linha, o `.gitattributes` já força LF nos `.sh` e `.conf`.

## Como rodar

```bash
docker compose up -d --build
```

O primeiro build leva alguns minutos (instala as dependências do Node e do Python). Depois:

```bash
docker compose ps          # todos devem ficar "healthy"
```

Abra **http://localhost:8000**:

1. Em **Maker**, digite uma senha e envie. Guarde o `game_id`.
2. Em **Breaker**, informe o `game_id` e tente adivinhar.

Pela linha de comando:

```bash
curl -X POST -H "Content-Type: application/json" -d '{"password":"docker"}' http://localhost:8000/api/create
# {"game_id":"<id>"}
curl -X POST -H "Content-Type: application/json" -d '{"guess":"dokcer"}' http://localhost:8000/api/guess/<id>
curl -X POST -H "Content-Type: application/json" -d '{"guess":"docker"}' http://localhost:8000/api/guess/<id>
# {"result":"Correct"}
```

Para parar:

```bash
docker compose down        # para e remove os containers; os dados ficam no volume
docker compose down -v     # também apaga o volume (perde os jogos)
```

## Como testar o que foi pedido

**Balanceamento** (cada requisição vai para uma instância diferente):

```bash
for i in 1 2 3 4 5 6; do curl -s -D - -o /dev/null http://localhost:8000/api/health | grep -i x-upstream; done
docker compose logs frontend | grep upstream=      # log do NGINX
docker compose logs backend | grep "POST /guess"   # cada linha mostra a réplica (backend-1, -2, -3)
```

**Persistência:**

```bash
docker compose down
docker compose up -d
# um game_id criado antes continua funcionando
```

**Reinício automático** (o processo principal do container morre e o Docker o sobe de novo):

```bash
docker exec guess-game-backend-2 sh -c 'kill 1'
docker compose ps                                  # backend-2 volta sozinho
docker inspect -f '{{.RestartCount}}' guess-game-backend-2
```

Enquanto a instância está fora, o NGINX manda as jogadas para as outras duas.

Observação: `docker kill` e `docker stop` contam como **parada manual**, e o Docker não aplica a política de restart a containers parados manualmente (comportamento documentado do Docker). Para simular uma queda, mate o processo de dentro do container, como acima. Um container parado manualmente volta com `docker compose up -d`.

**Escalar o backend** sem reiniciar o NGINX:

```bash
docker compose up -d --scale backend=5
```

## Como atualizar cada componente

O procedimento é sempre: trocar a tag no `.env` e rodar `docker compose up -d`. O Compose recria só o serviço cuja imagem mudou; o volume do banco é mantido.

**Backend** (ex.: nova versão do código ou da imagem base):

```bash
# .env: BACKEND_VERSION=1.0.0  ->  BACKEND_VERSION=1.1.0
docker compose build backend
docker compose up -d
```

Só os containers `backend-*` são recriados. O NGINX encontra os IPs novos pelo DNS, sem reiniciar.

**Frontend / NGINX** (ex.: novo build do React ou nova versão do NGINX):

```bash
# .env: FRONTEND_VERSION=1.0.0 -> 1.1.0   (e, se for o caso, NGINX_VERSION=1.28.3-alpine -> 1.28.4-alpine)
docker compose build frontend
docker compose up -d
```

**Banco** (imagem oficial, não tem build):

```bash
# .env: POSTGRES_VERSION=16.16-alpine -> 16.17-alpine
docker compose up -d
```

O Compose baixa a imagem nova, recria o `db` com o mesmo volume e reinicia o backend (`depends_on: restart: true`) para ele reconectar. Troca de versão menor (16.x → 16.y) é só a tag. Troca de versão maior (16 → 17) muda o formato dos arquivos do Postgres: é preciso migrar os dados antes (`pg_dump`/`pg_restore` ou `pg_upgrade`).

**Por que `build <serviço>` e depois `up -d`, e não `up -d --build`:** o `--build` reconstrói todas as imagens. Mesmo sem mudança, o BuildKit grava metadados novos (attestations) e a imagem ganha outro ID, então o Compose recriaria também os serviços que não mudaram. Construindo só o serviço alterado, só ele é recriado.

**Voltar uma versão:** basta pôr a tag anterior no `.env` e rodar `docker compose up -d` (a imagem antiga continua no Docker local).

## Código da aplicação sem alteração

O histórico do repositório original foi preservado. Para conferir que o código da aplicação não mudou desde o último commit do autor original (`2c15943`):

```bash
git diff --stat 2c15943 HEAD -- guess repository run.py requirements.txt start-backend.sh frontend/src frontend/public frontend/package.json frontend/package-lock.json
# (saída vazia)
```
