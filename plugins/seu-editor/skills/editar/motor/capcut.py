"""Leva a edição pro CapCut, pra continuar mexendo por lá.

Monta um rascunho do CapCut com os cortes (direto dos arquivos originais, na
velocidade e no zoom de cada trecho), a legenda em texto editável, os textos
na tela, os insertos, os sons e a trilha.

O formato do rascunho do CapCut não é documentado e muda entre versões, então
nada aqui é escrito do zero: cada peça (trecho de vídeo, texto, áudio) é copiada
de um projeto que a própria pessoa já fez no CapCut dela e só tem tempo, arquivo
e posição trocados. Assim o rascunho sai na versão do CapCut instalada, com o
jeito de legenda que ela já usa.

Fica de fora (o CapCut não tem equivalente direto): cor e LUT, pessoa recortada
na frente de camada, palavra destacada com outra fonte e as animações de texto.
"""

import copy
import json
import os
import platform
import shutil
import subprocess
import time
import uuid

from . import plano as PL
from . import projeto as P

US = 1_000_000
W, H = 1080, 1920
# materiais auxiliares que acompanham um trecho e podem ser copiados com segurança
AUXILIARES = {"speeds", "canvases", "sound_channel_mappings", "placeholder_infos", "vocal_separations",
              "material_colors", "beats", "loudnesses", "material_animations"}
NAO_COPIAR = {"draft_info.json", "draft_info.json.bak", "draft_meta_info.json", "draft_cover.jpg",
              "draft_virtual_store.json", "key_value.json"}
FOTO_US = 10800 * US   # foto no CapCut fica com 3 horas de "duração" de origem


def _id():
    return str(uuid.uuid4()).upper()


def _us(seg):
    return int(round(seg * US))


def pastas_capcut():
    casa = os.path.expanduser("~")
    if os.environ.get("SEU_EDITOR_CAPCUT"):
        return [os.environ["SEU_EDITOR_CAPCUT"]]
    if platform.system() == "Darwin":
        return [os.path.join(casa, "Movies", "CapCut", "User Data", "Projects", "com.lveditor.draft")]
    if platform.system() == "Windows":
        local = os.environ.get("LOCALAPPDATA") or os.path.join(casa, "AppData", "Local")
        return [os.path.join(local, "CapCut", "User Data", "Projects", "com.lveditor.draft"),
                os.path.join(local, "CapCut Drafts")]
    return []


def pasta_capcut():
    return next((p for p in pastas_capcut() if os.path.isdir(p)), None)


def _ler(caminho):
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None   # rascunho criptografado (versões novas) ou quebrado


def _indice(d):
    return {x["id"]: (k, x) for k, v in (d.get("materials") or {}).items() if isinstance(v, list)
            for x in v if isinstance(x, dict) and "id" in x}


def achar_modelo(base):
    """O projeto mais recente da pessoa que dá pra ler e tem trecho de vídeo. Prefere um com texto e áudio."""
    candidatos = []
    for nome in os.listdir(base):
        pasta = os.path.join(base, nome)
        arq = os.path.join(pasta, "draft_info.json")
        if os.path.isfile(arq) and not os.path.exists(os.path.join(pasta, ".seu-editor")):
            candidatos.append((os.path.getmtime(arq), pasta))
    melhor, nota_melhor = None, -1
    for _, pasta in sorted(candidatos, reverse=True)[:40]:
        d = _ler(os.path.join(pasta, "draft_info.json"))
        if not d or not d.get("tracks"):
            continue
        idx = _indice(d)
        tipos = {t.get("type") for t in d["tracks"] if t.get("segments")}
        tem_video = any(idx.get(g.get("material_id"), ("", {}))[0] == "videos"
                        for t in d["tracks"] if t.get("type") == "video" for g in t.get("segments", []))
        if not tem_video:
            continue
        nota = 1 + ("text" in tipos) * 2 + ("audio" in tipos)
        if nota > nota_melhor:
            melhor, nota_melhor = (pasta, d), nota
        if nota_melhor == 4:
            break
    return melhor


class _Montador:
    def __init__(self, modelo):
        self.m = modelo
        self.idx = _indice(modelo)
        self.d = copy.deepcopy(modelo)
        for k, v in self.d.get("materials", {}).items():
            if isinstance(v, list):
                self.d["materials"][k] = []
        self.d["tracks"] = []
        if isinstance(self.d.get("keyframes"), dict):
            self.d["keyframes"] = {k: [] for k in self.d["keyframes"]}
        self.d["relationships"] = []
        self.modelos = self._escolher_modelos()

    # ---------- peças do modelo ----------
    def _segs(self, tipo):
        for t in self.m["tracks"]:
            if t.get("type") == tipo:
                for g in t.get("segments", []):
                    k, mat = self.idx.get(g.get("material_id"), (None, None))
                    if mat is not None:
                        yield t, g, k, mat

    def _escolher_modelos(self):
        out = {}
        v = next(((t, g, k, mat) for t, g, k, mat in self._segs("video") if k == "videos"), None)
        out["video"] = v
        textos = [(t, g, k, mat) for t, g, k, mat in self._segs("text") if k == "texts"]
        if textos:
            def assinatura(x):
                st = self._estilo(x[3])
                return (json.dumps(st.get("font", {}), sort_keys=True), round(st.get("size", 0), 1))
            contagem = {}
            for x in textos:
                contagem[assinatura(x)] = contagem.get(assinatura(x), 0) + 1
            comum = max(contagem, key=contagem.get)
            out["legenda"] = next(x for x in textos if assinatura(x) == comum)
            outros = [x for x in textos if assinatura(x) != comum]
            out["titulo"] = max(outros, key=lambda x: self._estilo(x[3]).get("size", 0)) if outros else out["legenda"]
        out["audio"] = next(((t, g, k, mat) for t, g, k, mat in self._segs("audio") if k == "audios"), None)
        return out

    @staticmethod
    def _estilo(mat):
        try:
            return (json.loads(mat.get("content") or "{}").get("styles") or [{}])[0]
        except Exception:
            return {}

    def _novo_material(self, chave, modelo, **campos):
        mat = copy.deepcopy(modelo)
        mat["id"] = _id()
        mat.update(campos)
        self.d["materials"].setdefault(chave, []).append(mat)
        return mat

    def _novo_segmento(self, g_modelo, mat, alvo_ini, alvo_dur, fonte_ini=None, fonte_dur=None, vel=1.0,
                       volume=1.0, escala=None, pos=None, canvas_desfocado=False):
        g = copy.deepcopy(g_modelo)
        g["id"] = _id()
        g["material_id"] = mat["id"]
        g["target_timerange"] = {"start": alvo_ini, "duration": alvo_dur}
        if fonte_ini is None:
            g["source_timerange"] = None if g_modelo.get("source_timerange") is None else {"start": 0, "duration": alvo_dur}
        else:
            g["source_timerange"] = {"start": fonte_ini, "duration": fonte_dur}
        g["speed"] = vel
        g["volume"] = volume
        g["common_keyframes"] = []
        g["keyframe_refs"] = []
        g["visible"] = True
        refs, tem_vel = [], False
        for r in g_modelo.get("extra_material_refs") or []:
            k, x = self.idx.get(r, (None, None))
            if k not in AUXILIARES:
                continue
            y = copy.deepcopy(x)
            y["id"] = _id()
            if k == "speeds":
                y["speed"], y["curve_speed"], y["mode"], tem_vel = vel, None, 0, True
            elif k == "material_animations":
                y["animations"] = []
            elif k == "canvases" and canvas_desfocado:
                y.update(type="canvas_blur", blur=0.375)
            self.d["materials"].setdefault(k, []).append(y)
            refs.append(y["id"])
        if not tem_vel and abs(vel - 1) > 1e-3:
            y = {"curve_speed": None, "id": _id(), "mode": 0, "speed": vel, "type": "speed"}
            self.d["materials"].setdefault("speeds", []).append(y)
            refs.append(y["id"])
        g["extra_material_refs"] = refs
        if escala is not None or pos is not None:
            clip = g.setdefault("clip", {})
            clip["rotation"] = 0.0
            clip["alpha"] = 1.0
            clip["flip"] = {"horizontal": False, "vertical": False}
            if escala is not None:
                clip["scale"] = {"x": escala, "y": escala}
            if pos is not None:
                clip["transform"] = {"x": pos[0], "y": pos[1]}
        return g

    def trilha(self, tipo, modelo_trilha):
        t = copy.deepcopy(modelo_trilha) if modelo_trilha else {"attribute": 0, "flag": 0, "is_default_name": True,
                                                                  "name": "", "type": tipo}
        t["id"] = _id()
        t["segments"] = []
        t["type"] = tipo
        self.d["tracks"].append(t)
        return t

    def em_faixas(self, tipo, modelo_trilha, segmentos):
        """Põe os trechos em trilhas; o que acontece ao mesmo tempo vai pra trilha de cima."""
        faixas = []
        for g in sorted(segmentos, key=lambda g: g["target_timerange"]["start"]):
            ini = g["target_timerange"]["start"]
            alvo = next((f for f in faixas if f[1] <= ini), None)
            if alvo is None:
                alvo = [self.trilha(tipo, modelo_trilha), 0]
                faixas.append(alvo)
            alvo[0]["segments"].append(g)
            alvo[1] = ini + g["target_timerange"]["duration"]

    # ---------- materiais ----------
    def video(self, caminho, info, foto=False):
        t, g, k, mat = self.modelos["video"]
        crop = {"upper_left_x": 0.0, "upper_left_y": 0.0, "upper_right_x": 1.0, "upper_right_y": 0.0,
                "lower_left_x": 0.0, "lower_left_y": 1.0, "lower_right_x": 1.0, "lower_right_y": 1.0}
        return self._novo_material("videos", mat, path=caminho, material_name=os.path.basename(caminho),
                                   type="photo" if foto else "video",
                                   duration=FOTO_US if foto else _us(info.get("duracao", 0)),
                                   width=int(info.get("largura", W)), height=int(info.get("altura", H)),
                                   crop=crop, crop_scale=1.0, has_audio=bool(info.get("tem_audio")) and not foto,
                                   local_material_id=str(uuid.uuid4()), media_path="", reverse_path="",
                                   intensifies_path="", reverse_intensifies_path="", intensifies_audio_path="")

    def audio(self, caminho, info, nome=None):
        t, g, k, mat = self.modelos["audio"]
        return self._novo_material("audios", mat, path=caminho, name=nome or os.path.basename(caminho),
                                   duration=_us(info.get("duracao", 0)), local_material_id=str(uuid.uuid4()),
                                   music_id=str(uuid.uuid4()), wave_points=[])

    def texto(self, qual, conteudo):
        t, g, k, mat = self.modelos[qual]
        try:
            c = json.loads(mat.get("content") or "{}")
        except Exception:
            c = {}
        estilo = copy.deepcopy((c.get("styles") or [{}])[0])
        estilo["range"] = [0, len(conteudo.encode("utf-16-le")) // 2]
        c = {**c, "text": conteudo, "styles": [estilo]}
        campos = {"content": json.dumps(c, ensure_ascii=False), "group_id": "", "recognize_text": "",
                  "base_content": ""}
        if isinstance(mat.get("words"), dict):
            campos["words"] = {"end_time": [], "start_time": [], "text": []}
        if "current_words" in mat:
            campos["current_words"] = {"end_time": [], "start_time": [], "text": []}
        return self._novo_material("texts", mat, **campos)


def _encaixe(arquivo, ajustar, zoom=1.0, foco=None):
    """Escala e posição do CapCut (escala 1 = cabe na tela; posição em meia tela, y pra cima)."""
    inf = (arquivo or {}).get("info") or {}
    sw, sh = float(inf.get("largura") or W), float(inf.get("altura") or H)
    x, y, w, h = P.retangulo_arquivo(arquivo, ajustar, P.quadro_de(arquivo, ajustar))
    if zoom > 1.001:
        fx, fy = foco or ((1 - 1 / zoom) / 2, (1 - 1 / zoom) * 0.42)
        x, y, w, h = (x - fx) * zoom, (y - fy) * zoom, w * zoom, h * zoom
    cabe = sw * min(W / sw, H / sh) / W
    cx, cy = x + w / 2, y + h / 2
    return round(w / cabe, 4), (round((cx - 0.5) * 2, 4), round(-(cy - 0.5) * 2, 4))


def exportar(pasta, nome=None, destino=None, log=print):
    """Cria o rascunho. Devolve {"pasta": ..., "no_capcut": bool, "avisos": [...]}."""
    proj = P.carregar(pasta)
    plano = PL.montar_plano(proj)
    if not plano["segmentos"]:
        raise RuntimeError("nada pra levar: todos os trechos foram cortados")
    base = destino or pasta_capcut()
    if not base:
        raise RuntimeError("não achei a pasta de projetos do CapCut neste computador. Abra o CapCut uma vez "
                           "ou diga onde ela fica com SEU_EDITOR_CAPCUT")
    achado = achar_modelo(base)
    if not achado:
        raise RuntimeError("não achei nenhum projeto do CapCut que dê pra usar de molde. Abra o CapCut, faça "
                           "um projeto qualquer com um vídeo e uma legenda, feche e rode de novo")
    pasta_modelo, modelo = achado
    M = _Montador(modelo)
    avisos = []
    if "legenda" not in M.modelos:
        avisos.append("o projeto usado de molde não tem texto, então a legenda e os textos ficaram de fora")
    if not M.modelos.get("audio"):
        avisos.append("o projeto usado de molde não tem som solto, então sons e trilha ficaram de fora")

    arqs = proj.get("arquivos") or []
    ajustar = proj.get("formato", {}).get("enquadramento") == "ajustar"
    t_modelo_video = M.modelos["video"][0]
    principal = M.trilha("video", t_modelo_video)
    _, g_video, _, _ = M.modelos["video"]
    mats = {}
    for s in plano["segmentos"]:
        a = arqs[int(s.get("arq", 0))]
        if a.get("tipo") == "audio":
            avisos.append(f"narração em áudio ({a['nome']}) ficou de fora: coloque no CapCut à mão")
            continue
        if a["arquivo"] not in mats:
            mats[a["arquivo"]] = M.video(a["arquivo"], a.get("info") or {}, foto=a.get("tipo") == "imagem")
        vel = float(s.get("vel", 1.0))
        fonte_dur = s["fim"] - s["ini"]
        escala, pos = _encaixe(a, ajustar, float(s.get("zoom", 1.0)), s.get("foco"))
        inicio = _us(s["out"])
        if principal["segments"]:   # emenda certinha, sem sobra nem buraco de arredondamento
            ant = principal["segments"][-1]["target_timerange"]
            if abs(inicio - (ant["start"] + ant["duration"])) < 5000:
                inicio = ant["start"] + ant["duration"]
        principal["segments"].append(M._novo_segmento(
            g_video, mats[a["arquivo"]], inicio, _us(fonte_dur / vel),
            fonte_ini=0 if a.get("tipo") == "imagem" else _us(s["ini"] - a["ini"]), fonte_dur=_us(fonte_dur),
            vel=vel, volume=1.0, escala=escala, pos=pos, canvas_desfocado=ajustar))
    total = _us(plano["duracao_saida"])

    # insertos de foto e vídeo, numa trilha por cima
    insertos = [c for c in plano.get("camadas", []) if c.get("tipo") in ("imagem", "video") and c.get("arquivo")]
    if insertos:
        segs_ins = []
        for c in insertos:
            caminho = c["arquivo"] if os.path.isabs(c["arquivo"]) else os.path.join(pasta, "insertos", c["arquivo"])
            if not os.path.exists(caminho):
                avisos.append(f"inserto {c['arquivo']} não encontrado")
                continue
            info = P.sondar(caminho)
            foto = c["tipo"] == "imagem"
            mat = M.video(caminho, info, foto=foto)
            dur = _us(c["fim_out"] - c["ini_out"])
            falso = {"info": info}
            if c.get("modo", "tela") == "tela":
                escala, pos = _encaixe(falso, False)
            else:
                cabe = min(W / info["largura"], H / info["altura"]) * info["largura"] / W
                escala = round(float(c.get("tamanho", 0.7)) / cabe, 4)
                pos = (round((float(c.get("x", 0.5)) - 0.5) * 2, 4), round(-(float(c.get("y", 0.4)) - 0.5) * 2, 4))
            inicio = 0 if foto else _us(float(c.get("inicio_clip") or 0))
            segs_ins.append(M._novo_segmento(
                g_video, mat, _us(c["ini_out"]), dur, fonte_ini=inicio, fonte_dur=dur,
                volume=float(c.get("volume", 0.0)), escala=escala, pos=pos))
        M.em_faixas("video", t_modelo_video, segs_ins)

    # legenda e textos: cada um num texto editável, com o estilo que ela já usa no CapCut
    if "legenda" in M.modelos:
        t_leg, g_leg, _, _ = M.modelos["legenda"]
        segs_leg = []
        for b in plano.get("blocos", []):
            frase = " ".join(w["t"] for w in b.get("palavras", []) if w.get("t")).strip()
            if not frase:
                continue
            mat = M.texto("legenda", frase)
            segs_leg.append(M._novo_segmento(g_leg, mat, _us(b["ini_out"]), _us(b["fim_out"] - b["ini_out"])))
        M.em_faixas("text", t_leg, segs_leg)
        textos = []
        for c in plano.get("camadas", []):
            if c.get("tipo") in ("impacto", "texto"):
                textos.append((c.get("texto", ""), c["ini_out"], c["fim_out"], c.get("x", 0.5), c.get("y", 0.3)))
            elif c.get("tipo") == "cascata":
                linhas = c.get("linhas") or []
                textos.append(("\n".join(ln.get("texto", "") for ln in linhas), c["ini_out"], c["fim_out"],
                               c.get("x", 0.5), c.get("y", 0.3)))
        if plano.get("gancho") and plano["gancho"].get("texto"):
            gch = plano["gancho"]
            textos.append((gch["texto"], gch["ini_out"], gch["fim_out"], 0.5, gch.get("posicao", 0.2)))
        if textos:
            t_tit, g_tit, _, _ = M.modelos["titulo"]
            segs_tit = []
            for tx, ini, fim, x, y in textos:
                if not tx.strip():
                    continue
                mat = M.texto("titulo", tx.strip())
                segs_tit.append(M._novo_segmento(
                    g_tit, mat, _us(ini), _us(fim - ini),
                    pos=(round((float(x) - 0.5) * 2, 4), round(-(float(y) - 0.5) * 2, 4))))
            M.em_faixas("text", t_tit, segs_tit)

    # sons e trilha: copiados pra pasta do projeto, pra não sumirem quando o plugin atualizar
    if M.modelos.get("audio"):
        from .estilos import arquivo_do_som
        t_aud, g_aud, _, _ = M.modelos["audio"]
        guardar = os.path.join(pasta, "capcut-midia")
        sons = []
        for ev in plano.get("sons", []):
            arq = arquivo_do_som(ev["som"], P.dados_dir(), pasta)
            if arq:
                os.makedirs(guardar, exist_ok=True)
                copia = os.path.join(guardar, os.path.basename(arq))
                if not os.path.exists(copia):
                    shutil.copy(arq, copia)
                sons.append((copia, ev))
        segs_sons = []
        for copia, ev in sons:
            info = P.sondar(copia)
            dur = min(_us(info["duracao"]), total - _us(ev["ini_out"]))
            if dur <= 0:
                continue
            mat = M.audio(copia, info, ev["som"])
            segs_sons.append(M._novo_segmento(g_aud, mat, _us(ev["ini_out"]), dur, fonte_ini=0, fonte_dur=dur,
                                              volume=float(ev.get("volume", 0.3))))
        M.em_faixas("audio", t_aud, segs_sons)
        tr = plano.get("trilha")
        caminho_tr = tr and os.path.join(pasta, "insertos", tr["arquivo"])
        if caminho_tr and os.path.exists(caminho_tr):
            info = P.sondar(caminho_tr)
            trilha_mus = M.trilha("audio", t_aud)
            mat = M.audio(caminho_tr, info)
            inicio, fim_tr = 0, _us(info["duracao"])
            while inicio < total and fim_tr > 0:   # trilha curta se repete até o fim
                dur = min(fim_tr, total - inicio)
                trilha_mus["segments"].append(M._novo_segmento(
                    g_aud, mat, inicio, dur, fonte_ini=0, fonte_dur=dur, volume=float(tr.get("volume", 0.15))))
                inicio += dur

    d = M.d
    novo = _id()
    agora = int(time.time())
    d.update(id=novo, duration=total, fps=float(min(60, max(24, round(float(proj.get("info", {}).get("fps", 30)))))),
             create_time=agora, update_time=agora)
    d.setdefault("canvas_config", {}).update(width=W, height=H, ratio="original")

    nome = (nome or proj.get("nome") or "seu editor").strip()[:60]
    nome_pasta = f"{nome} (seu editor)"
    k = 2
    while os.path.exists(os.path.join(base, nome_pasta)):
        nome_pasta = f"{nome} (seu editor {k})"
        k += 1
    destino_pasta = os.path.join(base, nome_pasta)
    os.makedirs(destino_pasta)
    for arq in os.listdir(pasta_modelo):
        origem = os.path.join(pasta_modelo, arq)
        if os.path.isfile(origem) and arq not in NAO_COPIAR and not arq.endswith((".tmp", ".bak")) \
                and os.path.getsize(origem) < 2_000_000:
            shutil.copy(origem, os.path.join(destino_pasta, arq))
    with open(os.path.join(destino_pasta, "draft_info.json"), "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    open(os.path.join(destino_pasta, ".seu-editor"), "w").close()   # nunca vira molde de outro

    meta = _ler(os.path.join(pasta_modelo, "draft_meta_info.json")) or {}
    agora_us = int(time.time() * US)
    meta.update(draft_id=novo, draft_name=nome_pasta, draft_fold_path=destino_pasta, draft_root_path=base,
                tm_draft_create=agora_us, tm_draft_modified=agora_us, tm_duration=total, draft_cover="",
                draft_timeline_materials_size_=0)
    if isinstance(meta.get("draft_materials"), list):
        for item in meta["draft_materials"]:
            if isinstance(item, dict) and isinstance(item.get("value"), list):
                item["value"] = []
    with open(os.path.join(destino_pasta, "draft_meta_info.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False)

    # a lista de projetos da tela inicial do CapCut
    raiz = os.path.join(base, "root_meta_info.json")
    lista = _ler(raiz)
    if lista and isinstance(lista.get("all_draft_store"), list) and lista["all_draft_store"]:
        shutil.copy(raiz, raiz + ".seu-editor-bak")
        item = copy.deepcopy(next((x for x in lista["all_draft_store"]
                                   if x.get("draft_fold_path", "").rstrip("/\\") == pasta_modelo.rstrip("/\\")),
                                  lista["all_draft_store"][0]))
        item.update(draft_id=novo, draft_name=nome_pasta, draft_fold_path=destino_pasta, draft_root_path=base,
                    draft_json_file=os.path.join(destino_pasta, "draft_info.json"), draft_cover="",
                    tm_draft_create=agora_us, tm_draft_modified=agora_us, tm_duration=total)
        lista["all_draft_store"].insert(0, item)
        with open(raiz, "w", encoding="utf-8") as f:
            json.dump(lista, f, ensure_ascii=False)

    aberto = capcut_aberto()
    if aberto:
        avisos.append("o CapCut está aberto: feche e abra de novo pra ele mostrar o projeto novo")
    avisos.append("cor/LUT, palavra destacada com outra fonte e pessoa recortada na frente de camada não vão pro CapCut")
    log(f"rascunho do CapCut criado em {destino_pasta} (molde: {os.path.basename(pasta_modelo)})")
    return {"pasta": destino_pasta, "nome": nome_pasta, "molde": os.path.basename(pasta_modelo),
            "capcut_aberto": aberto, "avisos": avisos}


def capcut_aberto():
    try:
        if platform.system() == "Darwin":
            return subprocess.run(["pgrep", "-x", "CapCut"], capture_output=True).returncode == 0
        if platform.system() == "Windows":
            r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq CapCut.exe"], capture_output=True, text=True)
            return "CapCut.exe" in r.stdout
    except Exception:
        pass
    return False


def abrir_capcut():
    try:
        if platform.system() == "Darwin":
            subprocess.Popen(["open", "-a", "CapCut"])
            return True
    except Exception:
        pass
    return False
