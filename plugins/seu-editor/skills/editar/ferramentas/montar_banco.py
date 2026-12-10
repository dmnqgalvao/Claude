"""Monta o banco de teste do Seu Editor a partir dos projetos do CapCut deste computador.

Pra cada projeto editado à mão (os mais recentes, com os brutos ainda no disco), guarda:
- a linha do tempo (onde cada trecho de cada bruto entrou, velocidade, zoom, textos);
- uma cópia leve de cada bruto (480 px, com som), pra ferramenta editar e comparar.

Tudo vai pra uma pasta e um .zip na Mesa. Roda com o python3 do sistema e o ffmpeg.

  python3 montar_banco.py            os 10 projetos mais recentes
  python3 montar_banco.py --n 15     outra quantidade
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

CASA = os.path.expanduser("~")
BASE = os.environ.get("SEU_EDITOR_CAPCUT") or os.path.join(
    CASA, "Movies", "CapCut", "User Data", "Projects", "com.lveditor.draft")
US = 1_000_000


def ler(caminho):
    try:
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def slug(t):
    t = re.sub(r"[^\w\- ]", "", t, flags=re.UNICODE).strip().replace(" ", "-")
    return t[:50] or "projeto"


def linha_do_tempo(d):
    idx = {x["id"]: (k, x) for k, v in (d.get("materials") or {}).items() if isinstance(v, list)
           for x in v if isinstance(x, dict) and "id" in x}
    trilhas = []
    for t in d.get("tracks", []):
        segs = []
        for g in t.get("segments", []):
            k, mat = idx.get(g.get("material_id"), (None, {}))
            tr, sr = g.get("target_timerange") or {}, g.get("source_timerange") or {}
            c = g.get("clip") or {}
            item = {"alvo_ini": tr.get("start", 0) / US, "alvo_dur": tr.get("duration", 0) / US,
                    "src_ini": sr.get("start", 0) / US if sr else None,
                    "src_dur": sr.get("duration", 0) / US if sr else None,
                    "vel": g.get("speed", 1), "volume": g.get("volume", 1),
                    "escala": (c.get("scale") or {}).get("x"), "pos": c.get("transform")}
            if k == "videos":
                item.update(arquivo=mat.get("path"), tipo=mat.get("type"))
            elif k == "audios":
                item.update(arquivo=mat.get("path"), nome=mat.get("name"))
            elif k == "texts":
                try:
                    item["texto"] = json.loads(mat.get("content") or "{}").get("text")
                except Exception:
                    item["texto"] = None
            else:
                item["material"] = k
            segs.append(item)
        trilhas.append({"tipo": t.get("type"), "segmentos": segs})
    return {"duracao": d.get("duration", 0) / US, "fps": d.get("fps"),
            "tela": [d.get("canvas_config", {}).get("width"), d.get("canvas_config", {}).get("height")],
            "trilhas": trilhas}


def escolher(n, incluir_gerados=False):
    projetos = []
    for nome in os.listdir(BASE):
        pasta = os.path.join(BASE, nome)
        arq = os.path.join(pasta, "draft_info.json")
        if os.path.isfile(arq) and (incluir_gerados or not os.path.exists(os.path.join(pasta, ".seu-editor"))):
            projetos.append((os.path.getmtime(arq), nome, pasta))
    escolhidos, vistos, pulados = [], set(), []
    for _, nome, pasta in sorted(projetos, reverse=True):
        d = ler(os.path.join(pasta, "draft_info.json"))
        if not d:
            pulados.append((nome, "não deu pra ler (versão nova do CapCut guarda embaralhado)"))
            continue
        tl = linha_do_tempo(d)
        principal = next((t for t in tl["trilhas"] if t["tipo"] == "video"), None)
        brutos = [s["arquivo"] for s in (principal or {}).get("segmentos", []) if s.get("tipo") == "video" and s.get("arquivo")]
        if len(brutos) < 3 or tl["duracao"] < 10:
            continue
        faltam = sorted({b for b in brutos if not os.path.exists(b)})
        if faltam:
            pulados.append((nome, f"brutos fora do disco ({os.path.basename(faltam[0])}...)"))
            continue
        chave = frozenset(brutos)
        if chave in vistos:
            continue   # outra versão do mesmo vídeo
        vistos.add(chave)
        escolhidos.append((nome, pasta, d, tl))
        if len(escolhidos) >= n:
            break
    return escolhidos, pulados


def copia_leve(origem, destino):
    escala = "scale='if(gt(iw,ih),480,-2)':'if(gt(iw,ih),-2,480)'"
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-hwaccel", "auto", "-i", origem, "-vf", escala,
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "30", "-c:a", "aac", "-b:a", "64k",
                        "-ac", "1", "-movflags", "+faststart", destino], capture_output=True, text=True)
    if r.returncode != 0:   # sem aceleração de vídeo
        r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", origem, "-vf", escala, "-c:v", "libx264",
                            "-preset", "veryfast", "-crf", "30", "-c:a", "aac", "-b:a", "64k", "-ac", "1", destino],
                           capture_output=True, text=True)
    return r.returncode == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--saida", default=os.path.join(CASA, "Desktop", "banco-seu-editor"))
    ap.add_argument("--incluir-gerados", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()
    if not shutil.which("ffmpeg"):
        sys.exit("precisa do ffmpeg (brew install ffmpeg)")
    if not os.path.isdir(BASE):
        sys.exit(f"não achei os projetos do CapCut em {BASE}")
    escolhidos, pulados = escolher(a.n, a.incluir_gerados)
    if not escolhidos:
        sys.exit("nenhum projeto com os brutos ainda no disco")
    os.makedirs(a.saida, exist_ok=True)
    resumo = []
    for k, (nome, pasta, d, tl) in enumerate(escolhidos, 1):
        destino = os.path.join(a.saida, f"{k:02d}-{slug(nome)}")
        os.makedirs(os.path.join(destino, "brutos"), exist_ok=True)
        nomes, usados = {}, set()
        for b in dict.fromkeys(s["arquivo"] for s in tl["trilhas"][0]["segmentos"] if s.get("arquivo")):
            if not os.path.exists(b):
                continue
            base = os.path.splitext(os.path.basename(b))[0]
            novo = base + ".mp4"
            while novo in usados:
                novo = base + f"-{len(usados)}.mp4"
            usados.add(novo)
            nomes[b] = novo
        print(f"[{k}/{len(escolhidos)}] {nome}: {len(nomes)} brutos", file=sys.stderr)
        for b, novo in nomes.items():
            saida = os.path.join(destino, "brutos", novo)
            if not os.path.exists(saida) and not copia_leve(b, saida):
                print(f"   não consegui copiar {os.path.basename(b)}", file=sys.stderr)
        for t in tl["trilhas"]:
            for s in t["segmentos"]:
                if s.get("arquivo") in nomes:
                    s["bruto"] = nomes[s["arquivo"]]
        with open(os.path.join(destino, "linha-do-tempo.json"), "w", encoding="utf-8") as f:
            json.dump({"projeto": nome, **tl}, f, ensure_ascii=False, indent=1)
        shutil.copy(os.path.join(pasta, "draft_info.json"), os.path.join(destino, "draft_info.json"))
        resumo.append({"pasta": os.path.basename(destino), "projeto": nome, "brutos": len(nomes),
                       "duracao_final": round(tl["duracao"], 1)})
    with open(os.path.join(a.saida, "banco.json"), "w", encoding="utf-8") as f:
        json.dump({"projetos": resumo, "pulados": pulados}, f, ensure_ascii=False, indent=1)
    zip_path = a.saida.rstrip("/") + ".zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_STORED) as z:   # vídeo já é comprimido
        for raiz, _, arquivos in os.walk(a.saida):
            for arq in arquivos:
                c = os.path.join(raiz, arq)
                z.write(c, os.path.relpath(c, os.path.dirname(a.saida)))
    mb = os.path.getsize(zip_path) / 1048576
    print(f"\npronto: {len(resumo)} projetos, {mb:.0f} MB em {zip_path}")
    for r in resumo:
        print(f"  {r['pasta']}: {r['brutos']} brutos, final {r['duracao_final']} s")
    if pulados:
        print(f"{len(pulados)} projetos ficaram de fora (veja banco.json)")


if __name__ == "__main__":
    main()
