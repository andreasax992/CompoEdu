import json
from fractions import Fraction as F

import pytest

from compoedu.constraints import MelodyConstraints
from compoedu.model import Chord, Duration, KeySignature, Pitch, PitchClass
from compoedu.validation import melodic_line, validate_melody

from helpers import build

P = Pitch.parse
# Do Re Mi Fa | Sol Fa Mi Do  (Do mayor, negras)
M1 = [["n4:Do4", "n4:Re4", "n4:Mi4", "n4:Fa4"], ["n4:Sol4", "n4:Fa4", "n4:Mi4", "n4:Do4"]]


def codes(rep):
    return [v.code for v in rep.violations]


def where(rep):
    return [(v.measure, v.offset) for v in rep.violations]


# -- ámbito -------------------------------------------------------------
def test_ambito():
    comp = build(M1)
    assert validate_melody(comp, MelodyConstraints(range_low=P("Do4"), range_high=P("Sol4"))).ok
    rep = validate_melody(comp, MelodyConstraints(range_high=P("Fa4")))
    assert codes(rep) == ["RANGE_EXCEEDED"] and where(rep) == [(2, F(0))]
    rep = validate_melody(comp, MelodyConstraints(range_low=P("Re4")))
    assert codes(rep) == ["RANGE_EXCEEDED"] * 2 and where(rep) == [(1, F(0)), (2, F(3, 4))]


def test_ambito_limites_inclusivos():
    assert validate_melody(build(M1), MelodyConstraints(range_low=P("Do4"), range_high=P("Sol4"))).ok
    assert not validate_melody(build(M1), MelodyConstraints(range_low=P("Do#4"), range_high=P("Sol4"))).ok


# -- nota inicial y final -----------------------------------------------
def test_inicial_y_final_por_grado():
    comp = build(M1)
    assert validate_melody(comp, MelodyConstraints(first_degrees={1}, last_degrees={1})).ok
    rep = validate_melody(comp, MelodyConstraints(first_degrees={5}, last_degrees={5}))
    assert codes(rep) == ["FIRST_NOTE_NOT_ALLOWED", "LAST_NOTE_NOT_ALLOWED"]
    assert where(rep) == [(1, F(0)), (2, F(3, 4))]


def test_inicial_y_final_por_nombre_de_nota():
    comp = build(M1)
    assert validate_melody(comp, MelodyConstraints(first_pitch_classes={PitchClass("C")})).ok
    assert codes(validate_melody(comp, MelodyConstraints(first_pitch_classes={PitchClass("D")}))) == ["FIRST_NOTE_NOT_ALLOWED"]
    assert codes(validate_melody(comp, MelodyConstraints(last_pitch_classes={PitchClass("G")}))) == ["LAST_NOTE_NOT_ALLOWED"]


# -- grados y cromatismo (con la ortografía de la tonalidad) -------------
def test_grados_permitidos():
    rep = validate_melody(build(M1), MelodyConstraints(allowed_degrees={1, 3, 5}))
    assert codes(rep) == ["DEGREE_NOT_ALLOWED"] * 3
    assert where(rep) == [(1, F(1, 4)), (1, F(3, 4)), (2, F(1, 4))]  # Re, Fa, Fa


def test_cromatismo():
    comp = build([["n4:Do4", "n4:Re4", "n4:Fa#4", "n4:Sol4"]])
    rep = validate_melody(comp, MelodyConstraints(allow_chromatic=False))
    assert codes(rep) == ["CHROMATIC_NOT_ALLOWED"] and where(rep) == [(1, F(1, 2))]
    assert validate_melody(comp, MelodyConstraints(allow_chromatic=True)).ok


def test_la_ortografia_importa_en_sib_mayor():
    ok = build([["n4:Sib4", "n4:Do5", "n4:Re5", "n4:Mib5"]], key="Sib mayor")
    mal = build([["n4:Sib4", "n4:Do5", "n4:Re5", "n4:Re#5"]], key="Sib mayor")  # suena igual que Mib, pero está mal escrito
    rules = MelodyConstraints(allow_chromatic=False)
    assert validate_melody(ok, rules).ok
    assert codes(validate_melody(mal, rules)) == ["CHROMATIC_NOT_ALLOWED"]
    assert validate_melody(ok, MelodyConstraints(first_degrees={1}, allowed_degrees={1, 2, 3, 4})).ok


def test_los_grados_siguen_la_armadura_de_cada_compas():
    comp = build([["n4:Do4", "n4:Re4", "n4:Mi4", "n4:Fa#4"], ["n4:Sol4", "n4:La4", "n4:Si4", "n4:Fa#5"]])
    comp.parts[0].measures[1].key_signature = KeySignature.from_name("Sol mayor")
    rep = validate_melody(comp, MelodyConstraints(allow_chromatic=False))
    assert where(rep) == [(1, F(3, 4))]  # Fa# es cromático en Do mayor, pero diatónico en Sol mayor


# -- intervalos ---------------------------------------------------------
def test_intervalos_permitidos():
    rep = validate_melody(build(M1), MelodyConstraints(allowed_intervals={"2M", "2m"}))
    assert codes(rep) == ["INTERVAL_NOT_ALLOWED"] and where(rep) == [(2, F(3, 4))]  # Mi→Do es 3M
    assert "3M" in rep.violations[0].message
    assert validate_melody(build(M1), MelodyConstraints(allowed_intervals={"2M", "2m", "3M"})).ok


def test_unisono_exige_estar_permitido():
    comp = build([["n4:Do4", "n4:Do4", "n4:Re4", "n4:Re4"]])
    rep = validate_melody(comp, MelodyConstraints(allowed_intervals={"2M"}))
    assert codes(rep) == ["INTERVAL_NOT_ALLOWED"] * 2  # los dos unísonos


def test_salto_maximo_con_intervalos_compuestos():
    assert codes(validate_melody(build(M1), MelodyConstraints(max_generic_interval=2))) == ["LEAP_TOO_LARGE"]
    assert validate_melody(build(M1), MelodyConstraints(max_generic_interval=3)).ok
    comp = build([["n4:Do4", "n4:Re5", "n2:Do5"]])
    rep = validate_melody(comp, MelodyConstraints(max_generic_interval=8))
    assert codes(rep) == ["LEAP_TOO_LARGE"] and "9" in rep.violations[0].message


# -- dirección, repeticiones, movimiento conjunto -------------------------
def test_direccion():
    up = validate_melody(build(M1), MelodyConstraints(direction="up"))
    assert codes(up) == ["DIRECTION_VIOLATED"] * 3 and where(up) == [(2, F(1, 4)), (2, F(1, 2)), (2, F(3, 4))]
    down = validate_melody(build(M1), MelodyConstraints(direction="down"))
    assert len(down.violations) == 4
    assert validate_melody(build([["n4:Do4", "n4:Re4", "n4:Mi4", "n4:Sol4"]]), MelodyConstraints(direction="up")).ok


def test_la_repeticion_no_viola_la_direccion_pero_si_la_regla_de_repeticion():
    comp = build([["n4:Do4", "n4:Do4", "n4:Re4", "n4:Re4"]])
    assert validate_melody(comp, MelodyConstraints(direction="up")).ok
    rep = validate_melody(comp, MelodyConstraints(allow_repeated_notes=False))
    assert codes(rep) == ["REPEATED_NOTE_NOT_ALLOWED"] * 2 and where(rep) == [(1, F(1, 4)), (1, F(3, 4))]


def test_proporcion_de_movimiento_conjunto():
    # M1: 7 intervalos, 6 conjuntos (el único salto es Mi→Do)
    assert validate_melody(build(M1), MelodyConstraints(min_stepwise_ratio=F(2, 3))).ok
    rep = validate_melody(build(M1), MelodyConstraints(min_stepwise_ratio=1))
    assert codes(rep) == ["STEPWISE_RATIO_TOO_LOW"] and "6 de 7" in rep.violations[0].message
    # caso límite: la proporción exacta (6/7) cumple una exigencia de 6/7; la mínima es inclusiva
    assert validate_melody(build(M1), MelodyConstraints(min_stepwise_ratio=F(6, 7))).ok
    assert codes(validate_melody(build(M1), MelodyConstraints(min_stepwise_ratio=F(7, 8)))) == ["STEPWISE_RATIO_TOO_LOW"]
    saltos = build([["n4:Do4", "n4:Mi4", "n4:Sol4", "n4:Do5"], ["n4:Sol4", "n4:Mi4", "n4:Do4", "n4:Sol4"]])
    assert codes(validate_melody(saltos, MelodyConstraints(min_stepwise_ratio=F(1, 2)))) == ["STEPWISE_RATIO_TOO_LOW"]


# -- qué cuenta como línea melódica ----------------------------------------
def test_ligaduras_y_silencios():
    comp = build([["n4:Do4", "n4:Re4", "n4:Mi4", "n4:Fa4>"], ["<n4:Fa4", "n4:Mi4", "n4:Re4", "n4:Do4"]])
    assert len(melodic_line(comp.parts[0], 1)) == 7  # Fa ligado cuenta una vez
    assert validate_melody(comp, MelodyConstraints(allow_repeated_notes=False, allowed_intervals={"2M", "2m"})).ok
    con_silencio = build([["n4:Do4", "r4", "n4:Re4", "n4:Mi4"]])
    assert validate_melody(con_silencio, MelodyConstraints(allowed_intervals={"2M"})).ok  # Do→Re cuenta aunque haya silencio
    assert codes(validate_melody(con_silencio, MelodyConstraints(allowed_intervals={"2m"}))) == ["INTERVAL_NOT_ALLOWED"] * 2


def test_acorde_aporta_su_nota_mas_aguda():
    comp = build([["n1:Do4"]])
    comp.parts[0].measures[0].voices[1] = [Chord(Duration.from_name("redonda"), (P("Do4"), P("Mi4")))]
    assert str(melodic_line(comp.parts[0], 1)[0].pitch) == "Mi4"


def test_voz_distinta_y_voz_inexistente():
    comp = build([["n1:Do5"]], voices={2: [["n4:Sol3", "n4:La3", "n4:Si3", "n4:Do4"]]})
    assert validate_melody(comp, MelodyConstraints(voice=2, direction="up", range_high=P("Do4"))).ok
    assert codes(validate_melody(comp, MelodyConstraints(voice=1, range_high=P("Do4")))) == ["RANGE_EXCEEDED"]
    assert codes(validate_melody(build(M1), MelodyConstraints(voice=3, direction="up"))) == ["VOICE_MISSING"]


def test_sin_restricciones():
    assert MelodyConstraints().is_empty and validate_melody(build(M1), MelodyConstraints()).ok


# -- fusión, conflictos, JSON ------------------------------------------------
def test_fusion():
    a = MelodyConstraints(range_low=P("Do4"), range_high=P("Do5"), allowed_degrees={1, 2, 3, 4, 5}, max_generic_interval=5,
                          min_stepwise_ratio=F(1, 2), allow_chromatic=True)
    b = MelodyConstraints(range_low=P("Re4"), range_high=P("Sol4"), allowed_degrees={1, 3, 5, 7}, max_generic_interval=3,
                          min_stepwise_ratio=F(2, 3), allow_chromatic=False, direction="up")
    m = a.merge(b)
    assert (m.range_low, m.range_high) == (P("Re4"), P("Sol4"))
    assert m.allowed_degrees == {1, 3, 5} and m.max_generic_interval == 3
    assert m.min_stepwise_ratio == F(2, 3) and m.allow_chromatic is False and m.direction == "up"
    assert a.merge(MelodyConstraints()) == a
    with pytest.raises(ValueError):
        b.merge(MelodyConstraints(direction="down"))
    with pytest.raises(ValueError):
        a.merge(MelodyConstraints(voice=2))


def test_conflictos():
    assert MelodyConstraints(range_low=P("Sol4"), range_high=P("Do4")).conflicts()[0].startswith("Ámbito imposible")
    c = MelodyConstraints(allowed_degrees={1, 2}, first_degrees={5}).conflicts()
    assert any("empezar" in m for m in c)
    assert MelodyConstraints(allowed_degrees=set()).conflicts()
    assert MelodyConstraints(allow_repeated_notes=True, allowed_intervals={"2M"}).conflicts()
    assert MelodyConstraints(range_low=P("Do4"), range_high=P("Sol4")).conflicts() == []


def test_json_ida_y_vuelta():
    r = MelodyConstraints(range_low=P("Sib3"), range_high=P("Re5"), first_degrees={1}, last_pitch_classes={PitchClass("B", -1)},
                          allowed_degrees={1, 3, 5}, allow_chromatic=False, allowed_intervals={"2M", "3m"},
                          max_generic_interval=5, direction="up", allow_repeated_notes=False, min_stepwise_ratio=F(2, 3), voice=2)
    assert MelodyConstraints.from_dict(json.loads(json.dumps(r.to_dict()))) == r
    assert MelodyConstraints.from_dict(MelodyConstraints().to_dict()) == MelodyConstraints()


def test_validaciones_de_construccion():
    for bad in (dict(first_degrees={0}), dict(allowed_degrees={8}), dict(direction="lateral"), dict(min_stepwise_ratio=2), dict(max_generic_interval=0), dict(voice=0)):
        with pytest.raises(ValueError):
            MelodyConstraints(**bad)
