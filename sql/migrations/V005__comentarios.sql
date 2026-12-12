-- V005: documentação no próprio banco (COMMENT ON).
-- O dicionário de dados em docs/dicionario/ é gerado a partir destes comentários
-- com `make dicionario`. Colunas com dado pessoal começam com "[PII]".

-- Colunas técnicas repetidas em todas as tabelas do core
DO $$
DECLARE
  t TEXT;
BEGIN
  FOREACH t IN ARRAY ARRAY['produto', 'assessoria', 'cliente', 'contrato', 'parcela',
                           'acordo', 'parcela_acordo', 'pagamento', 'acao_cobranca']
  LOOP
    EXECUTE format('COMMENT ON COLUMN core.%I.created_at IS %L', t,
      'Momento em que a linha foi inserida no sistema (relógio do banco, UTC).');
    EXECUTE format('COMMENT ON COLUMN core.%I.updated_at IS %L', t,
      'Momento da última alteração, mantido por trigger. Base da ingestão incremental.');
  END LOOP;
END;
$$;

COMMENT ON SCHEMA core IS 'Banco transacional (OLTP) da Lumen Crédito, empresa fictícia. Dados 100% sintéticos.';

-- produto ---------------------------------------------------------------------
COMMENT ON TABLE core.produto IS 'Produtos de crédito oferecidos. Uma linha por produto.';
COMMENT ON COLUMN core.produto.produto_id IS 'Identificador do produto.';
COMMENT ON COLUMN core.produto.nome IS 'Nome comercial do produto.';
COMMENT ON COLUMN core.produto.tipo IS 'Família do produto: emprestimo_pessoal, parcelamento ou antecipacao.';

-- assessoria ------------------------------------------------------------------
COMMENT ON TABLE core.assessoria IS 'Quem executa ações de cobrança: equipe interna ou assessorias terceirizadas (fictícias).';
COMMENT ON COLUMN core.assessoria.assessoria_id IS 'Identificador da assessoria.';
COMMENT ON COLUMN core.assessoria.nome IS 'Nome da assessoria (fictício).';
COMMENT ON COLUMN core.assessoria.tipo IS 'interna ou terceirizada.';

-- cliente ---------------------------------------------------------------------
COMMENT ON TABLE core.cliente IS 'Pessoas físicas clientes. Uma linha por cliente; a faixa de score muda com o tempo (fonte do SCD2).';
COMMENT ON COLUMN core.cliente.cliente_id IS 'Identificador do cliente.';
COMMENT ON COLUMN core.cliente.cpf IS '[PII] CPF fictício, 11 dígitos sem máscara. Pseudonimizado na silver.';
COMMENT ON COLUMN core.cliente.nome IS '[PII] Nome fictício. Não passa da camada bronze.';
COMMENT ON COLUMN core.cliente.data_nascimento IS '[PII] Data de nascimento fictícia.';
COMMENT ON COLUMN core.cliente.email IS '[PII] E-mail no domínio reservado example.com.';
COMMENT ON COLUMN core.cliente.telefone IS '[PII] Telefone fictício. Campo legado sem validação: formatos variam.';
COMMENT ON COLUMN core.cliente.uf IS 'Unidade da federação de residência (sigla).';
COMMENT ON COLUMN core.cliente.cidade IS 'Cidade de residência. Texto livre: grafias variam (acentos, caixa, espaços).';
COMMENT ON COLUMN core.cliente.renda_mensal IS 'Renda mensal declarada, em reais.';
COMMENT ON COLUMN core.cliente.faixa_score IS 'Faixa de score de crédito atual, de A (menor risco) a E (maior risco).';
COMMENT ON COLUMN core.cliente.data_cadastro IS 'Data de negócio do cadastro.';
COMMENT ON COLUMN core.cliente.deleted_at IS 'Exclusão lógica: preenchido quando o cliente é removido.';

-- contrato --------------------------------------------------------------------
COMMENT ON TABLE core.contrato IS 'Contratos de crédito. Uma linha por contrato.';
COMMENT ON COLUMN core.contrato.contrato_id IS 'Identificador do contrato.';
COMMENT ON COLUMN core.contrato.cliente_id IS 'Cliente titular (core.cliente).';
COMMENT ON COLUMN core.contrato.produto_id IS 'Produto contratado (core.produto).';
COMMENT ON COLUMN core.contrato.data_contratacao IS 'Data de negócio da contratação. Define a safra (AAAA-MM).';
COMMENT ON COLUMN core.contrato.valor_principal IS 'Valor emprestado, em reais.';
COMMENT ON COLUMN core.contrato.taxa_juros_am IS 'Taxa de juros ao mês, em fração (0.0350 = 3,5% a.m.).';
COMMENT ON COLUMN core.contrato.qtd_parcelas IS 'Número de parcelas do contrato.';
COMMENT ON COLUMN core.contrato.canal_originacao IS 'Canal de venda: app, site ou parceiro.';
COMMENT ON COLUMN core.contrato.status IS 'ativo, quitado, renegociado (em acordo ativo) ou cancelado.';
COMMENT ON COLUMN core.contrato.deleted_at IS 'Exclusão lógica: preenchido quando o contrato é removido.';

-- parcela ---------------------------------------------------------------------
COMMENT ON TABLE core.parcela IS 'Parcelas originais do contrato (Tabela Price). Uma linha por parcela.';
COMMENT ON COLUMN core.parcela.parcela_id IS 'Identificador da parcela.';
COMMENT ON COLUMN core.parcela.contrato_id IS 'Contrato da parcela (core.contrato).';
COMMENT ON COLUMN core.parcela.numero IS 'Número da parcela no contrato, a partir de 1.';
COMMENT ON COLUMN core.parcela.data_vencimento IS 'Vencimento, sempre em dia útil.';
COMMENT ON COLUMN core.parcela.valor_parcela IS 'Valor da parcela, em reais, sem juros de mora.';
COMMENT ON COLUMN core.parcela.status IS 'aberta, paga ou renegociada (incluída num acordo).';

-- acordo ----------------------------------------------------------------------
COMMENT ON TABLE core.acordo IS 'Renegociações de dívida de contratos em default. Uma linha por acordo.';
COMMENT ON COLUMN core.acordo.acordo_id IS 'Identificador do acordo.';
COMMENT ON COLUMN core.acordo.contrato_id IS 'Contrato renegociado (core.contrato).';
COMMENT ON COLUMN core.acordo.data_acordo IS 'Data de negócio em que o acordo foi firmado.';
COMMENT ON COLUMN core.acordo.valor_divida IS 'Soma das parcelas em aberto incluídas no acordo, em reais.';
COMMENT ON COLUMN core.acordo.valor_acordado IS 'Valor a pagar após o desconto, em reais.';
COMMENT ON COLUMN core.acordo.qtd_parcelas IS 'Número de parcelas do acordo.';
COMMENT ON COLUMN core.acordo.status IS 'ativo, quitado ou quebrado (parcela do acordo atrasou além do limite).';

-- parcela_acordo --------------------------------------------------------------
COMMENT ON TABLE core.parcela_acordo IS 'Parcelas de um acordo. Uma linha por parcela do acordo.';
COMMENT ON COLUMN core.parcela_acordo.parcela_acordo_id IS 'Identificador da parcela do acordo.';
COMMENT ON COLUMN core.parcela_acordo.acordo_id IS 'Acordo da parcela (core.acordo).';
COMMENT ON COLUMN core.parcela_acordo.numero IS 'Número da parcela no acordo, a partir de 1.';
COMMENT ON COLUMN core.parcela_acordo.data_vencimento IS 'Vencimento da parcela do acordo, em dia útil.';
COMMENT ON COLUMN core.parcela_acordo.valor IS 'Valor da parcela do acordo, em reais.';
COMMENT ON COLUMN core.parcela_acordo.status IS 'aberta, paga ou cancelada (acordo quebrado).';

-- pagamento -------------------------------------------------------------------
COMMENT ON TABLE core.pagamento IS 'Pagamentos recebidos. Uma linha por evento do gateway; pode haver duplicidade proposital.';
COMMENT ON COLUMN core.pagamento.pagamento_id IS 'Identificador interno do pagamento.';
COMMENT ON COLUMN core.pagamento.parcela_id IS 'Parcela original paga (core.parcela). Nulo se for parcela de acordo.';
COMMENT ON COLUMN core.pagamento.parcela_acordo_id IS 'Parcela de acordo paga (core.parcela_acordo). Nulo se for parcela original.';
COMMENT ON COLUMN core.pagamento.id_transacao_gateway IS 'Id da transação no gateway. NÃO é único: reenvios geram duplicatas, deduplicadas na silver.';
COMMENT ON COLUMN core.pagamento.pago_em IS 'Momento efetivo do pagamento (UTC). Pode ser anterior ao registro no sistema.';
COMMENT ON COLUMN core.pagamento.valor IS 'Valor pago, em reais.';
COMMENT ON COLUMN core.pagamento.meio IS 'pix, boleto ou debito.';

-- acao_cobranca ---------------------------------------------------------------
COMMENT ON TABLE core.acao_cobranca IS 'Ações da régua de cobrança. Uma linha por ação executada.';
COMMENT ON COLUMN core.acao_cobranca.acao_id IS 'Identificador da ação.';
COMMENT ON COLUMN core.acao_cobranca.contrato_id IS 'Contrato cobrado (core.contrato).';
COMMENT ON COLUMN core.acao_cobranca.assessoria_id IS 'Quem executou a ação (core.assessoria).';
COMMENT ON COLUMN core.acao_cobranca.canal IS 'sms, email, whatsapp, ligacao ou carta.';
COMMENT ON COLUMN core.acao_cobranca.executada_em IS 'Momento da ação (UTC), sempre em horário comercial de Brasília.';
COMMENT ON COLUMN core.acao_cobranca.resultado IS 'entregue, nao_entregue, contato_efetivo, promessa_pagamento ou sem_contato.';
COMMENT ON COLUMN core.acao_cobranca.custo IS 'Custo unitário da ação, em reais.';

-- sim -------------------------------------------------------------------------
COMMENT ON SCHEMA sim IS 'Controle do simulador de dados sintéticos.';
COMMENT ON TABLE sim.controle IS 'Estado do simulador: última data simulada, semente e hash da configuração.';
COMMENT ON COLUMN sim.controle.chave IS 'Nome do parâmetro de controle.';
COMMENT ON COLUMN sim.controle.valor IS 'Valor do parâmetro, em texto.';
COMMENT ON COLUMN sim.controle.atualizado_em IS 'Momento da última alteração.';

-- etl -------------------------------------------------------------------------
COMMENT ON SCHEMA etl IS 'Controle e auditoria do pipeline de dados.';
COMMENT ON TABLE etl.watermarks IS 'Até onde cada tabela de cada fonte já foi extraída.';
COMMENT ON COLUMN etl.watermarks.fonte IS 'Fonte de dados (ex.: postgres).';
COMMENT ON COLUMN etl.watermarks.tabela IS 'Tabela da fonte.';
COMMENT ON COLUMN etl.watermarks.valor IS 'Maior updated_at já extraído com segurança (limite superior da última execução).';
COMMENT ON COLUMN etl.watermarks.atualizado_em IS 'Momento em que o watermark avançou.';

COMMENT ON TABLE etl.execucoes IS 'Auditoria: uma linha por passo executado do pipeline.';
COMMENT ON COLUMN etl.execucoes.execucao_id IS 'Identificador da linha de auditoria.';
COMMENT ON COLUMN etl.execucoes.run_id IS 'Identificador da execução do pipeline.';
COMMENT ON COLUMN etl.execucoes.passo IS 'Passo do pipeline (ex.: ingestao_bronze).';
COMMENT ON COLUMN etl.execucoes.entidade IS 'Tabela ou série processada.';
COMMENT ON COLUMN etl.execucoes.data_execucao IS 'Data lógica da execução.';
COMMENT ON COLUMN etl.execucoes.inicio IS 'Início do passo (UTC).';
COMMENT ON COLUMN etl.execucoes.fim IS 'Fim do passo (UTC).';
COMMENT ON COLUMN etl.execucoes.status IS 'sucesso, sem_dados, pulado ou falha.';
COMMENT ON COLUMN etl.execucoes.linhas_lidas IS 'Linhas lidas da fonte.';
COMMENT ON COLUMN etl.execucoes.linhas_gravadas IS 'Linhas gravadas no destino.';
COMMENT ON COLUMN etl.execucoes.wm_inicio IS 'Limite inferior usado na extração (watermark menos a janela de segurança).';
COMMENT ON COLUMN etl.execucoes.wm_fim IS 'Limite superior usado na extração.';
COMMENT ON COLUMN etl.execucoes.arquivo IS 'Arquivo gravado na bronze, se houver.';
COMMENT ON COLUMN etl.execucoes.mensagem IS 'Detalhe ou mensagem de erro.';
