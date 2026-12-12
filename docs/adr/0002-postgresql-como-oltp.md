# ADR-0002: PostgreSQL como banco transacional (OLTP)

**Status:** aceito
**Data:** 2026-12-12
**Etapa:** 02

## Contexto
O projeto precisa de um banco relacional que simule o sistema de empréstimos de uma fintech. A carreira de Engenharia de Dados da Alura usa SQLite (nível Base) e MySQL (Nível 1).

## Opções consideradas
1. **MySQL** — prós: alinha com os cursos do Nível 1; contras: tipos de data e hora com fuso menos explícitos.
2. **PostgreSQL** — prós: `TIMESTAMPTZ`, `CHECK`, identidade padrão SQL, triggers em PL/pgSQL, muito pedido em vagas; contras: diferenças de sintaxe em relação aos cursos.

## Decisão
PostgreSQL 16, em Docker. Os conceitos de SQL dos cursos (JOINs, CTEs, transações, índices, EXPLAIN) valem igualmente.

## Consequências
- Positivas: tipos ricos e boas garantias de integridade.
- Negativas e riscos aceitos: diferenças pontuais de sintaxe em relação ao MySQL, que serão anotadas no diário.
- O que faria rever esta decisão: uma vaga-alvo que exija MySQL especificamente.
