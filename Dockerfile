# Imagem do backend (Flask) do jogo de adivinhação.
# O enunciado pede Python 3.12: a versão exata vem do build arg.
ARG PYTHON_VERSION=3.12.16-slim
FROM python:${PYTHON_VERSION}

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependências primeiro: a camada fica em cache enquanto o requirements.txt não muda.
# O gunicorn não faz parte do código da aplicação; é só o servidor WSGI de produção
# (o "flask run" do start-backend.sh é o servidor de desenvolvimento).
COPY requirements.txt .
RUN pip install -r requirements.txt gunicorn==23.0.0

# Só o código do backend entra na imagem.
COPY run.py .
COPY guess/ guess/
COPY repository/ repository/

# Script de healthcheck (infraestrutura, não faz parte da aplicação).
COPY scripts/healthcheck.py /usr/local/bin/healthcheck.py

# Não roda como root.
RUN useradd --system --no-create-home app
USER app

EXPOSE 5000

# Testa a API passando pelo banco; após 3 falhas seguidas o script encerra o
# gunicorn e o restart do Compose sobe o container de novo (ver o script).
HEALTHCHECK --interval=10s --timeout=5s --start-period=15s --retries=3 \
    CMD python /usr/local/bin/healthcheck.py || exit 1

# 2 workers por instância; o balanceamento entre instâncias fica com o NGINX.
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--access-logfile", "-", "run:app"]
