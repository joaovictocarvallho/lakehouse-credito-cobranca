"""Regras de comportamento da carteira simulada.

Cada cliente usa o próprio gerador aleatório, derivado da semente e do seu id.
Assim o resultado é determinístico: mesma semente e mesma configuração geram
exatamente os mesmos dados (ver `LinhaDoTempo.assinatura`).

Resumo das regras (parâmetros em config/simulacao.yaml):

1. Clientes entram ao longo do horizonte; a faixa de score pode mudar todo mês.
2. Cada contrato gera parcelas pela Tabela Price, com vencimento em dia útil.
3. Cada parcela pode: ser paga em dia; atrasar e ser recuperada pela régua de
   cobrança; ou iniciar o default do contrato (a partir daí nada é pago).
4. A régua dispara ações por dias de atraso; uma ação com contato pode levar
   a pagamento em até 7 dias, com probabilidade que depende do canal.
5. Contratos em default podem receber um acordo com desconto, que pode ser
   quitado ou quebrado.
6. Problemas de qualidade são injetados de propósito (ver `sujeira`).
"""

from __future__ import annotations

import random
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from faker import Faker

from lumen.generator.calendario import (
    dinheiro,
    meses_entre,
    momento_utc,
    proximo_dia_util,
    somar_meses,
    valor_parcela_price,
)
from lumen.generator.documentos import (
    CIDADES,
    gerar_cpf,
    gerar_email,
    gerar_telefone,
    variante_de_grafia,
)
from lumen.generator.linha_do_tempo import Linha, LinhaDoTempo
from lumen.generator.parametros import FAIXAS, Parametros, PassoRegua, Produto

MULTIPLICADOR_SEMENTE = 1_000_003


def _escolher(rng: random.Random, pesos: dict[Any, float]) -> Any:
    opcoes = list(pesos)
    return rng.choices(opcoes, weights=[pesos[o] for o in opcoes], k=1)[0]


class Simulador:
    def __init__(self, parametros: Parametros) -> None:
        self.p = parametros
        self.ld = LinhaDoTempo()
        self._proximo_id: dict[str, int] = defaultdict(int)
        self._cpfs: set[str] = set()
        self._fake = Faker("pt_BR")

    # ------------------------------------------------------------------ utilidades
    def _novo_id(self, tabela: str) -> int:
        self._proximo_id[tabela] += 1
        return self._proximo_id[tabela]

    @property
    def _fim(self) -> date:
        return self.p.data_fim

    # ------------------------------------------------------------------ entrada
    def gerar(self) -> LinhaDoTempo:
        self._gerar_dominios()
        for cliente_id in range(1, self.p.clientes + 1):
            rng = random.Random(self.p.semente * MULTIPLICADOR_SEMENTE + cliente_id)
            self._gerar_cliente(rng, cliente_id)
        return self.ld

    def _gerar_dominios(self) -> None:
        inicio = self.p.data_inicio
        for produto in self.p.produtos:
            self.ld.adicionar(
                "produto",
                Linha(
                    produto.id,
                    inicio,
                    {"produto_id": produto.id, "nome": produto.nome, "tipo": produto.tipo},
                ),
            )
        for assessoria in self.p.assessorias:
            self.ld.adicionar(
                "assessoria",
                Linha(
                    assessoria["id"],
                    inicio,
                    {
                        "assessoria_id": assessoria["id"],
                        "nome": assessoria["nome"],
                        "tipo": assessoria["tipo"],
                    },
                ),
            )

    # ------------------------------------------------------------------ clientes
    def _gerar_cliente(self, rng: random.Random, cliente_id: int) -> None:
        p = self.p
        dias_horizonte = (self._fim - timedelta(days=30) - p.data_inicio).days
        # mais clientes no fim do horizonte: empresa em crescimento
        data_cadastro = p.data_inicio + timedelta(days=int(rng.random() ** 0.8 * dias_horizonte))

        faixa = _escolher(rng, {f: p.faixas[f].peso for f in FAIXAS})
        self._fake.seed_instance(p.semente * 7919 + cliente_id)
        nome = self._fake.name()

        cidade, uf, ddd, _ = rng.choices(CIDADES, weights=[c[3] for c in CIDADES], k=1)[0]
        if rng.random() < p.sujeira["p_cidade_grafia_variante"]:
            cidade = variante_de_grafia(rng, cidade)

        cpf = gerar_cpf(rng)
        while cpf in self._cpfs:
            cpf = gerar_cpf(rng)
        self._cpfs.add(cpf)

        idade_dias = rng.randint(18 * 365 + 5, 75 * 365)
        renda = rng.lognormvariate(0, 0.4) * p.faixas[faixa].renda_media

        cliente = self.ld.adicionar(
            "cliente",
            Linha(
                cliente_id,
                data_cadastro,
                {
                    "cliente_id": cliente_id,
                    "cpf": cpf,
                    "nome": nome,
                    "data_nascimento": data_cadastro - timedelta(days=idade_dias),
                    "email": gerar_email(nome, cliente_id),
                    "telefone": gerar_telefone(
                        rng, ddd, rng.random() < p.sujeira["p_telefone_mal_formatado"]
                    ),
                    "uf": uf,
                    "cidade": cidade,
                    "renda_mensal": dinheiro(renda),
                    "faixa_score": faixa,
                    "data_cadastro": data_cadastro,
                },
            ),
        )
        historico_faixa = self._evoluir_score(rng, cliente, faixa)
        self._gerar_contratos(rng, cliente_id, data_cadastro, historico_faixa)

    def _evoluir_score(
        self, rng: random.Random, cliente: Linha, faixa: str
    ) -> list[tuple[date, str]]:
        """Muda a faixa de score mês a mês (fonte do histórico SCD2 no DW)."""
        historico = [(cliente.registro, faixa)]
        mes = 1
        while (dia := somar_meses(cliente.registro, mes)) <= self._fim:
            if rng.random() < self.p.mudanca_score_mensal:
                indice = FAIXAS.index(faixa) + rng.choice((-1, 1))
                nova = FAIXAS[min(max(indice, 0), len(FAIXAS) - 1)]
                if nova != faixa:
                    faixa = nova
                    cliente.mudar(dia, faixa_score=faixa)
                    historico.append((dia, faixa))
            mes += 1
        return historico

    @staticmethod
    def _faixa_em(historico: list[tuple[date, str]], dia: date) -> str:
        faixa = historico[0][1]
        for quando, valor in historico:
            if quando <= dia:
                faixa = valor
        return faixa

    # ------------------------------------------------------------------ contratos
    def _gerar_contratos(
        self,
        rng: random.Random,
        cliente_id: int,
        data_cadastro: date,
        historico_faixa: list[tuple[date, str]],
    ) -> None:
        quantidade = _escolher(rng, self.p.contratos_por_cliente)
        dia = data_cadastro + timedelta(days=rng.randint(0, 10))
        for _ in range(quantidade):
            if dia > self._fim:
                break
            produto = rng.choices(
                self.p.produtos, weights=[pr.peso for pr in self.p.produtos], k=1
            )[0]
            canal = _escolher(rng, {c: v["peso"] for c, v in self.p.canais_originacao.items()})
            faixa = self._faixa_em(historico_faixa, dia)
            self._gerar_contrato(rng, cliente_id, dia, produto, canal, faixa)
            dia += timedelta(days=rng.randint(*self.p.dias_entre_contratos))

    def _gerar_contrato(
        self,
        rng: random.Random,
        cliente_id: int,
        dia: date,
        produto: Produto,
        canal: str,
        faixa: str,
    ) -> None:
        valor = max(50.0, round(rng.uniform(*produto.valor) / 50) * 50)
        taxa = round(rng.uniform(*produto.taxa_am), 4)
        qtd = rng.choice(produto.parcelas)
        valor_parcela = valor_parcela_price(valor, taxa, qtd)

        contrato_id = self._novo_id("contrato")
        contrato = self.ld.adicionar(
            "contrato",
            Linha(
                contrato_id,
                dia,
                {
                    "contrato_id": contrato_id,
                    "cliente_id": cliente_id,
                    "produto_id": produto.id,
                    "data_contratacao": dia,
                    "valor_principal": dinheiro(valor),
                    "taxa_juros_am": Decimal(str(taxa)),
                    "qtd_parcelas": qtd,
                    "canal_originacao": canal,
                    "status": "ativo",
                },
            ),
        )
        parcelas = []
        for numero in range(1, qtd + 1):
            parcela_id = self._novo_id("parcela")
            parcelas.append(
                self.ld.adicionar(
                    "parcela",
                    Linha(
                        parcela_id,
                        dia,
                        {
                            "parcela_id": parcela_id,
                            "contrato_id": contrato_id,
                            "numero": numero,
                            "data_vencimento": proximo_dia_util(somar_meses(dia, numero)),
                            "valor_parcela": valor_parcela,
                            "status": "aberta",
                        },
                    ),
                )
            )
        risco = produto.fator_risco * self.p.canais_originacao[canal]["fator_risco"]
        self._simular_pagamentos(rng, contrato, parcelas, faixa, risco)

    # ------------------------------------------------------------------ comportamento
    def _simular_pagamentos(
        self,
        rng: random.Random,
        contrato: Linha,
        parcelas: list[Linha],
        faixa: str,
        risco: float,
    ) -> None:
        regras = self.p.faixas[faixa]
        acoes_feitas: set[tuple[date, str]] = set()
        terceirizada = rng.choice(self.p.ids_terceirizadas)
        inicio_default: date | None = None
        pagas: set[int] = set()
        ultimo_registro: date | None = None

        for parcela in parcelas:
            vencimento = parcela.campos["data_vencimento"]
            if vencimento > self._fim or inicio_default is not None:
                continue
            if rng.random() < regras.p_default * risco:
                inicio_default = vencimento
                self._regua(rng, contrato, vencimento, acoes_feitas, terceirizada, pode_pagar=False)
                continue
            if rng.random() < regras.p_atraso * risco:
                data_pagamento, horizonte_atingido = self._regua(
                    rng, contrato, vencimento, acoes_feitas, terceirizada, pode_pagar=True
                )
                if data_pagamento is None:
                    # régua esgotada sem pagamento = default. Se o que acabou foi o
                    # horizonte da simulação, o desfecho é desconhecido: a parcela
                    # fica em aberto e as seguintes continuam sendo simuladas.
                    if not horizonte_atingido:
                        inicio_default = vencimento
                    continue
            else:
                antecipacao = rng.randint(*self.p.pagamentos["dias_antecipacao_em_dia"])
                data_pagamento = max(contrato.registro, vencimento - timedelta(days=antecipacao))
            registro = self._pagar(rng, parcela, "parcela", data_pagamento)
            if registro is not None:
                pagas.add(parcela.pk)
                ultimo_registro = max(ultimo_registro or registro, registro)

        if inicio_default is not None:
            self._talvez_acordo(rng, contrato, parcelas, pagas, inicio_default)
        elif len(pagas) == len(parcelas) and ultimo_registro is not None:
            contrato.mudar(ultimo_registro, status="quitado")

    def _regua(
        self,
        rng: random.Random,
        contrato: Linha,
        vencimento: date,
        acoes_feitas: set[tuple[date, str]],
        terceirizada: int,
        *,
        pode_pagar: bool,
    ) -> tuple[date | None, bool]:
        """Executa a régua para uma parcela vencida.

        Devolve (data de pagamento ou None, se o fim do horizonte interrompeu a régua).
        """
        for passo in self.p.regua:
            dia = vencimento + timedelta(days=passo.dpd)
            if dia > self._fim:
                return None, True
            if (dia, passo.canal) in acoes_feitas:
                continue  # régua de outra parcela já acionou este canal neste dia
            acoes_feitas.add((dia, passo.canal))
            contato = rng.random() < passo.p_contato
            pagou = pode_pagar and contato and rng.random() < passo.p_pagamento_7d
            self._registrar_acao(rng, contrato, dia, passo, terceirizada, contato, pagou)
            if pagou:
                return dia + timedelta(days=rng.randint(0, 6)), False
        return None, False

    def _registrar_acao(
        self,
        rng: random.Random,
        contrato: Linha,
        dia: date,
        passo: PassoRegua,
        terceirizada: int,
        contato: bool,
        pagou: bool,
    ) -> None:
        if passo.canal == "ligacao":
            if not contato:
                resultado = "sem_contato"
            else:
                resultado = "promessa_pagamento" if pagou else "contato_efetivo"
        else:
            resultado = "entregue" if contato else "nao_entregue"
        assessoria = terceirizada if passo.assessoria == "terceirizada" else int(passo.assessoria)
        acao_id = self._novo_id("acao_cobranca")
        self.ld.adicionar(
            "acao_cobranca",
            Linha(
                acao_id,
                dia,
                {
                    "acao_id": acao_id,
                    "contrato_id": contrato.pk,
                    "assessoria_id": assessoria,
                    "canal": passo.canal,
                    # horário comercial: cobrança fora dele pode ser abusiva (CDC, art. 42)
                    "executada_em": momento_utc(dia, rng.randint(8, 19), rng.randint(0, 59)),
                    "resultado": resultado,
                    "custo": dinheiro(passo.custo),
                },
            ),
        )

    def _pagar(
        self, rng: random.Random, parcela: Linha, tipo: str, data_pagamento: date
    ) -> date | None:
        """Registra o pagamento de uma parcela (original ou de acordo).

        Devolve a data em que o pagamento entrou no sistema, ou None se isso
        só aconteceria depois do fim do horizonte.
        """
        sujeira = self.p.sujeira
        if data_pagamento > self._fim:
            return None
        registro = data_pagamento
        if rng.random() < sujeira["p_pagamento_registro_tardio"]:
            registro += timedelta(days=rng.randint(1, 5))  # dado que chega atrasado
        if registro > self._fim:
            return None

        pagamento_id = self._novo_id("pagamento")
        gateway = f"TX{pagamento_id:09d}{rng.getrandbits(24):06x}"
        campos = {
            "pagamento_id": pagamento_id,
            "parcela_id": parcela.pk if tipo == "parcela" else None,
            "parcela_acordo_id": parcela.pk if tipo == "parcela_acordo" else None,
            "id_transacao_gateway": gateway,
            "pago_em": momento_utc(data_pagamento, rng.randint(7, 22), rng.randint(0, 59)),
            "valor": parcela.campos["valor_parcela" if tipo == "parcela" else "valor"],
            "meio": _escolher(rng, self.p.pagamentos["meios"]),
        }
        self.ld.adicionar("pagamento", Linha(pagamento_id, registro, campos))
        parcela.mudar(registro, status="paga")

        if rng.random() < sujeira["p_pagamento_duplicado"]:
            duplicado_id = self._novo_id("pagamento")
            self.ld.adicionar(
                "pagamento",
                Linha(
                    duplicado_id,
                    min(self._fim, registro + timedelta(days=rng.randint(0, 1))),
                    {**campos, "pagamento_id": duplicado_id},  # mesmo id do gateway
                ),
            )
        return registro

    # ------------------------------------------------------------------ acordos
    def _talvez_acordo(
        self,
        rng: random.Random,
        contrato: Linha,
        parcelas: list[Linha],
        pagas: set[int],
        inicio_default: date,
    ) -> None:
        regras = self.p.acordos
        primeira_oferta = inicio_default + timedelta(days=regras["carencia_dias"])
        for mes in range(regras["max_meses_oferta"]):
            dia = proximo_dia_util(primeira_oferta + timedelta(days=30 * mes))
            if dia > self._fim:
                return
            if rng.random() < regras["p_acordo_mensal"]:
                self._criar_acordo(rng, contrato, parcelas, pagas, inicio_default, dia)
                return

    def _criar_acordo(
        self,
        rng: random.Random,
        contrato: Linha,
        parcelas: list[Linha],
        pagas: set[int],
        inicio_default: date,
        dia: date,
    ) -> None:
        regras = self.p.acordos
        abertas = [p for p in parcelas if p.pk not in pagas]
        divida = sum((p.campos["valor_parcela"] for p in abertas), Decimal("0"))
        meses_default = max(0, meses_entre(inicio_default, dia))
        desconto = min(0.60, rng.uniform(*regras["desconto"]) + 0.03 * meses_default)
        valor_acordado = dinheiro(divida * Decimal(str(1 - desconto)))
        qtd = _escolher(rng, {int(k): v for k, v in regras["qtd_parcelas"].items()})

        acordo_id = self._novo_id("acordo")
        acordo = self.ld.adicionar(
            "acordo",
            Linha(
                acordo_id,
                dia,
                {
                    "acordo_id": acordo_id,
                    "contrato_id": contrato.pk,
                    "data_acordo": dia,
                    "valor_divida": divida,
                    "valor_acordado": valor_acordado,
                    "qtd_parcelas": qtd,
                    "status": "ativo",
                },
            ),
        )
        contrato.mudar(dia, status="renegociado")
        for parcela in abertas:
            parcela.mudar(dia, status="renegociada")

        valor_base = dinheiro(valor_acordado / qtd)
        parcelas_acordo = []
        for numero in range(1, qtd + 1):
            valor = valor_base if numero < qtd else valor_acordado - valor_base * (qtd - 1)
            parcela_acordo_id = self._novo_id("parcela_acordo")
            parcelas_acordo.append(
                self.ld.adicionar(
                    "parcela_acordo",
                    Linha(
                        parcela_acordo_id,
                        dia,
                        {
                            "parcela_acordo_id": parcela_acordo_id,
                            "acordo_id": acordo_id,
                            "numero": numero,
                            "data_vencimento": proximo_dia_util(
                                somar_meses(dia + timedelta(days=5), numero - 1)
                            ),
                            "valor": valor,
                            "status": "aberta",
                        },
                    ),
                )
            )

        q = regras["quebra"]
        p_quebra = min(
            0.70, max(0.03, q["base"] + q["por_parcela"] * qtd - q["por_desconto"] * desconto)
        )
        parcela_da_quebra = rng.randint(1, qtd) if rng.random() < p_quebra else None

        ultimo_registro: date | None = None
        for pa in parcelas_acordo:
            vencimento = pa.campos["data_vencimento"]
            if vencimento > self._fim:
                return  # acordo segue ativo além do horizonte
            if parcela_da_quebra is not None and pa.campos["numero"] >= parcela_da_quebra:
                dia_quebra = vencimento + timedelta(days=regras["dias_ate_quebra"])
                if dia_quebra <= self._fim:
                    acordo.mudar(dia_quebra, status="quebrado")
                    contrato.mudar(dia_quebra, status="ativo")
                    for restante in parcelas_acordo[pa.campos["numero"] - 1 :]:
                        restante.mudar(dia_quebra, status="cancelada")
                    for parcela in abertas:  # a dívida original volta a valer
                        parcela.mudar(dia_quebra, status="aberta")
                return
            data_pagamento = max(dia, vencimento - timedelta(days=rng.randint(0, 3)))
            registro = self._pagar(rng, pa, "parcela_acordo", data_pagamento)
            if registro is None:
                return
            ultimo_registro = max(ultimo_registro or registro, registro)

        if ultimo_registro is not None:
            acordo.mudar(ultimo_registro, status="quitado")
            contrato.mudar(ultimo_registro, status="quitado")


def gerar_linha_do_tempo(parametros: Parametros) -> LinhaDoTempo:
    return Simulador(parametros).gerar()
