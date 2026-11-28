# Imagem do frontend: build do React com Node 18 e entrega pelo NGINX,
# que também é o proxy reverso e o balanceador do backend.
# Contexto de build: raiz do repositório (precisa de frontend/ e nginx/).
ARG NODE_VERSION=18.17.0-alpine
ARG NGINX_VERSION=1.28.3-alpine

# Etapa 1: gera o build estático do React.
FROM node:${NODE_VERSION} AS build
WORKDIR /app

# O Cypress (testes e2e) está nas devDependencies; o binário dele não é
# necessário para o build e pesa centenas de MB.
ENV CYPRESS_INSTALL_BINARY=0

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./

# O frontend chama ${REACT_APP_BACKEND_URL}/create e /guess/<id>.
# Com "/api" as chamadas vão para o mesmo NGINX que serve a página,
# que repassa ao backend (sem CORS e sem expor o backend).
ARG REACT_APP_BACKEND_URL=/api
ENV REACT_APP_BACKEND_URL=${REACT_APP_BACKEND_URL}
RUN npm run build

# Etapa 2: NGINX servindo o build e fazendo o proxy da API.
FROM nginx:${NGINX_VERSION}
COPY nginx/default.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/build /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1/nginx-health || exit 1
