# contexto do build é a raiz (usa frontend/ e nginx/)
ARG NODE_VERSION=18.17.0-alpine
ARG NGINX_VERSION=1.28.3-alpine

FROM node:${NODE_VERSION} AS build
WORKDIR /app

# não baixa o binário do cypress
ENV CYPRESS_INSTALL_BINARY=0

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./

ARG REACT_APP_BACKEND_URL=/api
ENV REACT_APP_BACKEND_URL=${REACT_APP_BACKEND_URL}
RUN npm run build

FROM nginx:${NGINX_VERSION}
COPY nginx/default.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/build /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1/nginx-health || exit 1
