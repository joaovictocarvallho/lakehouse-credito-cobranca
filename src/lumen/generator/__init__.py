"""Gerador de dados sintéticos da Lumen Crédito (Etapa 3).

O gerador cria uma *linha do tempo* determinística: para cada linha de cada
tabela, a data em que ela passa a existir no sistema e as mudanças que ela
sofre depois (uma parcela que é paga, um contrato que é renegociado...).
A carga no banco materializa essa linha do tempo até uma data:

- `bootstrap`: carrega tudo o que existia até `data_bootstrap`;
- `daily`: avança dia a dia, inserindo as linhas novas e aplicando os updates.
"""
