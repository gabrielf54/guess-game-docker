"""Healthcheck do backend: faz uma jogada passando pelo banco.
A app não reconecta se o postgres reiniciar, então depois de 3 falhas
mata o gunicorn (PID 1) e o restart do compose sobe o container de novo.
"""
import json
import os
import pathlib
import signal
import sys
import urllib.request

import psycopg2

FAIL_FILE = pathlib.Path("/tmp/healthcheck-fails")
MAX_FAILS = int(os.environ.get("HEALTHCHECK_MAX_FAILS", "3"))
GAME_ID = "healthcheck"
PASSWORD_B64 = "aGVhbHRoY2hlY2s="


def ensure_game():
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
                (GAME_ID, PASSWORD_B64),
            )
    finally:
        conn.close()


def guess_via_api():
    req = urllib.request.Request(
        f"http://127.0.0.1:5000/guess/{GAME_ID}",
        data=json.dumps({"guess": "healthcheck"}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=2) as resp:
        result = json.load(resp).get("result")
    if result != "Correct":
        raise RuntimeError(f"unexpected result: {result}")


def main():
    try:
        ensure_game()
        guess_via_api()
    except Exception as err:
        fails = int(FAIL_FILE.read_text() or 0) + 1 if FAIL_FILE.exists() else 1
        print(f"healthcheck failed ({fails}/{MAX_FAILS}): {err}")
        if fails >= MAX_FAILS:
            FAIL_FILE.unlink(missing_ok=True)
            print("killing gunicorn")
            os.kill(1, signal.SIGTERM)
        else:
            FAIL_FILE.write_text(str(fails))
        sys.exit(1)

    FAIL_FILE.unlink(missing_ok=True)
    print("ok")


if __name__ == "__main__":
    main()
