import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from compoedu.api.app import create_app
from compoedu.api.curriculum import LEVELS, TERMS, default_templates
from compoedu.api.storage import Storage
from compoedu.constraints import parse_melody_directive, parse_rhythm_directive
from compoedu.lyrics import ai
from compoedu.lyrics.fit import LyricsFitError

RH = "Utilizar exclusivamente negras, blancas y corcheas. No utilizar síncopas. Incluir silencios de corchea."
ME = "Ámbito Do4–Sol4. Empezar y terminar en la tónica. Intervalos de 2.ª y 3.ª mayores y menores. Sin cromatismos."


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    return TestClient(create_app(Storage(tmp_path / "t.db"), web_dir=tmp_path / "noweb"))


def gen(client, **kw):
    body = {"seed": 7, "rhythm_directive": RH, "melody_directive": ME, **kw}
    r = client.post("/api/generate", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_health(client):
    j = client.get("/api/health").json()
    assert j == {"ok": True, "version": "0.6.1", "ai_available": False}


def test_generar_devuelve_todo_y_cumple(client):
    j = gen(client)
    assert j["ok"] and j["validation"]["ok"] and j["seed"] == 7
    assert j["musicxml"].startswith("<?xml") and j["events"] and j["total_seconds"] > 0
    assert j["interpretation"]["rhythm"]["unrecognized"] == [] and j["interpretation"]["conflicts"] == []
    assert j["composition"]["schema_version"] == 1 and "1" in j["measure_starts_s"]
    assert gen(client) == j  # misma petición y semilla -> misma salida


def test_semilla_aleatoria_se_devuelve_y_reproduce(client):
    a = client.post("/api/generate", json={"rhythm_directive": RH}).json()
    b = client.post("/api/generate", json={"rhythm_directive": RH, "seed": a["seed"]}).json()
    assert a["composition"] == b["composition"]


def test_consigna_no_entendida_se_devuelve_nunca_se_ignora(client):
    j = gen(client, rhythm_directive=RH + " Que suene alegre.")
    assert [u["clause"] for u in j["interpretation"]["rhythm"]["unrecognized"]] == ["Que suene alegre"] or j["interpretation"]["rhythm"]["unrecognized"]


def test_imposible_422_con_conflictos(client):
    r = client.post("/api/generate", json={"rhythm_directive": "Utilizar exclusivamente negras. Incluir silencios de corchea."})
    assert r.status_code == 422 and r.json()["detail"]["conflicts"]


def test_ambito_del_formulario_se_fusiona_con_la_consigna(client):
    j = gen(client, melody_directive="", range_low="Do4", range_high="Mi4")
    from compoedu.model import composition_from_dict
    comp = composition_from_dict(j["composition"])
    midis = [e.pitch.midi for m in comp.parts[0].measures for e in m.voices[1] if hasattr(e, "pitch")]
    assert min(midis) >= 60 and max(midis) <= 64


def test_valores_de_formulario_invalidos(client):
    assert client.post("/api/generate", json={"meter": "7/3"}).status_code == 422
    assert client.post("/api/generate", json={"key": "Do raro"}).status_code == 422
    assert client.post("/api/generate", json={"range_low": "Xx9"}).status_code == 422


def test_voces_no_soportadas_se_avisa(client):
    assert any("Una voz" in m for m in gen(client, voices="Dos voces")["messages"])


def test_gallego_avisa_de_prosodia_pendiente(client):
    assert any("gallego" in m for m in gen(client, language="gl")["messages"])


LETRA = "Cantemos todos juntos hoy\nque la luna ya salió\nbailemos sin parar"


def test_musica_desde_letra(client):
    j = gen(client, mode="music_from_lyrics", lyrics=LETRA, rhythm_directive="", melody_directive="")
    assert j["ok"] and j["lyrics"]["prosody"]["ok"]
    assert "Can" in j["musicxml"]
    assert client.post("/api/generate", json={"mode": "music_from_lyrics"}).status_code == 422


def test_letra_desde_musica_sin_ia_da_plantilla_y_mensaje(client):
    base = gen(client)
    j = client.post("/api/generate", json={"mode": "lyrics_from_music", "composition": base["composition"]}).json()
    assert j["lyrics"]["syllable_template"] and not j["lyrics"]["ai_used"]
    assert any("Sin IA" in m for m in j["lyrics"]["messages"])
    assert client.post("/api/generate", json={"mode": "lyrics_from_music"}).status_code == 422


def test_encajar_letra_y_error_de_recuento(client):
    base = gen(client)["composition"]
    from compoedu.lyrics import note_slots
    from compoedu.model import composition_from_dict
    n = len(note_slots(composition_from_dict(base)))
    r = client.post("/api/lyrics/fit", json={"composition": base, "text": "la la"})
    assert r.status_code == 422 and r.json()["detail"]["notes"] == n and r.json()["detail"]["syllables"] == 2
    ok = client.post("/api/lyrics/fit", json={"composition": base, "text": " ".join(["la"] * n)})
    assert ok.status_code == 200 and ok.json()["prosody"] is not None


def test_validate_detecta_incumplimientos_con_posicion(client):
    base = gen(client)["composition"]
    j = client.post("/api/validate", json={"composition": base, "rhythm_directive": "Utilizar exclusivamente blancas."}).json()
    assert not j["validation"]["ok"]
    v = j["validation"]["violations"][0]
    assert v["measure"] and v["severity"] == "error" and "code" in v


def test_composicion_rota_422_y_no_integra_409(client):
    assert client.post("/api/validate", json={"composition": {"x": 1}}).status_code == 422
    base = gen(client)["composition"]
    broken = json.loads(json.dumps(base))
    broken["parts"][0]["measures"][0]["voices"]["1"].pop()
    r = client.post("/api/render", json={"composition": broken})
    assert r.status_code == 409 and r.json()["detail"]["integrity"]
    assert client.post("/api/export/midi", json={"composition": broken}).status_code == 409


def test_exportaciones(client):
    base = gen(client, title="Mi canción ñ")["composition"]
    x = client.post("/api/export/musicxml", json={"composition": base})
    assert x.status_code == 200 and x.content.startswith(b"<?xml") and "attachment" in x.headers["content-disposition"]
    m = client.post("/api/export/mxl", json={"composition": base})
    assert zipfile.ZipFile(io.BytesIO(m.content)).namelist()
    d = client.post("/api/export/midi", json={"composition": base})
    assert d.content[:4] == b"MThd"
    assert client.post("/api/export/pdf", json={"composition": base}).status_code == 404


def test_importar_ida_y_vuelta(client):
    base = gen(client)["composition"]
    xml = client.post("/api/export/musicxml", json={"composition": base}).content
    r = client.post("/api/import", files={"file": ("a.musicxml", xml, "application/xml")})
    assert r.status_code == 200 and r.json()["composition"]["parts"][0]["measures"] == base["parts"][0]["measures"]
    mxl = client.post("/api/export/mxl", json={"composition": base}).content
    assert client.post("/api/import", files={"file": ("a.mxl", mxl)}).status_code == 200
    assert client.post("/api/import", files={"file": ("a.xml", b"<no-xml")}).status_code == 422


def test_prosodia(client):
    j = client.post("/api/prosody/analyze", json={"text": "Cantemos todos juntos\nhoy"}).json()
    assert j["total_syllables"] == sum(ln["count"] for ln in j["lines"]) and j["lines"][0]["syllables"][0]["text"] == "Can"


def test_ia_sin_clave_503_y_con_transporte_simulado(client):
    base = gen(client)["composition"]
    r = client.post("/api/lyrics/suggest", json={"composition": base})
    assert r.status_code == 503
    from compoedu.model import composition_from_dict
    comp = composition_from_dict(base)
    calls = []

    def fake(system, user):
        calls.append(user)
        from compoedu.lyrics import note_slots
        return "la" if len(calls) == 1 else " ".join(["la"] * len(note_slots(comp)))
    text, fitted, n = ai.suggest_lyrics(comp, transport=fake)
    assert n == 2 and "falló" in calls[1] and text.split()[0] == "la"
    with pytest.raises(ai.AIFailed):
        ai.suggest_lyrics(comp, transport=lambda s, u: "la")


def test_proyectos_con_versiones(client):
    st = {"request": {"level": "1.º de Grado Elemental", "language": "es"}, "composition": {"a": 1}}
    c = client.post("/api/projects", json={"name": "Uno", "state": st}).json()
    pid = c["id"]
    assert client.put(f"/api/projects/{pid}", json={"state": {**st, "composition": {"a": 2}}, "label": "cambio"}).json()["version"] == 2
    p = client.get(f"/api/projects/{pid}").json()
    assert p["state"]["composition"] == {"a": 2} and [v["label"] for v in p["versions"]] == ["Versión inicial", "cambio"]
    assert client.get(f"/api/projects/{pid}/versions/1").json()["state"]["composition"] == {"a": 1}
    lst = client.get("/api/projects").json()
    assert lst[0]["versions"] == 2 and lst[0]["level"] == "1.º de Grado Elemental"
    assert client.get("/api/projects/99").status_code == 404 and client.put("/api/projects/99", json={"state": {}}).status_code == 404
    assert client.delete(f"/api/projects/{pid}").json() == {"ok": True}
    assert client.get(f"/api/projects/{pid}").status_code == 404


def test_plantillas_editables_y_restaurables(client):
    cur = client.get("/api/curriculum").json()
    assert cur["levels"] == LEVELS and cur["terms"] == TERMS and len(cur["templates"]) == len(LEVELS) * len(TERMS)
    key = "1.º de Grado Elemental|Primer trimestre"
    assert cur["templates"][key]["source"] == "sugerencia_editable"
    t = {**cur["templates"][key], "bars": 12}
    assert client.put("/api/curriculum", json={"key": key, "template": t}).json() == {"ok": True}
    after = client.get("/api/curriculum").json()["templates"][key]
    assert after["bars"] == 12 and after["source"] == "usuaria"
    client.delete("/api/curriculum", params={"key": key})
    assert client.get("/api/curriculum").json()["templates"][key]["bars"] == 8
    assert client.put("/api/curriculum", json={"key": "x|y", "template": {}}).status_code == 422


@pytest.mark.parametrize("key", sorted(default_templates()))
def test_toda_plantilla_sugerida_se_entiende_y_genera(client, key):
    t = default_templates()[key]
    assert parse_rhythm_directive(t["rhythm_directive"]).complete, t["rhythm_directive"]
    assert parse_melody_directive(t["melody_directive"]).complete, t["melody_directive"]
    body = {k: t[k] for k in ("meter", "key", "tempo_bpm", "bars", "range_low", "range_high", "rhythm_directive", "melody_directive")}
    for seed in (1, 2, 3):
        r = client.post("/api/generate", json={**body, "range_low": t["range_low"] or None, "range_high": t["range_high"] or None, "seed": seed})
        assert r.status_code == 200, (key, r.text)
        assert r.json()["ok"], (key, r.json()["validation"])


def test_sin_web_compilada_la_raiz_informa(client):
    assert "no está compilada" in client.get("/").json()["detail"]


def test_sirve_la_web_y_no_permite_salir_del_directorio(tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>CompoEdu</html>")
    (dist / "assets" / "a.js").write_text("x=1")
    (tmp_path / "secreto.txt").write_text("no")
    c = TestClient(create_app(Storage(tmp_path / "t.db"), web_dir=dist))
    assert "CompoEdu" in c.get("/").text and c.get("/assets/a.js").text == "x=1"
    assert "CompoEdu" in c.get("/ruta/del/spa").text
    assert "no" != c.get("/..%2fsecreto.txt").text and c.get("/api/nada").status_code == 404


def test_nombre_de_archivo_con_tilde_y_alternativa_ascii(client):
    base = gen(client, title="Canción de otoño")["composition"]
    cd = client.post("/api/export/musicxml", json={"composition": base}).headers["content-disposition"]
    assert 'filename="Cancion_de_otono.musicxml"' in cd and "filename*=UTF-8''Canci%C3%B3n_de_oto%C3%B1o.musicxml" in cd
    base["title"] = "日本語"
    cd = client.post("/api/export/midi", json={"composition": base}).headers["content-disposition"]
    assert 'filename="composicion.mid"' in cd


def test_ambito_del_formulario_incompatible_con_la_consigna_se_rechaza(client):
    r = client.post("/api/generate", json={"melody_directive": "Ámbito Do4–Sol4.", "range_low": "La4", "range_high": "Do5"})
    assert r.status_code == 422 and r.json()["detail"]["conflicts"]


def test_curso_completo_es_mas_largo_que_un_trimestre():
    t = default_templates()
    for level in LEVELS:
        assert t[f"{level}|Curso completo"]["bars"] == 16 and t[f"{level}|Primer trimestre"]["bars"] == 8
