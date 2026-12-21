"""Comprobaciones exhaustivas (no por ejemplos) de la aritmética de duraciones."""

from fractions import Fraction as F

from compoedu.model import MAX_DOTS, TUPLET_CANDIDATES, Duration, total
from compoedu.model.duration import _XML_TYPE


def test_toda_figura_con_puntillos_y_tuplets_recupera_su_valor_exacto():
    checked = 0
    for base in _XML_TYPE:
        for dots in range(MAX_DOTS + 1):
            for tup in (None,) + TUPLET_CANDIDATES:
                d = Duration(base, dots, tup)
                try:
                    again = Duration.from_fraction(d.value)  # puede elegir otra escritura equivalente
                except ValueError:
                    # Contrato: si no cabe en una figura única, el valor es binario y se resuelve
                    # ligando; y si ni así (no es múltiplo de 1/128, la figura más corta), falla
                    # con ValueError en lugar de devolver un valor erróneo.
                    assert d.value.denominator & (d.value.denominator - 1) == 0, d
                    try:
                        pieces = Duration.decompose(d.value)
                    except ValueError:
                        assert (d.value * 128).denominator != 1, d
                    else:
                        assert total(pieces) == d.value, d
                else:
                    assert again.value == d.value, (d, again)
                checked += 1
    assert checked == len(_XML_TYPE) * (MAX_DOTS + 1) * (1 + len(TUPLET_CANDIDATES))


def test_todo_multiplo_de_1_128_hasta_4_redondas_se_descompone_exactamente():
    for k in range(1, 4 * 128 + 1):
        v = F(k, 128)
        pieces = Duration.decompose(v)
        assert total(pieces) == v, (v, pieces)
        assert all(p.tuplet is None for p in pieces)


def test_la_descomposicion_no_usa_mas_piezas_de_las_necesarias_en_casos_tipicos():
    assert len(Duration.decompose(F(3, 4))) == 1  # blanca con puntillo, no blanca + negra
    assert len(Duration.decompose(F(7, 8))) == 1  # blanca con doble puntillo
    assert len(Duration.decompose(F(5, 4))) == 2  # redonda + negra


def test_un_grupo_completo_suma_lo_que_dice_su_nombre():
    for tup in TUPLET_CANDIDATES:
        for base in (F(1, 4), F(1, 8), F(1, 16)):
            group = [Duration(base, 0, tup)] * tup.actual
            assert total(group) == base * tup.normal, (tup, base)
