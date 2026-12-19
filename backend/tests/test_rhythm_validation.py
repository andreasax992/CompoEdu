from fractions import Fraction as F

import pytest

from compoedu.constraints import RhythmConstraints, RhythmPattern
from compoedu.model import place_events, sounding_spans
from compoedu.validation import find_counterbeats, find_syncopations, validate_rhythm

from helpers import build

NEGRA, BLANCA, CORCHEA, SEMI = F(1, 4), F(1, 2), F(1, 8), F(1, 16)
Q4 = ["n4:Do4", "n4:Re4", "n4:Mi4", "n4:Fa4"]


def codes(report):
    return [v.code for v in report.violations]


def syncopes(comp):
    part = comp.parts[0]
    return [(s.pieces[0].measure_number, s.pieces[0].local_offset) for s in find_syncopations(part, sounding_spans(place_events(part, 1)))]


# -- figuras ----------------------------------------------------------
def test_figuras_permitidas_senala_compas_y_posicion_exactos():
    rules = RhythmConstraints(allowed_note_figures={NEGRA, BLANCA, CORCHEA}, allowed_rest_figures={NEGRA, BLANCA, CORCHEA})
    ok = ["n4:Do4", "n4:Re4", "n8:Mi4", "n8:Fa4", "n4:Sol4"]
    mal = ["n4:Do4", "n4:Re4", "n4:Mi4"] + ["n16:Fa4"] * 4
    comp = build([ok, mal])
    rep = validate_rhythm(comp, rules)
    assert not rep.ok
    assert codes(rep) == ["FIGURE_NOT_ALLOWED"] * 4
    assert {v.measure for v in rep.violations} == {2}
    assert [v.offset for v in rep.violations] == [F(3, 4), F(13, 16), F(7, 8), F(15, 16)]


def test_composicion_conforme_pasa():
    rules = RhythmConstraints(allowed_note_figures={NEGRA, BLANCA, CORCHEA})
    assert validate_rhythm(build([Q4, ["n2:Do4", "n4:Re4", "n4:Mi4"]]), rules).ok


def test_silencios_se_validan_aparte_de_las_notas():
    rules = RhythmConstraints(allowed_rest_figures={NEGRA}, forbidden_rest_figures={CORCHEA})
    comp = build([["n4:Do4", "n4:Re4", "n4:Mi4", "r8", "n8:Fa4"]])
    rep = validate_rhythm(comp, rules)
    assert sorted(codes(rep)) == ["FIGURE_FORBIDDEN", "FIGURE_NOT_ALLOWED"]
    assert all("silencio" in v.message.lower() for v in rep.violations)


def test_figura_prohibida():
    comp = build([["n4:Do4", "n4:Re4", "n4:Mi4"] + ["n16:Fa4"] * 4])
    assert codes(validate_rhythm(comp, RhythmConstraints(forbidden_note_figures={SEMI}))) == ["FIGURE_FORBIDDEN"] * 4


def test_figuras_exigidas():
    rules = RhythmConstraints(required_rest_figures={CORCHEA})
    assert codes(validate_rhythm(build([Q4]), rules)) == ["REQUIRED_FIGURE_MISSING"]
    assert validate_rhythm(build([["n4:Do4", "n4:Re4", "n4:Mi4", "r8", "n8:Fa4"]]), rules).ok
    # un silencio de corchea no cuenta como NOTA de corchea
    rules2 = RhythmConstraints(required_note_figures={CORCHEA})
    assert codes(validate_rhythm(build([["n4:Do4", "n4:Re4", "n4:Mi4", "r8", "r8"]]), rules2)) == ["REQUIRED_FIGURE_MISSING"]


# -- puntillos, grupos especiales, ligaduras --------------------------
def test_puntillos():
    comp = build([["n2.:Do4", "n4:Re4"], ["n2..:Do4", "n8:Re4"]])
    assert codes(validate_rhythm(comp, RhythmConstraints(max_dots=0))) == ["DOTS_EXCEEDED"] * 2
    rep = validate_rhythm(comp, RhythmConstraints(max_dots=1))
    assert codes(rep) == ["DOTS_EXCEEDED"] and rep.violations[0].measure == 2
    assert validate_rhythm(comp, RhythmConstraints(max_dots=2)).ok


def test_tresillos_no_permitidos():
    comp = build([["n8t:Do4", "n8t:Re4", "n8t:Mi4", "n4:Fa4", "n2:Sol4"]])
    assert codes(validate_rhythm(comp, RhythmConstraints(allow_tuplets=False))) == ["TUPLET_NOT_ALLOWED"] * 3
    assert validate_rhythm(comp, RhythmConstraints(allow_tuplets=True)).ok


def test_ligaduras_no_permitidas():
    comp = build([["n4:Do4", "n4:Re4", "n4:Mi4", "n4:Fa4>"], ["<n4:Fa4", "n4:Sol4", "n4:La4", "n4:Si4"]])
    rep = validate_rhythm(comp, RhythmConstraints(allow_ties=False))
    assert codes(rep) == ["TIE_NOT_ALLOWED"] and rep.violations[0].measure == 1


# -- síncopas ---------------------------------------------------------
def test_sincopa_corchea_negra_corchea():
    comp = build([["n8:Do4", "n4:Re4", "n8:Mi4", "n2:Fa4"]])
    assert syncopes(comp) == [(1, F(1, 8))]
    rep = validate_rhythm(comp, RhythmConstraints(allow_syncopation=False))
    assert codes(rep) == ["SYNCOPATION_NOT_ALLOWED"] and rep.violations[0].offset == F(1, 8)


def test_sin_sincopa_en_figuras_regulares():
    assert syncopes(build([Q4])) == []
    assert syncopes(build([["n1:Do4"]])) == []
    assert syncopes(build([["n4:Do4", "n4:Re4", "n2:Mi4"]])) == []  # blanca en el 3.er tiempo
    assert validate_rhythm(build([Q4]), RhythmConstraints(allow_syncopation=False)).ok


def test_blanca_en_el_segundo_tiempo_de_4_4_es_sincopa_pero_no_en_3_4():
    assert syncopes(build([["n4:Do4", "n2:Re4", "n4:Mi4"]])) == [(1, F(1, 4))]
    assert syncopes(build([["n4:Do4", "n2:Re4"]], ts=(3, 4))) == []


def test_sincopa_por_ligadura_a_traves_de_la_barra():
    comp = build([["n4:Do4", "n4:Re4", "n4:Mi4", "n4:Fa4>"], ["<n4:Fa4", "n4:Sol4", "n4:La4", "n4:Si4"]])
    assert syncopes(comp) == [(1, F(3, 4))]


def test_sincopa_en_compas_compuesto():
    assert syncopes(build([["n8:Do4", "n8:Re4", "n4:Mi4", "n8:Fa4", "n8:Sol4"]], ts=(6, 8))) == [(1, F(1, 4))]
    assert syncopes(build([["n4.:Do4", "n4.:Re4"]], ts=(6, 8))) == []


def test_grupos_especiales_no_se_evaluan_como_sincopa():
    comp = build([["n4t:Do4", "n4t:Re4", "n4t:Mi4", "n2:Fa4"]])
    assert syncopes(comp) == []


def test_anacrusa_no_se_confunde_con_sincopa():
    comp = build([["n4:Sol4"], ["n1:Do5"]], pickup=F(1, 4))
    assert syncopes(comp) == []


def test_anacrusa_ocupa_el_final_del_compas_metrico():
    # La negra de la anacrusa cae en el 4.º tiempo (nivel 2); ligada al 1.er tiempo siguiente es síncopa.
    comp = build([["n4:Sol4>"], ["<n4:Sol4", "n4:La4", "n4:Si4", "n4:Do5"]], pickup=F(1, 4))
    assert syncopes(comp) == [(0, F(0))]
    # Sin ligadura, la misma anacrusa no lo es.
    assert syncopes(build([["n4:Sol4"], ["n4:Sol4", "n4:La4", "n4:Si4", "n4:Do5"]], pickup=F(1, 4))) == []


# -- contratiempos y anacrusa -----------------------------------------
def test_contratiempo():
    comp = build([["r8", "n8:Do4", "n4:Re4", "n4:Mi4", "n4:Fa4"]])
    part = comp.parts[0]
    found = find_counterbeats(part, place_events(part, 1))
    assert [(p.measure_number, p.local_offset) for p in found] == [(1, F(1, 8))]
    assert codes(validate_rhythm(comp, RhythmConstraints(allow_counterbeats=False))) == ["COUNTERBEAT_NOT_ALLOWED"]
    # la misma corchea sin silencio previo no es contratiempo
    assert validate_rhythm(build([["n8:Do4", "n8:Do4", "n4:Re4", "n4:Mi4", "n4:Fa4"]]), RhythmConstraints(allow_counterbeats=False)).ok


def test_anacrusa_no_permitida():
    comp = build([["n4:Sol4"], ["n1:Do5"]], pickup=F(1, 4))
    assert codes(validate_rhythm(comp, RhythmConstraints(allow_pickup=False))) == ["PICKUP_NOT_ALLOWED"]
    assert validate_rhythm(comp, RhythmConstraints(allow_pickup=True)).ok
    assert validate_rhythm(build([Q4]), RhythmConstraints(allow_pickup=False)).ok


# -- patrones ---------------------------------------------------------
def test_patron_en_cada_compas():
    pat = RhythmPattern(((NEGRA, False), (NEGRA, False), (CORCHEA, False), (CORCHEA, False), (NEGRA, False)))
    bien = ["n4:Do4", "n4:Re4", "n8:Mi4", "n8:Fa4", "n4:Sol4"]
    comp = build([bien, Q4, bien])
    rep = validate_rhythm(comp, RhythmConstraints(patterns=(pat,)))
    assert codes(rep) == ["PATTERN_MISSING"] and rep.violations[0].measure == 2


def test_patron_en_cualquier_parte_y_con_silencios():
    pat = RhythmPattern(((CORCHEA, True), (CORCHEA, False)), scope="anywhere")
    con = build([Q4, ["r8", "n8:Do4", "n4:Re4", "n4:Mi4", "n4:Fa4"]])
    sin = build([Q4, Q4])
    assert validate_rhythm(con, RhythmConstraints(patterns=(pat,))).ok
    assert codes(validate_rhythm(sin, RhythmConstraints(patterns=(pat,)))) == ["PATTERN_MISSING"]


def test_patron_ignora_compases_incompletos():
    pat = RhythmPattern(((F(1), False),))
    comp = build([["n4:Sol4"], ["n1:Do5"], ["n1:Re5"]], pickup=F(1, 4))
    assert validate_rhythm(comp, RhythmConstraints(patterns=(pat,))).ok


def test_patron_en_voz_inexistente():
    pat = RhythmPattern(((NEGRA, False),), scope="anywhere", voice=2)
    assert codes(validate_rhythm(build([Q4]), RhythmConstraints(patterns=(pat,)))) == ["PATTERN_MISSING"]


def test_patron_en_segunda_voz():
    pat = RhythmPattern(((BLANCA, False), (BLANCA, False)), voice=2)
    comp = build([["n1:Do5"]], voices={2: [["n2:Do4", "n2:Sol3"]]})
    assert validate_rhythm(comp, RhythmConstraints(patterns=(pat,))).ok


# -- generales --------------------------------------------------------
def test_sin_restricciones_no_hay_violaciones():
    comp = build([["n8:Do4", "n4:Re4", "n8:Mi4", "n2:Fa4"]])
    assert RhythmConstraints().is_empty
    assert validate_rhythm(comp, RhythmConstraints()).ok


def test_informe_legible():
    comp = build([["n4:Do4", "n4:Re4", "n4:Mi4"] + ["n16:Fa4"] * 4])
    rep = validate_rhythm(comp, RhythmConstraints(forbidden_note_figures={SEMI}))
    text = str(rep)
    assert "FIGURE_FORBIDDEN" in text and "compás 1" in text and "pos. 3/4" in text and "semicorchea" in text
    assert str(validate_rhythm(build([Q4]), RhythmConstraints(forbidden_note_figures={SEMI}))) == "Sin incumplimientos."


# -- fusión y conflictos ----------------------------------------------
def test_fusion_plantilla_y_consigna():
    plantilla = RhythmConstraints(allowed_note_figures={NEGRA, BLANCA}, max_dots=1, allow_tuplets=False)
    consigna = RhythmConstraints(allowed_note_figures={NEGRA, CORCHEA}, forbidden_note_figures={SEMI}, max_dots=0, allow_ties=True)
    m = plantilla.merge(consigna)
    assert m.allowed_note_figures == {NEGRA}
    assert m.forbidden_note_figures == {SEMI}
    assert m.max_dots == 0
    assert m.allow_tuplets is False and m.allow_ties is True
    assert plantilla.merge(RhythmConstraints()) == plantilla  # elemento neutro
    assert RhythmConstraints(allow_ties=True).merge(RhythmConstraints(allow_ties=False)).allow_ties is False


def test_conflictos():
    r = RhythmConstraints(allowed_note_figures={NEGRA}, required_note_figures={CORCHEA}, forbidden_rest_figures={CORCHEA},
                          required_rest_figures={CORCHEA})
    msgs = r.conflicts()
    assert any("corchea" in m and "no está entre las permitidas" in m for m in msgs)
    assert any("exige y se prohíbe" in m for m in msgs)
    assert RhythmConstraints(allowed_note_figures={NEGRA}, forbidden_note_figures={NEGRA}).conflicts() == [
        "No queda ninguna figura permitida para notas."]
    assert RhythmConstraints(allowed_note_figures={NEGRA}).conflicts() == []


def test_json_ida_y_vuelta():
    import json

    r = RhythmConstraints(
        allowed_note_figures={NEGRA, BLANCA}, forbidden_rest_figures={SEMI}, required_rest_figures={CORCHEA},
        max_dots=1, allow_syncopation=False, allow_pickup=True,
        patterns=(RhythmPattern(((NEGRA, False), (CORCHEA, True)), "anywhere", 2),),
    )
    back = RhythmConstraints.from_dict(json.loads(json.dumps(r.to_dict())))
    assert back == r
    assert RhythmConstraints.from_dict(RhythmConstraints().to_dict()) == RhythmConstraints()


def test_patron_invalido():
    with pytest.raises(ValueError):
        RhythmPattern(())
    with pytest.raises(ValueError):
        RhythmPattern(((NEGRA, False),), scope="otro")
