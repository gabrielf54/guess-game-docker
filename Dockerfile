ARG PYTHON_VERSION=3.12.16-slim
FROM python:${PYTHON_VERSION}

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# gunicorn no lugar do flask run
COPY requirements.txt .
RUN pip install -r requirements.txt gunicorn==23.0.0

COPY run.py .
COPY guess/ guess/
COPY repository/ repository/

COPY scripts/healthcheck.py /usr/local/bin/healthcheck.py

RUN useradd --system --no-create-home app
USER app

EXPOSE 5000

HEALTHCHECK --interval=10s --timeout=5s --start-period=15s --retries=3 \
    CMD python /usr/local/bin/healthcheck.py || exit 1

CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "--access-logfile", "-", "run:app"]
