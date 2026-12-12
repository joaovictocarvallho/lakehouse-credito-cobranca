-- V003: views operacionais (uso do dia a dia da cobrança, não analítico).

-- Parcelas vencidas e não pagas na data de negócio corrente.
CREATE OR REPLACE VIEW core.vw_parcelas_vencidas AS
SELECT
  p.parcela_id,
  p.contrato_id,
  c.cliente_id,
  p.numero,
  p.data_vencimento,
  p.valor_parcela,
  sim.data_atual() - p.data_vencimento AS dias_atraso
FROM core.parcela AS p
JOIN core.contrato AS c ON c.contrato_id = p.contrato_id
WHERE p.status = 'aberta'
  AND p.data_vencimento < sim.data_atual()
  AND c.deleted_at IS NULL;

-- Situação resumida de cada contrato na data de negócio corrente.
-- O atraso segue o ADR-0003: parcela em aberto mais antiga, dias corridos.
CREATE OR REPLACE VIEW core.vw_resumo_contrato AS
SELECT
  c.contrato_id,
  c.cliente_id,
  c.status,
  COUNT(*)                                           AS qtd_parcelas,
  COUNT(*) FILTER (WHERE p.status = 'paga')           AS qtd_pagas,
  COUNT(*) FILTER (WHERE p.status = 'aberta')         AS qtd_abertas,
  COALESCE(SUM(p.valor_parcela) FILTER (WHERE p.status = 'aberta'), 0) AS saldo_devedor,
  COALESCE(SUM(p.valor_parcela) FILTER (
    WHERE p.status = 'aberta' AND p.data_vencimento < sim.data_atual()), 0) AS saldo_vencido,
  GREATEST(0, sim.data_atual() - MIN(p.data_vencimento) FILTER (
    WHERE p.status = 'aberta' AND p.data_vencimento < sim.data_atual()))   AS dias_atraso
FROM core.contrato AS c
JOIN core.parcela AS p ON p.contrato_id = c.contrato_id
WHERE c.deleted_at IS NULL
GROUP BY c.contrato_id, c.cliente_id, c.status;
