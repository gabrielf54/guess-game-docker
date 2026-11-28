"""Healthcheck do container do backend.

A aplicação abre uma única conexão com o Postgres quando sobe e não reconecta.
Se o banco reiniciar, a rota /health continua respondendo "ok", mas toda jogada
passa a dar erro 500. Por isso o teste aqui passa pelo banco:

1. garante que existe um jogo-sentinela "healthcheck" na tabela game;
2. faz uma jogada nele pela API do próprio container (POST /guess/healthcheck),
   o que usa a conexão da aplicação com o banco.

Depois de MAX_FALHAS falhas seguidas, o script encerra o processo principal
(gunicorn, PID 1). O container sai e a política "restart: unless-stopped" do
Compose o sobe de novo, com uma conexão nova. O código da aplicação não muda.
"""
import json
import os
import pathlib
import signal
import sys
import urllib.request

import psycopg2

CONTADOR = pathlib.Path("/tmp/healthcheck-falhas")
MAX_FALHAS = int(os.environ.get("HEALTHCHECK_MAX_FALHAS", "3"))
JOGO = "healthcheck"
SENHA_BASE64 = "aGVhbHRoY2hlY2s="  # base64 de "healthcheck", como o backend grava


def garantir_jogo_sentinela():
    conn = psycopg2.connect(
        dbname=os.environ["FLASK_DB_NAME"],
        user=os.environ["FLASK_DB_USER"],
        password=os.environ["FLASK_DB_PASSWORD"],
        host=os.environ["FLASK_DB_HOST"],
        port=os.environ.get("FLASK_DB_PORT", "5432"),
        connect_timeout=2,
    )
    try:
        with conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO game (game_id, password, attempts) VALUES (%s, %s, 0) "
                "ON CONFLICT (game_id) DO NOTHING",
                (JOGO, SENHA_BASE64),
            )
    finally:
        conn.close()


def jogar_pela_api():
    req = urllib.request.Request(
        f"http://127.0.0.1:5000/guess/{JOGO}",
        data=json.dumps({"guess": "healthcheck"}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=2) as resp:
        resultado = json.load(resp).get("result")
    if resultado != "Correct":
        raise RuntimeError(f"resposta inesperada: {resultado}")


def main():
    try:
        garantir_jogo_sentinela()
        jogar_pela_api()
    except Exception as erro:  # qualquer falha conta
        falhas = int(CONTADOR.read_text() or 0) + 1 if CONTADOR.exists() else 1
        print(f"healthcheck falhou ({falhas}/{MAX_FALHAS}): {erro}")
        if falhas >= MAX_FALHAS:
            CONTADOR.unlink(missing_ok=True)
            print("encerrando o processo principal para o container reiniciar")
            os.kill(1, signal.SIGTERM)
        else:
            CONTADOR.write_text(str(falhas))
        sys.exit(1)

    CONTADOR.unlink(missing_ok=True)
    print("ok")


if __name__ == "__main__":
    main()
