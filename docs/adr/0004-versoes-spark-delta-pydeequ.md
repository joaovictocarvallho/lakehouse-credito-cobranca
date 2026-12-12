# ADR-0004: Versões de Spark, Delta Lake, PyDeequ e Java

**Status:** proposto (decidir antes de começar a Etapa 6)
**Data:** 2026-12-12
**Etapa:** 06

## Contexto
A Etapa 6 usa PySpark com Delta Lake, e a Etapa 7 usa PyDeequ para qualidade de dados. As três peças precisam de versões compatíveis entre si, e o Spark precisa de uma versão de Java compatível. Uma combinação errada costuma falhar só em tempo de execução, com erros pouco claros (por exemplo, `JavaPackage is not callable`).

## Restrições encontradas (pesquisa em 12/12/2026)

| Peça | O que a documentação diz | Fonte |
| --- | --- | --- |
| Delta Lake | 3.3.x funciona com Spark 3.5.x; 4.0.x com Spark 4.0.x; 4.1.x a 4.3.x com Spark 4.0.x e 4.1.x | [Tabela de compatibilidade do Delta](https://docs.delta.io/releases/) |
| Delta Lake 4.4.0 | Construído para Spark 4.2.0, 4.1.0 e 4.0.1 (Scala 2.13) | [Releases do Delta](https://gh.ali360.cloudns.ch/delta-io/delta/releases) |
| PyDeequ 1.7.0 | Suporta Spark 3.5 e Spark 4.1; a variável `SPARK_VERSION` precisa ser `3.5` ou `4.1` antes do import | [PyPI](https://pypi.org/project/pydeequ/) |
| Java | Spark 3.5 com Java 11/17; Spark 4.x com Java 17 (4.0 e 4.1 também com 21), segundo a matriz do Apache DataFusion Comet | [Comet: compatibilidade](https://datafusion.apache.org/comet/user-guide/latest/compatibility/spark-versions.html) |

Consequência: **Spark 4.0 fica de fora**, porque o PyDeequ publicado não o suporta. As combinações viáveis são Spark 3.5 ou Spark 4.1.

## Opções consideradas

1. **Spark 3.5.x + Delta 3.3.x + PyDeequ 1.7 + Java 17**
   - Prós: combinação madura, com muito material de estudo, exemplos e respostas na internet.
   - Contras: fim da linha 3.x; Delta 3.3 não recebe os recursos novos da linha 4.
2. **Spark 4.1.x + Delta 4.x compatível com 4.1 + PyDeequ 1.7 + Java 17**
   - Prós: linha atual do Spark, mais próxima dos runtimes gerenciados recentes; suporte mais longo.
   - Contras: menos material de estudo; mais chance de esbarrar em diferenças entre tutoriais antigos e a versão nova.

## Proposta
**Opção 2 (Spark 4.1 + Java 17)**, com a opção 1 como plano B se algo da Etapa 7 não funcionar.

Antes de aceitar, confirmar no momento da instalação:
- a versão de Python suportada pelo PySpark escolhido (o projeto usa 3.12);
- a versão exata do `delta-spark` no PyPI que corresponde ao Spark 4.1;
- que `SPARK_VERSION=4.1` faz o PyDeequ carregar o Deequ certo.

## Consequências
- O Delta e o PyDeequ baixam bibliotecas Java do Maven na primeira execução (`spark.jars.packages`). É preciso internet nessa hora; depois ficam no cache (`~/.ivy2`). O CI no GitHub Actions tem acesso ao Maven.
- Java 17 entra como pré-requisito (já estava no ADR-0001) e no CI via `actions/setup-java`.
- O que faria rever esta decisão: o PyDeequ deixar de acompanhar a versão do Spark escolhida, ou o curso do Nível 2 da Alura padronizar outra versão.
