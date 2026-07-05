"""
Utilitários monetários.

REGRA DE OURO desta aplicação: dinheiro NUNCA é representado por `float`.

Por quê? `float` é binário e não consegue representar exatamente valores como
0.1 ou 5.1244. Numa tesouraria, somar milhares de conversões com `float`
acumula erros de arredondamento e produz um total "quase certo" — inaceitável
para auditoria. Usamos `decimal.Decimal`, que é decimal exato, e definimos aqui
as funções de arredondamento para que TODO o código use o mesmo critério.

Convenção de arredondamento (decidida e documentada):
  - O cálculo interno usa precisão total (28 dígitos).
  - O valor em BRL de CADA linha é arredondado UMA única vez para centavos
    (2 casas). Os totais são somas dessas linhas já arredondadas, de modo que
    o total sempre reconcilia com a soma das linhas visíveis no relatório.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP, getcontext

# Precisão ampla o suficiente para os produtos valor * taxa antes de arredondar.
getcontext().prec = 28

# Quantizadores (o "molde" de casas decimais) usados no sistema inteiro.
CENTS = Decimal("0.01")       # valores em BRL: 2 casas
PCT = Decimal("0.0001")       # percentuais: 4 casas (ex.: 1.5234%)
RATE = Decimal("0.000001")    # taxas de câmbio: 6 casas


def dec(value) -> Decimal:
    """Converte qualquer entrada (str, int, float, Decimal) para Decimal com segurança.

    Repare que passamos por `str(value)` quando a entrada é float. Isso evita
    herdar o "lixo" binário do float (ex.: Decimal(0.1) viraria
    0.1000000000000000055..., enquanto Decimal(str(0.1)) é exatamente 0.1).
    """
    if isinstance(value, Decimal):
        return value
    if isinstance(value, float):
        return Decimal(str(value))
    return Decimal(value)


def to_money(value) -> Decimal:
    """Arredonda um valor para 2 casas (centavos), meio-para-cima."""
    return dec(value).quantize(CENTS, rounding=ROUND_HALF_UP)


def to_rate(value) -> Decimal:
    """Normaliza uma taxa de câmbio para 6 casas decimais."""
    return dec(value).quantize(RATE, rounding=ROUND_HALF_UP)


def to_pct(part, whole) -> Decimal:
    """Calcula (part / whole * 100) com proteção contra divisão por zero.

    Usado para o desvio percentual entre as duas fontes. Retorna 0 se a base
    for zero, em vez de estourar uma exceção.
    """
    whole = dec(whole)
    if whole == 0:
        return Decimal("0").quantize(PCT)
    return (dec(part) / whole * Decimal("100")).quantize(PCT, rounding=ROUND_HALF_UP)
