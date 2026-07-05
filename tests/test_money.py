"""Testes dos utilitários monetários (base de toda a exatidão financeira)."""

from decimal import Decimal

from fxcore.money import dec, to_money, to_pct, to_rate


def test_dec_from_float_is_exact():
    # O pulo do gato: converter float via str evita o lixo binário.
    assert dec(0.1) == Decimal("0.1")
    assert dec(5.1244) == Decimal("5.1244")


def test_to_money_rounds_half_up_to_cents():
    assert to_money("10.005") == Decimal("10.01")   # meio-para-cima
    assert to_money("10.004") == Decimal("10.00")
    assert to_money(Decimal("640550.1249")) == Decimal("640550.12")


def test_to_money_no_intermediate_error_on_product():
    # 125000 * 5.1244 = 640550.00 exato — sem ruído de float.
    valor = Decimal("125000")
    taxa = Decimal("5.1244")
    assert to_money(valor * taxa) == Decimal("640550.00")


def test_to_rate_has_six_places():
    assert to_rate("5.1") == Decimal("5.100000")


def test_to_pct_basic():
    assert to_pct(Decimal("15"), Decimal("1000")) == Decimal("1.5000")


def test_to_pct_zero_denominator_is_safe():
    # Não pode estourar divisão por zero — retorna 0.
    assert to_pct(Decimal("10"), Decimal("0")) == Decimal("0.0000")
