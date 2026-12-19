import json
from fractions import Fraction as F

import pytest

from compoedu.model import (
    Chord, ChordSymbol, Composition, Duration, Instrument, KeySignature, Lyric, Measure, Note,
    Part, Pitch, PitchClass, Rest, Tempo, TimeSignature, Tuplet, check_integrity,
    composition_from_dict, composition_to_dict,
)

NEGRA = Duration.from_name("negra")
CORCHEA = Duration.from_name("corchea")
BLANCA = Duration.from_name("blanca")


def mk(measures, title="t"):
    part = Part("P1", "Melodía", Instrument("Voz", 52), measures)
    return Composition(title, Tempo(NEGRA, 100), [part])


def note(name, dur=NEGRA, **kw):
    return Note(dur, Pitch.parse(name), **kw)


def codes(comp):
    return sorted(i.code for i in check_integrity(comp))


# -- integridad de compases -------------------------------------------
def test_compas_4_4_correcto():
    m = Measure(1, {1: [note("Do4"), note("Re4"), note("Mi4"), note("Fa4")]},
                time_signature=TimeSignature(4, 4), key_signature=KeySignature(0))
    assert codes(mk([m])) == []


def test_regresion_prototipo_6_8_con_negras_esta_desbordado():
    """El prototipo v0.1 escribía 6 negras en 6/8 (capacidad real: 3/4 de redonda)."""
    seis_negras = [note("Do4")] * 6
    m = Measure(1, {1: seis_negras}, time_signature=TimeSignature(6, 8), key_signature=KeySignature(0))
    issues = check_integrity(mk([m]))
    assert [i.code for i in issues] == ["MEASURE_OVERFULL"]
    assert "3/2 > capacidad 3/4" in issues[0].message


def test_6_8_con_seis_corcheas_es_correcto():
    m = Measure(1, {1: [note("Do4", CORCHEA)] * 6}, time_signature=TimeSignature(6, 8), key_signature=KeySignature(0))
    assert codes(mk([m])) == []


def test_9_8_y_12_8():
    for n in (9, 12):
        m = Measure(1, {1: [note("Do4", CORCHEA)] * n}, time_signature=TimeSignature(n, 8), key_signature=KeySignature(0))
        assert codes(mk([m])) == []


def test_compas_incompleto_y_vacio():
    m = Measure(1, {1: [note("Do4"), note("Re4"), note("Mi4")]}, time_signature=TimeSignature(4, 4), key_signature=KeySignature(0))
    assert codes(mk([m])) == ["MEASURE_UNDERFULL"]
    assert codes(mk([Measure(1, {}, time_signature=TimeSignature(4, 4), key_signature=KeySignature(0))])) == ["EMPTY_MEASURE"]


def test_tresillos_llenan_el_compas_exactamente():
    tr = Tuplet(3, 2)
    tresillo = [note("Do4", Duration.from_name("corchea", tuplet=tr)) for _ in range(3)]
    m = Measure(1, {1: tresillo + [note("Re4"), note("Mi4", BLANCA)]},
                time_signature=TimeSignature(4, 4), key_signature=KeySignature(0))
    assert codes(mk([m])) == []


def test_anacrusa_con_actual_length():
    pickup = Measure(0, {1: [note("Sol4")]}, time_signature=TimeSignature(4, 4), key_signature=KeySignature(0), actual_length=F(1, 4))
    full = Measure(1, {1: [note("Do5", Duration.from_name("redonda"))]})
    comp = mk([pickup, full])
    assert codes(comp) == []
    assert comp.parts[0].measure_start_offsets() == [F(0), F(1, 4)]
    assert comp.total_length == F(5, 4)
    # sin declarar actual_length, el mismo compás es incompleto
    pickup_sin = Measure(0, {1: [note("Sol4")]}, time_signature=TimeSignature(4, 4), key_signature=KeySignature(0))
    assert "MEASURE_UNDERFULL" in codes(mk([pickup_sin, full]))


def test_compas_heredado_y_cambio_de_compas():
    m1 = Measure(1, {1: [note("Do4", Duration.from_name("redonda"))]}, time_signature=TimeSignature(4, 4), key_signature=KeySignature(0))
    m2 = Measure(2, {1: [note("Do4", Duration.from_name("blanca", dots=1))]}, time_signature=TimeSignature(3, 4))
    m3 = Measure(3, {1: [note("Re4", Duration.from_name("blanca", dots=1))]})  # hereda 3/4
    assert codes(mk([m1, m2, m3])) == []


def test_sin_compas_ni_armadura():
    m = Measure(1, {1: [note("Do4")]})
    assert {"MISSING_TIME_SIGNATURE", "MISSING_KEY_SIGNATURE"} <= set(codes(mk([m])))


def test_numeracion():
    ts, ks = TimeSignature(1, 4), KeySignature(0)
    a = Measure(1, {1: [note("Do4")]}, time_signature=ts, key_signature=ks)
    b = Measure(3, {1: [note("Re4")]})
    assert codes(mk([a, b])) == ["MEASURE_NUMBERING"]


def test_voces_independientes():
    m = Measure(1, {1: [note("Do5", Duration.from_name("redonda"))],
                    2: [note("Do4"), note("Re4")]},
                time_signature=TimeSignature(4, 4), key_signature=KeySignature(0))
    issues = check_integrity(mk([m]))
    assert [(i.code, i.voice) for i in issues] == [("MEASURE_UNDERFULL", 2)]


# -- ligaduras ---------------------------------------------------------
def _tie_measures(first, second):
    ts, ks = TimeSignature(1, 4), KeySignature(0)
    return [Measure(1, {1: [first]}, time_signature=ts, key_signature=ks), Measure(2, {1: [second]})]


def test_ligadura_entre_compases_correcta():
    assert codes(mk(_tie_measures(note("Do4", tie_start=True), note("Do4", tie_stop=True)))) == []


def test_ligadura_con_alturas_distintas():
    assert codes(mk(_tie_measures(note("Do4", tie_start=True), note("Re4", tie_stop=True)))) == ["TIE_PITCH_MISMATCH"]


def test_ligadura_enarmonica_no_es_ligadura():
    # Mib4 -> Re#4 suenan igual pero se escriben distinto: MusicXML exige la misma escritura
    assert codes(mk(_tie_measures(note("Mib4", tie_start=True), note("Re#4", tie_stop=True)))) == ["TIE_PITCH_MISMATCH"]


def test_ligadura_sin_destino_o_huerfana():
    assert codes(mk(_tie_measures(note("Do4", tie_start=True), note("Do4")))) == ["TIE_TARGET_MISSING"]
    assert codes(mk(_tie_measures(note("Do4"), note("Do4", tie_stop=True)))) == ["TIE_ORPHAN_STOP"]
    one = Measure(1, {1: [note("Do4", tie_start=True)]}, time_signature=TimeSignature(1, 4), key_signature=KeySignature(0))
    assert codes(mk([one])) == ["TIE_DANGLING"]


def test_cadena_de_ligaduras_y_silencio_ligado():
    ts, ks = TimeSignature(1, 4), KeySignature(0)
    ms = [Measure(1, {1: [note("Do4", tie_start=True)]}, time_signature=ts, key_signature=ks),
          Measure(2, {1: [note("Do4", tie_start=True, tie_stop=True)]}),
          Measure(3, {1: [note("Do4", tie_stop=True)]})]
    assert codes(mk(ms)) == []
    assert Rest(NEGRA).length == F(1, 4)


# -- acordes -----------------------------------------------------------
def test_acorde_necesita_dos_alturas():
    with pytest.raises(ValueError):
        Chord(NEGRA, (Pitch.parse("Do4"),))
    c = Chord(NEGRA, (Pitch.parse("Sol4"), Pitch.parse("Do4")))
    assert [p.midi for p in c.pitches] == [60, 67]


# -- tempo / duración total -------------------------------------------
def test_tiempos_exactos():
    t = Tempo(NEGRA, 60)
    assert t.seconds_per_whole == 4 and t.seconds(F(3, 4)) == 3
    t2 = Tempo(Duration.from_name("negra", dots=1), 60)  # negra con puntillo = 60 -> 3/8 por pulso
    assert t2.seconds_per_whole == F(8, 3)
    m = Measure(1, {1: [note("Do4", Duration.from_name("redonda"))]}, time_signature=TimeSignature(4, 4), key_signature=KeySignature(0))
    assert mk([m]).total_seconds == F(240, 100)  # 4 negras a 100 bpm = 2.4 s


# -- serialización -----------------------------------------------------
def _rich_composition():
    tr = Tuplet(3, 2)
    ms = [
        Measure(0, {1: [note("Sol4", lyric=Lyric("Ca", "begin"))]}, time_signature=TimeSignature(6, 8),
                key_signature=KeySignature.from_name("Sib mayor"), actual_length=F(1, 8)),
        Measure(1, {1: [note("Do5", Duration.from_name("negra", dots=1), tie_start=True, lyric=Lyric("mi", "end")),
                        Rest(Duration.from_name("corchea")),
                        note("Re5", Duration.from_name("corchea", tuplet=tr)), note("Mib5", Duration.from_name("corchea", tuplet=tr)),
                        note("Fa5", Duration.from_name("corchea", tuplet=tr)), Rest(Duration.from_name("corchea"), measure_rest=False)],
                   2: [Chord(Duration.from_name("blanca", dots=1), (Pitch.parse("Sib3"), Pitch.parse("Re4"), Pitch.parse("Fa4")))]},
                harmony=[ChordSymbol(F(0), PitchClass("B", -1), "major"), ChordSymbol(F(3, 8), PitchClass("F", 0), "dominant7", PitchClass("A", 0))]),
    ]
    c = mk(ms, "Canción de prueba")
    c.metadata = {"nivel": "2.º de Grado Elemental", "trimestre": 2}
    c.language = "gl"
    return c


def test_ida_y_vuelta_json_sin_perdida():
    c = _rich_composition()
    d = composition_to_dict(c)
    text = json.dumps(d, ensure_ascii=False)
    back = composition_from_dict(json.loads(text))
    assert composition_to_dict(back) == d
    assert back.parts[0].measures[1].voices[1][2].duration.value == F(1, 12)
    assert back.tempo == c.tempo and back.language == "gl"
    assert back.parts[0].measures[0].key_signature == KeySignature(-2, "major")


def test_el_json_no_contiene_decimales_en_duraciones():
    text = json.dumps(composition_to_dict(_rich_composition()))
    assert '"base": "1/8"' in text and '"bpm": "100/1"' in text
    assert "0.125" not in text and "0.0833" not in text


def test_version_de_esquema():
    d = composition_to_dict(_rich_composition())
    d["schema_version"] = 99
    with pytest.raises(ValueError):
        composition_from_dict(d)
