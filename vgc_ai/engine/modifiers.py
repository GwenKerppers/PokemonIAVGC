"""Aritmética de modificadores em ponto fixo (base 4096), igual à dos jogos.

Os jogos não multiplicam por 1.5 diretamente: acumulam fatores em 4096avos e
arredondam no fim. Reproduzir isso é o que mantém os dados de dano idênticos.
"""


def trunc(x):
    return int(x)


def modify(value, numerator, denominator=1):
    """Aplica um modificador a um valor (arredonda .5 para baixo)."""
    mod = trunc(numerator * 4096 / denominator)
    return trunc((trunc(value * mod) + 2048 - 1) / 4096)


def chain(previous, numerator, denominator=1):
    """Combina dois modificadores em 4096avos (previous já está em 4096avos)."""
    nxt = trunc(numerator * 4096 / denominator)
    return (previous * nxt + 2048) >> 12
