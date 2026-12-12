-- V002: controle do simulador.
-- O gerador avança a operação por "dias de negócio". A data simulada atual
-- fica aqui, e as views operacionais a usam como "hoje".

CREATE SCHEMA IF NOT EXISTS sim;

CREATE TABLE sim.controle (
  chave          TEXT PRIMARY KEY,
  valor          TEXT NOT NULL,
  atualizado_em  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Data de negócio corrente: a última data simulada ou, sem simulação, a data do servidor.
CREATE OR REPLACE FUNCTION sim.data_atual() RETURNS DATE AS $$
  SELECT COALESCE(
    (SELECT valor::DATE FROM sim.controle WHERE chave = 'ultima_data'),
    CURRENT_DATE
  );
$$ LANGUAGE sql STABLE;
