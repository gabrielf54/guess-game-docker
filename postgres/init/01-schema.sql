-- Roda uma vez, quando o volume do Postgres é criado.
-- É a mesma tabela que o backend cria em repository/postgres.py.
-- Criá-la aqui evita que as várias instâncias do backend, subindo ao mesmo
-- tempo, executem CREATE TABLE em paralelo (o Postgres pode dar erro de
-- chave duplicada em pg_type nessa corrida). No backend o comando vira no-op.
CREATE TABLE IF NOT EXISTS game (
    game_id TEXT PRIMARY KEY,
    password TEXT,
    attempts INTEGER
);
