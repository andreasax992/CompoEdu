from fractions import Fraction as F

import pytest

from compoedu.model import Duration, Tuplet, total


def test_figuras_basicas_en_redondas():
    assert Duration.from_name("negra").value == F(1, 4)
    assert Duration.from_name("corchea").value == F(1, 8)
    assert Duration.from_name("blanca", dots=1).value == F(3, 4)
    assert Duration.from_name("quarter").value == F(1, 4)  # nombres MusicXML también


def test_puntillos_y_dobles_puntillos():
    assert Duration.from_name("negra", dots=1).value == F(3, 8)
    assert Duration.from_name("negra", dots=2).value == F(7, 16)
    assert Duration.from_name("blanca", dots=2).value == F(7, 8)


def test_tresillo_de_corcheas_suma_exactamente_una_negra():
    triplet = Tuplet(3, 2)
    eighth_triplet = Duration.from_name("corchea", tuplet=triplet)
    assert eighth_triplet.value == F(1, 12)
    assert total([eighth_triplet] * 3) == F(1, 4)  # exacto, sin 0.0833...


def test_quintillo_y_dosillo():
    assert total([Duration.from_name("semicorchea", tuplet=Tuplet(5, 4))] * 5) == F(1, 4)
    # dosillo en compás compuesto: 2 corcheas ocupan el tiempo de 3
    assert total([Duration.from_name("corchea", tuplet=Tuplet(2, 3))] * 2) == F(3, 8)


def test_sin_error_de_coma_flotante():
    # 0.1 + 0.2 != 0.3 en float; con Fraction la suma es exacta
    assert F(1, 10) + F(2, 10) == F(3, 10)
    ten_triplets = [Duration.from_name("corchea", tuplet=Tuplet(3, 2))] * 12
    assert total(ten_triplets) == 1  # 12 corcheas de tresillo = una redonda


def test_from_fraction_prefiere_la_representacion_mas_simple():
    assert Duration.from_fraction(F(1, 4)) == Duration.from_name("negra")
    assert Duration.from_fraction(F(3, 4)) == Duration.from_name("blanca", dots=1)
    assert Duration.from_fraction(F(7, 8)) == Duration.from_name("blanca", dots=2)
    d = Duration.from_fraction(F(1, 6))
    assert d.tuplet == Tuplet(3, 2) and d.base == F(1, 4)
    assert d.value == F(1, 6)


def test_from_fraction_rechaza_lo_no_representable():
    with pytest.raises(ValueError):
        Duration.from_fraction(F(5, 8))  # necesita ligadura
    with pytest.raises(ValueError):
        Duration.from_fraction(0)
    with pytest.raises(ValueError):
        Duration.from_fraction(F(1, 6), allow_tuplets=False)


def test_decompose_en_figuras_ligadas():
    assert [d.value for d in Duration.decompose(F(5, 8))] == [F(1, 2), F(1, 8)]
    assert total(Duration.decompose(F(11, 16))) == F(11, 16)
    assert total(Duration.decompose(F(9, 8))) == F(9, 8)
    with pytest.raises(ValueError):
        Duration.decompose(F(1, 3))  # no diádico


def test_validaciones():
    with pytest.raises(ValueError):
        Duration(F(1, 3))
    with pytest.raises(ValueError):
        Duration(F(1, 4), dots=4)
    with pytest.raises(ValueError):
        Tuplet(3, 3)
    with pytest.raises(ValueError):
        Duration.from_name("fantasma")


def test_xml_type():
    assert Duration.from_name("semicorchea").xml_type == "16th"
    assert Duration.from_name("cuadrada").xml_type == "breve"
