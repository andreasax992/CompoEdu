from fractions import Fraction as F

from compoedu.constraints import parse_rhythm_directive
from compoedu.validation import validate_rhythm

from helpers import build

NEGRA, BLANCA, CORCHEA, SEMI = F(1, 4), F(1, 2), F(1, 8), F(1, 16)


def test_exclusivamente_negras_blancas_y_corcheas():
    r = parse_rhythm_directive("Utilizar exclusivamente negras, blancas y corcheas.")
    assert r.complete
    assert r.constraints.allowed_note_figures == {NEGRA, BLANCA, CORCHEA}
    assert r.constraints.allowed_rest_figures == {NEGRA, BLANCA, CORCHEA}
    assert r.assumptions  # avisa de que se aplica también a los silencios


def test_no_utilizar_semicorcheas():
    r = parse_rhythm_directive("No utilizar semicorcheas.")
    assert r.complete and r.constraints.forbidden_note_figures == {SEMI} and r.constraints.forbidden_rest_figures == {SEMI}
    # «semicorchea» no debe confundirse con «corchea»
    assert CORCHEA not in r.constraints.forbidden_note_figures


def test_incluir_silencios_de_corchea():
    r = parse_rhythm_directive("Incluir silencios de corchea.")
    assert r.complete
    assert r.constraints.required_rest_figures == {CORCHEA} and not r.constraints.required_note_figures
    assert not r.assumptions


def test_no_utilizar_sincopas():
    r = parse_rhythm_directive("No utilizar síncopas.")
    assert r.complete and r.constraints.allow_syncopation is False


def test_varias_negaciones_en_una_clausula():
    r = parse_rhythm_directive("Sin ligaduras ni tresillos, sin dobles puntillos")
    c = r.constraints
    assert r.complete and c.allow_ties is False and c.allow_tuplets is False and c.max_dots == 1
    assert parse_rhythm_directive("sin puntillos").constraints.max_dots == 0


def test_clausulas_separadas_por_coma_no_o_y_no():
    r = parse_rhythm_directive("Solo negras y blancas, no usar silencios de corchea y no utilizar síncopas")
    c = r.constraints
    assert r.complete
    assert c.allowed_note_figures == {NEGRA, BLANCA}
    assert c.forbidden_rest_figures == {CORCHEA} and not c.forbidden_note_figures
    assert c.allow_syncopation is False


def test_acentos_y_mayusculas():
    assert parse_rhythm_directive("ÚNICAMENTE Negras").constraints.allowed_note_figures == {NEGRA}
    assert parse_rhythm_directive("No usar Contratiempos").constraints.allow_counterbeats is False
    assert parse_rhythm_directive("Sin anacrusa").constraints.allow_pickup is False


def test_nada_se_descarta_en_silencio():
    r = parse_rhythm_directive("Que suene alegre; incluir corcheas")
    assert not r.complete
    assert [u.clause for u in r.unrecognized] == ["Que suene alegre"]
    assert r.constraints.required_note_figures == {CORCHEA}  # lo reconocible sí se aplica


def test_frase_ambigua_se_devuelve_a_la_usuaria():
    r = parse_rhythm_directive("Utilizar negras y blancas")
    assert not r.complete and "Ambigua" in r.unrecognized[0].reason
    assert r.constraints.is_empty  # no se adivina


def test_texto_vacio():
    r = parse_rhythm_directive("")
    assert r.complete and r.constraints.is_empty
    assert parse_rhythm_directive(None).constraints.is_empty


def test_de_la_consigna_al_validador_de_extremo_a_extremo():
    r = parse_rhythm_directive("Utilizar exclusivamente negras, blancas y corcheas. No utilizar síncopas. Incluir silencios de corchea.")
    assert r.complete
    bien = build([["n4:Do4", "n4:Re4", "n4:Mi4", "r8", "n8:Fa4"], ["n2:Sol4", "n4:La4", "n4:Si4"]])
    assert validate_rhythm(bien, r.constraints).ok
    mal = build([["n8:Do4", "n4:Re4", "n8:Mi4", "n4:Fa4", "n8:Sol4", "n8:La4"],       # síncopa; sin silencio de corchea
                 ["n4:Si4", "n4:Do5", "n16:Re5", "n16:Mi5", "n16:Fa5", "n16:Sol5", "n4:La5"]])  # semicorcheas
    rep = validate_rhythm(mal, r.constraints)
    assert not rep.ok
    assert set(rep.codes()) == {"SYNCOPATION_NOT_ALLOWED", "REQUIRED_FIGURE_MISSING", "FIGURE_NOT_ALLOWED"}
    assert len(rep.by_code("FIGURE_NOT_ALLOWED")) == 4
