-- cria a tabela antes dos backends subirem (os 3 criando juntos dava erro)
CREATE TABLE IF NOT EXISTS game (
    game_id TEXT PRIMARY KEY,
    password TEXT,
    attempts INTEGER
);
