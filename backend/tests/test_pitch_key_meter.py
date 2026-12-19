from fractions import Fraction as F

import pytest

from compoedu.model import KeySignature, Pitch, TimeSignature


# -- Pitch -------------------------------------------------------------
@pytest.mark.parametrize(
    "text,midi",
    [("Do4", 60), ("C4", 60), ("La4", 69), ("Sib3", 58), ("Bb3", 58), ("Fa#4", 66), ("Do-1", 0), ("Sol9", 127), ("Mib4", 63)],
)
def test_parse_y_midi(text, midi):
    assert Pitch.parse(text).midi == midi


def test_enarmonia_se_conserva():
    mib, re_sost = Pitch.parse("Mib4"), Pitch.parse("Re#4")
    assert mib.midi == re_sost.midi
    assert mib != re_sost  # misma altura sonora, distinta escritura
    assert str(mib) == "Mib4" and str(re_sost) == "Re#4"


def test_from_midi_ortografia():
    assert str(Pitch.from_midi(70, "sharp")) == "La#4"
    assert str(Pitch.from_midi(70, "flat")) == "Sib4"


def test_frecuencia_a440():
    assert Pitch.parse("La4").frequency == pytest.approx(440.0)
    assert Pitch.parse("La5").frequency == pytest.approx(880.0)


def test_distancias():
    do4, mi4, do5 = Pitch.parse("Do4"), Pitch.parse("Mi4"), Pitch.parse("Do5")
    assert do4.steps_to(mi4) == 2 and do4.semitones_to(mi4) == 4
    assert do4.steps_to(do5) == 7 and do4.semitones_to(do5) == 12


def test_pitch_invalido():
    for bad in ("Xo4", "Do", "H4", ""):
        with pytest.raises(ValueError):
            Pitch.parse(bad)


# -- KeySignature ------------------------------------------------------
def test_sib_mayor_escribe_mib_no_re_sostenido():
    k = KeySignature.from_name("Sib mayor")
    assert k.fifths == -2
    assert [str(p) for p in k.scale(4)] == ["Sib4", "Do5", "Re5", "Mib5", "Fa5", "Sol5", "La5"]
    assert str(k.spell(75)) == "Mib5"  # el prototipo v0.1 escribía Re#


@pytest.mark.parametrize(
    "name,fifths",
    [("Do mayor", 0), ("Sol mayor", 1), ("Re mayor", 2), ("La mayor", 3), ("Fa mayor", -1),
     ("La menor", 0), ("Mi menor", 1), ("Re menor", -1), ("Do# menor", 4), ("Re dórico", 0), ("Mi frigio", 0)],
)
def test_tonalidades_y_armaduras(name, fifths):
    assert KeySignature.from_name(name).fifths == fifths


def test_nombre_de_vuelta():
    assert KeySignature.from_name("Fa mayor").name == "Fa mayor"
    assert KeySignature.from_name("la menor").name == "La menor"


def test_grados_y_pertenencia():
    k = KeySignature.from_name("Sol mayor")
    assert str(k.degree(1)) == "Sol4" and str(k.degree(7)) == "Fa#5" and str(k.degree(8)) == "Sol5"
    assert k.degree_of(Pitch.parse("Fa#4")) == 7
    assert k.degree_of(Pitch.parse("Fa4")) is None  # cromática
    assert k.contains(Pitch.parse("Do5"))


def test_tonalidad_imposible():
    with pytest.raises(ValueError):
        KeySignature.from_name("Sol# mayor")  # 8 alteraciones
    with pytest.raises(ValueError):
        KeySignature(8)


# -- TimeSignature -----------------------------------------------------
def test_capacidad_de_compas():
    assert TimeSignature(4, 4).measure_length == 1
    assert TimeSignature(3, 4).measure_length == F(3, 4)
    assert TimeSignature(6, 8).measure_length == F(3, 4)
    assert TimeSignature(9, 8).measure_length == F(9, 8)
    assert TimeSignature(12, 8).measure_length == F(3, 2)


def test_compuesto_vs_simple():
    assert TimeSignature(6, 8).is_compound and TimeSignature(9, 8).is_compound and TimeSignature(12, 8).is_compound
    assert not TimeSignature(2, 4).is_compound and not TimeSignature(3, 4).is_compound
    assert not TimeSignature(3, 8).is_compound  # decisión documentada: simple de 3 pulsos


def test_pulsos():
    assert TimeSignature(4, 4).beat_lengths == (F(1, 4),) * 4
    assert TimeSignature(6, 8).beat_lengths == (F(3, 8),) * 2
    assert TimeSignature(12, 8).beats_per_measure == 4
    ts = TimeSignature(5, 8, groups=(3, 2))
    assert ts.beat_lengths == (F(3, 8), F(2, 8)) and ts.beat_offsets == (F(0), F(3, 8))


def test_nivel_metrico():
    c = TimeSignature(4, 4)
    assert [c.metric_level(x) for x in (F(0), F(1, 4), F(1, 2), F(3, 4), F(1, 8))] == [0, 2, 1, 2, 3]
    s = TimeSignature(6, 8)
    assert [s.metric_level(F(i, 8)) for i in range(6)] == [0, 3, 3, 2, 3, 3]
    with pytest.raises(ValueError):
        c.metric_level(F(1))


def test_compas_invalido():
    with pytest.raises(ValueError):
        TimeSignature(4, 5)
    with pytest.raises(ValueError):
        TimeSignature(5, 8, groups=(3, 3))
