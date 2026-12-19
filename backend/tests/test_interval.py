import pytest

from compoedu.model import Interval, Pitch

P = Pitch.parse


@pytest.mark.parametrize(
    "a,b,name,direction",
    [
        ("Do4", "Do4", "1J", 0), ("Do4", "Do#4", "1A", 1), ("Do4", "Re4", "2M", 1), ("Mi4", "Fa4", "2m", 1),
        ("Do4", "Re#4", "2A", 1), ("Do4", "Mib4", "3m", 1), ("Do4", "Mi4", "3M", 1), ("Do4", "Fa4", "4J", 1),
        ("Do4", "Fa#4", "4A", 1), ("Do4", "Solb4", "5d", 1), ("Do4", "Sol4", "5J", 1), ("Do4", "La4", "6M", 1),
        ("Do4", "Lab4", "6m", 1), ("Do4", "Si4", "7M", 1), ("Do4", "Sib4", "7m", 1), ("Do4", "Do5", "8J", 1),
        ("Do4", "Re5", "9M", 1), ("Do4", "Mi5", "10M", 1), ("Do4", "Do6", "15J", 1),
        ("Sol4", "Do4", "5J", -1), ("Re5", "Do4", "9M", -1), ("Si3", "Do4", "2m", 1),
    ],
)
def test_clasificacion(a, b, name, direction):
    iv = Interval.between(P(a), P(b))
    assert iv.name == name and iv.direction == direction


def test_misma_altura_sonora_distinto_intervalo():
    # Do-Mib y Do-Re# suenan igual (3 semitonos) pero son intervalos distintos
    mib, re_sost = Interval.between(P("Do4"), P("Mib4")), Interval.between(P("Do4"), P("Re#4"))
    assert mib.semitones == re_sost.semitones == 3
    assert mib.name == "3m" and re_sost.name == "2A"


def test_movimiento_conjunto():
    assert Interval.between(P("Do4"), P("Do4")).is_conjunct
    assert Interval.between(P("Do4"), P("Re4")).is_conjunct
    assert Interval.between(P("Re4"), P("Do4")).is_conjunct
    assert not Interval.between(P("Do4"), P("Mi4")).is_conjunct
    assert not Interval.between(P("Do4"), P("Do5")).is_conjunct


def test_simetria_de_nombre_al_invertir_la_direccion():
    for a, b in [("Do4", "Mib4"), ("Sol3", "Re5"), ("Fa#4", "Si4")]:
        up, down = Interval.between(P(a), P(b)), Interval.between(P(b), P(a))
        assert (up.generic, up.quality, up.semitones) == (down.generic, down.quality, down.semitones)
        assert up.direction == 1 and down.direction == -1
