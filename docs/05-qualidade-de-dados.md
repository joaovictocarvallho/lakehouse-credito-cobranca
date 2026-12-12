# Qualidade de dados

**Status:** catálogo proposto (Etapa 7). As regras ficam em [`config/regras_qualidade.yaml`](../config/regras_qualidade.yaml); a implementação virá na Etapa 7, primeiro com um motor mínimo próprio em PySpark e depois com PyDeequ (ver [ADR-0004](adr/0004-versoes-spark-delta-pydeequ.md)).

## Conceitos

- **Dimensões de qualidade:** completude (o dado está lá?), unicidade (aparece uma vez só?), validade (está no formato e no domínio certos?), integridade (as referências existem?), consistência (bate com outros dados?) e atualidade (chegou a tempo?).
- **Regra bloqueante:** o registro vai para a **quarentena**, com o motivo. Se a proporção de registros rejeitados passar do limiar, o passo do pipeline falha.
- **Regra de alerta:** o resultado é registrado e o pipeline segue.
- **Transformação não é regra:** padronizar a grafia da cidade é transformação (silver). A regra verifica se, depois de padronizada, a cidade é reconhecida.

## Catálogo

| ID | Tabela | Dimensão | Regra | Severidade | Problema injetado que detecta |
| --- | --- | --- | --- | --- | --- |
| QR-001 | parcela | completude | Contrato, vencimento e valor preenchidos | bloqueante | |
| QR-002 | pagamento | completude | Momento, valor e id do gateway preenchidos | bloqueante | |
| QR-003 | pagamento | unicidade | Um pagamento por `id_transacao_gateway` (deduplica) | alerta | Pagamento duplicado |
| QR-004 | parcela | unicidade | Uma parcela por (contrato, número) | bloqueante | |
| QR-005 | parcela | validade | Valor positivo | bloqueante | |
| QR-006 | cliente | validade | UF entre as 27 siglas | bloqueante | |
| QR-007 | cliente | validade | CPF com dígitos verificadores válidos | bloqueante | |
| QR-008 | cliente | validade | Telefone normalizado no formato padrão | alerta | Telefone mal formatado |
| QR-009 | pagamento | validade | Nenhum pagamento no futuro | bloqueante | |
| QR-010 | parcela | integridade | Contrato existe | bloqueante | |
| QR-011 | pagamento | integridade | Parcela (ou parcela de acordo) existe | bloqueante | |
| QR-012 | cliente | consistência | Cidade padronizada é conhecida | alerta | Grafia de cidade |
| QR-013 | pagamento | consistência | Valor pago = valor da parcela | alerta | |
| QR-014 | pagamento | consistência | Registrado até 1 dia após o pagamento | alerta | Registro tardio |
| QR-015 | acordo | consistência | Valor acordado ≤ dívida | bloqueante | |
| QR-016 | todas | atualidade | Silver atualizada nas últimas 26 h | alerta | |
| QR-017 | todas | completude | Bronze = silver + quarentena (reconciliação) | bloqueante | |

O teste [`tests/unit/test_regras_qualidade.py`](../tests/unit/test_regras_qualidade.py) garante que: cada problema injetado pelo gerador é coberto por pelo menos uma regra; toda dimensão tem regra; todo ID do YAML aparece nesta tabela.

## Procedimento de revisão da quarentena

1. Consultar os registros rejeitados e os motivos (tabela de quarentena da silver, Etapa 7).
2. Decidir, para cada motivo: corrigir a regra, corrigir a origem ou descartar.
3. Reprocessar a partição da bronze correspondente; o `MERGE` da silver é idempotente.
4. Registrar a decisão no diário.

## Pontos para revisar

- [ ] Limiares: começar com 0% para bloqueantes é rígido; ajustar com justificativa escrita.
- [ ] QR-010 e QR-011 podem disparar quando um filho chega antes do pai (ingestão fora de ordem). Quarentena + reprocessamento resolve, mas vale medir a frequência.
- [ ] QR-016 depende da frequência do pipeline (diária, na Etapa 10).
