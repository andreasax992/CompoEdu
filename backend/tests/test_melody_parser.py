from fractions import Fraction as F

from compoedu.constraints import MelodyConstraints, parse_melody_directive
from compoedu.model import Pitch, PitchClass
from compoedu.validation import validate_melody

from helpers import build

P = Pitch.parse


def parse(t):
    return parse_melody_directive(t)


def test_ambito():
    for t in ("Ámbito Do4–Sol4.", "ámbito de do4 a sol4", "ambito: Do4-Sol4"):
        r = parse(t)
        assert r.complete and (r.constraints.range_low, r.constraints.range_high) == (P("Do4"), P("Sol4")), t


def test_inicio_y_final_por_grado_y_por_nota():
    c = parse("Empezar en la dominante y terminar en la tónica").constraints
    assert c.first_degrees == {5} and c.last_degrees == {1}
    c = parse("Empieza en sol; termina en do").constraints
    assert c.first_pitch_classes == {PitchClass("G")} and c.last_pitch_classes == {PitchClass("C")}
    assert parse("Empezar en el grado 3").constraints.first_degrees == {3}
    assert parse("Terminar en sib").constraints.last_pitch_classes == {PitchClass("B", -1)}
    assert parse("Terminar en fa#").constraints.last_pitch_classes == {PitchClass("F", 1)}
    # la alteración nunca se pierde en silencio, ni al final de la frase ni en medio
    assert parse("Empezar en do# y terminar en sol#").constraints.first_pitch_classes == {PitchClass("C", 1)}
    assert parse("Empezar en do# y terminar en sol#").constraints.last_pitch_classes == {PitchClass("G", 1)}
    assert parse("Terminar en mib.").constraints.last_pitch_classes == {PitchClass("E", -1)}


def test_el_articulo_la_no_es_la_nota_la():
    assert parse("empezar en la tónica").constraints.first_pitch_classes is None
    assert parse("empezar en la").constraints.first_pitch_classes == {PitchClass("A")}
    assert parse("Empezar en la nota la y terminar en la tónica").constraints.first_pitch_classes == {PitchClass("A")}


def test_empezar_y_terminar_comparten_ancla():
    r = parse("Empezar y terminar en la tónica")
    assert r.complete and r.constraints.first_degrees == {1} and r.constraints.last_degrees == {1}


def test_inicio_sin_ancla_se_devuelve():
    r = parse("Empezar rápido")
    assert not r.complete and "empezar" in r.unrecognized[0].reason and r.constraints.is_empty
    assert len(parse("Terminar bien").unrecognized) == 1  # sin duplicar el aviso


def test_direccion():
    assert parse("Solo ascendente").constraints.direction == "up"
    assert parse("Solo descendente").constraints.direction == "down"


def test_movimiento_conjunto():
    c = parse("Solo movimiento conjunto")
    assert c.constraints.min_stepwise_ratio == 1 and not c.assumptions
    p = parse("Predominio de movimiento conjunto")
    assert p.constraints.min_stepwise_ratio == F(2, 3) and p.assumptions  # umbral declarado como supuesto


def test_intervalos_con_calidad():
    r = parse("Intervalos de 2.ª y 3.ª mayores y menores")
    assert r.constraints.allowed_intervals == {"2M", "2m", "3M", "3m"}
    assert any("1J" in a for a in r.assumptions)
    assert parse("Intervalos: 4.ª y 5.ª justas").constraints.allowed_intervals == {"4J", "5J"}
    assert parse("Intervalos de unísono, segunda y tercera").constraints.allowed_intervals == {"1J", "2M", "2m", "3M", "3m"}


def test_salto_maximo():
    assert parse("No usar saltos mayores de una 5.ª").constraints.max_generic_interval == 5
    assert parse("Sin saltos mayores de una tercera").constraints.max_generic_interval == 3
    # no debe confundirse con una lista de intervalos permitidos
    assert parse("No usar saltos mayores de una 5.ª").constraints.allowed_intervals is None


def test_cromatismo_grados_y_repeticiones():
    assert parse("Sin cromatismos").constraints.allow_chromatic is False
    assert parse("Solo notas de la escala").constraints.allow_chromatic is False
    assert parse("Solo los grados 1, 3 y 5").constraints.allowed_degrees == {1, 3, 5}
    assert parse("Sin notas repetidas").constraints.allow_repeated_notes is False


def test_nada_se_descarta_en_silencio():
    r = parse("Que sea pegadiza; terminar en la tónica")
    assert [u.clause for u in r.unrecognized] == ["Que sea pegadiza"]
    assert r.constraints.last_degrees == {1}
    assert parse("").complete and parse(None).constraints.is_empty


def test_voz():
    assert parse_melody_directive("Solo ascendente", voice=2).constraints.voice == 2


def test_de_la_consigna_al_validador_de_extremo_a_extremo():
    r = parse("Ámbito Do4–Sol4. Empezar y terminar en la tónica. Intervalos de 2.ª y 3.ª mayores y menores. Sin cromatismos. Sin notas repetidas.")
    assert r.complete
    # los intervalos citados excluyen el unísono; con «sin notas repetidas» es coherente
    bien = build([["n4:Do4", "n4:Re4", "n4:Mi4", "n4:Fa4"], ["n4:Sol4", "n4:Fa4", "n4:Mi4", "n4:Do4"]])
    assert validate_melody(bien, r.constraints).ok
    mal = build([["n4:Do4", "n4:Do4", "n4:Mi4", "n4:Fa#4"], ["n4:La4", "n4:Sol4", "n4:Fa4", "n4:Re4"]])
    rep = validate_melody(mal, r.constraints)
    assert set(rep.codes()) == {"INTERVAL_NOT_ALLOWED", "REPEATED_NOTE_NOT_ALLOWED", "CHROMATIC_NOT_ALLOWED", "RANGE_EXCEEDED", "LAST_NOTE_NOT_ALLOWED"}
