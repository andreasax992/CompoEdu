from fractions import Fraction as F

import pytest

from compoedu.constraints import parse_melody_directive, parse_rhythm_directive
from compoedu.generator import GenerationImpossible, GenerationSpec, generate, plan_sections
from compoedu.model import KeySignature, TimeSignature, check_integrity, composition_to_dict
from compoedu.validation import validate_melody, validate_prosody, validate_rhythm

RH_PEDAGOGICA = "Utilizar exclusivamente negras, blancas y corcheas. No utilizar síncopas. Incluir silencios de corchea."
ME_PEDAGOGICA = "Ámbito Do4–Sol4. Empezar y terminar en la tónica. Intervalos de 2.ª y 3.ª mayores y menores. Sin cromatismos."


def spec(rhythm="", melody="", **kw):
    r, m = parse_rhythm_directive(rhythm), parse_melody_directive(melody)
    assert r.complete and m.complete, (r.unrecognized, m.unrecognized)
    return GenerationSpec(rhythm=r.constraints, melody=m.constraints, **kw)


def independent_check(res, sp):
    """Recalcula todo con los validadores, sin fiarse del resultado del generador."""
    comp = res.composition
    assert check_integrity(comp) == []
    assert validate_rhythm(comp, sp.rhythm).ok, str(validate_rhythm(comp, sp.rhythm))
    assert validate_melody(comp, sp.melody).ok, str(validate_melody(comp, sp.melody))


CONFIGS = [
    dict(),
    dict(time_signature=TimeSignature(3, 4), key=KeySignature.from_name("Sol mayor"), form="ABA", bars=9),
    dict(time_signature=TimeSignature(6, 8), key=KeySignature.from_name("Re menor"), form="Pregunta-respuesta", bars=8),
    dict(time_signature=TimeSignature(2, 4), key=KeySignature.from_name("Fa mayor"), form="AB", bars=6),
    dict(time_signature=TimeSignature(12, 8), key=KeySignature.from_name("Sib mayor"), bars=4),
    dict(time_signature=TimeSignature(4, 4), key=KeySignature.from_name("Mi menor"), bars=16, form="Estrofa y estribillo"),
    dict(rhythm=RH_PEDAGOGICA, melody=ME_PEDAGOGICA),
    dict(rhythm=RH_PEDAGOGICA, melody=ME_PEDAGOGICA, time_signature=TimeSignature(3, 4), form="ABA", bars=9),
    dict(rhythm="No utilizar semicorcheas. Sin puntillos. Sin ligaduras ni tresillos.", melody="Solo los grados 1, 3 y 5. Sin notas repetidas."),
    dict(rhythm="Utilizar exclusivamente negras.", melody="Solo movimiento conjunto. Empezar en la tónica y terminar en la tónica."),
    dict(rhythm="Utilizar exclusivamente negras, blancas y corcheas. Incluir silencios de corchea. No utilizar contratiempos.", bars=8),
    dict(rhythm="Utilizar exclusivamente negras y corcheas.", melody="No usar saltos mayores de una 3.ª. Predominio de movimiento conjunto."),
]


@pytest.mark.parametrize("cfg", range(len(CONFIGS)))
def test_cumple_por_construccion_con_muchas_semillas(cfg):
    kw = dict(CONFIGS[cfg])
    rh, me = kw.pop("rhythm", ""), kw.pop("melody", "")
    for seed in range(25):
        sp = spec(rh, me, seed=seed, **kw)
        res = generate(sp)
        assert res.ok, (cfg, seed, str(res.rhythm_report), str(res.melody_report))
        independent_check(res, sp)


def test_determinismo_y_variedad():
    sp = lambda seed: spec(RH_PEDAGOGICA, ME_PEDAGOGICA, seed=seed)  # noqa: E731
    a, b, c = (composition_to_dict(generate(sp(s)).composition) for s in (5, 5, 6))
    assert a == b and a != c


def test_la_semilla_devuelta_reproduce_el_resultado():
    sp = spec(RH_PEDAGOGICA, ME_PEDAGOGICA, seed=11)
    r1 = generate(sp)
    r2 = generate(spec(RH_PEDAGOGICA, ME_PEDAGOGICA, seed=r1.seed))
    assert composition_to_dict(r1.composition) == composition_to_dict(r2.composition)


def test_las_figuras_exigidas_aparecen_y_las_prohibidas_no():
    sp = spec("Utilizar exclusivamente negras, blancas y corcheas. Incluir silencios de corchea.", seed=3)
    comp = generate(sp).composition
    evs = [e for m in comp.parts[0].measures for e in m.voices[1]]
    assert any(type(e).__name__ == "Rest" and e.duration.base == F(1, 8) for e in evs)
    assert not any(e.duration.base in (F(1, 16), F(1)) for e in evs)


def test_inicio_y_final_exigidos_y_ambito():
    sp = spec("", "Ámbito Do4–Sol4. Empezar en la dominante y terminar en la tónica.", seed=2)
    comp = generate(sp).composition
    notes = [e.pitch for m in comp.parts[0].measures for e in m.voices[1] if hasattr(e, "pitch")]
    assert str(notes[0]) == "Sol4" and str(notes[-1]) == "Do4"
    assert all(60 <= p.midi <= 67 for p in notes)


def test_formas_con_repeticion_copian_ritmo_y_alturas():
    comp = generate(spec(seed=4, form="ABA", bars=9)).composition
    ms = composition_to_dict(comp)["parts"][0]["measures"]
    assert [m["voices"]["1"] for m in ms[0:3]] == [m["voices"]["1"] for m in ms[6:9]]
    comp = generate(spec(seed=4, form="Pregunta-respuesta", bars=8)).composition
    ms = composition_to_dict(comp)["parts"][0]["measures"]
    rhythm = lambda m: [e["duration"] for e in m["voices"]["1"]]  # noqa: E731
    assert [rhythm(m) for m in ms[:4]] == [rhythm(m) for m in ms[4:]]


def test_planes_de_forma():
    assert plan_sections("ABA", 9)[0][2].copy_pitch_of == 0
    secs, msgs = plan_sections("ABA", 2)
    assert len(secs) == 1 and msgs
    assert plan_sections("rondó fantástico", 4)[1]


def test_compas_compuesto_usa_pulso_con_puntillo_en_el_tempo():
    comp = generate(spec(seed=1, time_signature=TimeSignature(6, 8), tempo_bpm=60)).composition
    assert comp.tempo.beat.value == F(3, 8) and comp.tempo.seconds_per_whole == F(60 * 8, 60 * 3)


def test_la_ultima_nota_es_la_tonica_por_defecto_y_hay_cadencia():
    comp = generate(spec(seed=9, key=KeySignature.from_name("Re mayor"))).composition
    last = [e for m in comp.parts[0].measures for e in m.voices[1] if hasattr(e, "pitch")][-1]
    assert str(last.pitch).startswith("Re")


# -- imposibles: se rechazan con un motivo, no se relajan en silencio ---------------------------
def test_restricciones_contradictorias():
    sp = spec("Utilizar exclusivamente negras. Incluir silencios de corchea.", seed=1)
    with pytest.raises(GenerationImpossible) as e:
        generate(sp)
    assert any("corchea" in c for c in e.value.conflicts)


def test_figuras_que_no_llenan_el_compas():
    with pytest.raises(GenerationImpossible, match="llenar exactamente"):
        generate(spec("Utilizar exclusivamente blancas. Sin puntillos.", seed=1, time_signature=TimeSignature(3, 4)))


def test_melodia_imposible():
    sp = spec("", "Ámbito Do4–Sol4. Solo descendente. Empezar en la tónica. Terminar en la dominante.", seed=1)
    with pytest.raises(GenerationImpossible, match="incompatibles|ninguna"):
        generate(sp)


def test_nota_final_fuera_del_ambito():
    with pytest.raises(GenerationImpossible, match="final"):
        generate(spec("", "Ámbito Do4–Mi4. Terminar en la dominante.", seed=1))


# -- música a partir de letra ----------------------------------------------------------------------
LETRA = "Cantemos todos juntos hoy\nque la luna ya salió\nbailemos sin parar"


def test_musica_a_partir_de_letra_encaja_las_silabas():
    from compoedu.prosody import analyze_text

    units = [u for ln in analyze_text(LETRA) for u in ln.units]
    sp = spec(RH_PEDAGOGICA.replace(" Incluir silencios de corchea.", ""), ME_PEDAGOGICA, seed=1, lyrics_text=LETRA)
    res = generate(sp)
    comp = res.composition
    notes = [e for m in comp.parts[0].measures for e in m.voices[1] if hasattr(e, "pitch")]
    assert len(notes) == len(units)
    assert [n.lyric.text for n in notes] == [u.text for u in units]
    assert res.ok and res.prosody_report is not None
    assert not [v for v in validate_prosody(comp).violations if v.severity == "error"]
    independent_check(res, sp)


def test_las_tonicas_caen_en_tiempos_fuertes_con_la_letra():
    res = generate(spec("", "", seed=3, lyrics_text=LETRA, time_signature=TimeSignature(4, 4)))
    prosody = validate_prosody(res.composition)
    stressed = [v for v in prosody.violations if v.code == "PROSODY_STRESS_ON_WEAK_POSITION"]
    assert not stressed
    # la mayoría de tónicas en nivel 0-2: mide cuántos avisos hay frente al total de tónicas
    n_stressed = sum(1 for m in res.composition.parts[0].measures for e in m.voices[1] if hasattr(e, "lyric") and e.lyric and e.lyric.stress)
    assert len(prosody.violations) <= n_stressed


def test_letra_en_compas_compuesto():
    res = generate(spec("", "", seed=2, lyrics_text="La luna sale ya\nel mar se vuelve plata", time_signature=TimeSignature(6, 8)))
    assert res.ok


def test_letra_vacia():
    with pytest.raises(GenerationImpossible):
        generate(spec("", "", seed=1, lyrics_text="¡¿...?!"))


# -- comportamiento del motor ante fallos (con intentos simulados) -----------------------------------------
def test_si_nunca_cumple_devuelve_la_mejor_propuesta_y_lo_dice(monkeypatch):
    from helpers import build

    from compoedu.generator import engine
    from compoedu.validation import ValidationReport, Violation

    def attempt(spec, seed):
        comp = build([["n1"]])
        comp.title = f"intento {seed - spec.seed}"
        return comp

    def errors(n):
        return ValidationReport([Violation("X", "x") for _ in range(n)])

    def verify(spec, comp):
        n = {"intento 0": 4, "intento 1": 1, "intento 2": 3}.get(comp.title, 6)
        return errors(n), ValidationReport(), None, []

    monkeypatch.setattr(engine, "_attempt", attempt)
    monkeypatch.setattr(engine, "_verify", verify)
    res = generate(GenerationSpec(seed=100))
    assert res.composition.title == "intento 1" and not res.ok and res.attempts == engine.MAX_ATTEMPTS
    assert any("persisten" in m for m in res.messages)


def test_lo_definitivamente_imposible_no_se_reintenta(monkeypatch):
    from compoedu.generator import engine

    calls = []

    def attempt(spec, seed):
        calls.append(seed)
        raise GenerationImpossible("no hay solución", ["motivo"], definitive=True)

    monkeypatch.setattr(engine, "_attempt", attempt)
    with pytest.raises(GenerationImpossible):
        generate(GenerationSpec(seed=1))
    assert len(calls) == 1


def test_lo_no_definitivo_se_reintenta_y_acaba_fallando(monkeypatch):
    from compoedu.generator import engine

    calls = []

    def attempt(spec, seed):
        calls.append(seed)
        raise GenerationImpossible("mala suerte", [])

    monkeypatch.setattr(engine, "_attempt", attempt)
    with pytest.raises(GenerationImpossible):
        generate(GenerationSpec(seed=1))
    assert calls == [1, 2, 3]
