-- V004: controle da ingestão (watermarks e auditoria de execuções).

CREATE SCHEMA IF NOT EXISTS etl;

-- Até onde cada tabela já foi extraída. Só avança depois que o arquivo
-- da bronze foi gravado com sucesso.
CREATE TABLE etl.watermarks (
  fonte          TEXT NOT NULL,
  tabela         TEXT NOT NULL,
  valor          TIMESTAMPTZ NOT NULL,
  atualizado_em  TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (fonte, tabela)
);

-- Uma linha por passo executado: base da observabilidade do pipeline.
CREATE TABLE etl.execucoes (
  execucao_id      BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  run_id           TEXT NOT NULL,
  passo            TEXT NOT NULL,
  entidade         TEXT NOT NULL,
  data_execucao    DATE NOT NULL,
  inicio           TIMESTAMPTZ NOT NULL,
  fim              TIMESTAMPTZ,
  status           TEXT NOT NULL CHECK (status IN ('sucesso', 'sem_dados', 'pulado', 'falha')),
  linhas_lidas     INT,
  linhas_gravadas  INT,
  wm_inicio        TIMESTAMPTZ,
  wm_fim           TIMESTAMPTZ,
  arquivo          TEXT,
  mensagem         TEXT
);

CREATE INDEX ix_execucoes_run ON etl.execucoes (run_id);
CREATE INDEX ix_execucoes_entidade_inicio ON etl.execucoes (entidade, inicio DESC);
