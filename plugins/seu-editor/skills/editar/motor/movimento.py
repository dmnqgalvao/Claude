"""Movimento na imagem, pra não deixar a mão aparecer na ponta de um take de selfie.

O áudio não vê a mão indo apertar o botão pra parar a gravação (nem saindo da frente da
lente no começo). Aqui a prévia é lida em tamanho mínimo (36x64, cinza, 20 quadros por
segundo) e cada quadro é comparado com o anterior: quanto a imagem mudou na metade de
baixo (onde entra a mão) e na imagem toda (lente tampada, celular balançando).

Guardado em _previa/movimento.json; o caminho fica em proj["movimento_arquivo"].
"""

import json
import os
import subprocess

FPS = 20
L, A = 36, 64
_cache = {}


def calcular(pasta, proj):
    import numpy as np
    from . import projeto as P
    midia = P.midia_previa(proj)
    bruto = subprocess.run(["ffmpeg", "-v", "error", "-i", midia, "-an", "-vf",
                            f"fps={FPS},scale={L}:{A},format=gray", "-f", "rawvideo", "-"],
                           capture_output=True).stdout
    q = np.frombuffer(bruto, np.uint8).reshape(-1, A, L).astype(np.float32)
    if len(q) < 2:
        return None
    dif = np.abs(np.diff(q, axis=0))
    baixo = dif[:, A // 2:, :].mean(axis=(1, 2))
    todo = dif.mean(axis=(1, 2))
    destino = os.path.join(pasta, "_previa", "movimento.json")
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with open(destino, "w") as f:
        # valor k = mudança entre o quadro k e o k+1 (instante (k + 1) / FPS)
        json.dump({"passo": 1 / FPS, "baixo": np.round(baixo, 2).tolist(), "todo": np.round(todo, 2).tolist()}, f)
    proj["movimento_arquivo"] = destino
    return destino


def carregar(proj):
    arq = proj.get("movimento_arquivo")
    if not arq or not os.path.exists(arq):
        return None
    m = os.path.getmtime(arq)
    if arq not in _cache or _cache[arq][0] != m:
        with open(arq) as f:
            _cache[arq] = (m, json.load(f))
    return _cache[arq][1]


def _forca(mv, k):
    return max(mv["baixo"][k], mv["todo"][k] * 1.5)


def _limiar(mv, t0, t1):
    """Mexida grande: 4 vezes o normal daquele take (a pessoa falando mexe um pouco), no mínimo 6."""
    passo = mv["passo"]
    trecho = sorted(_forca(mv, k) for k in range(max(0, int(t0 / passo)), min(len(mv["baixo"]), int(t1 / passo))))
    normal = trecho[len(trecho) // 2] if trecho else 1.0
    return max(6.0, 4 * normal)


def primeira_mexida(mv, t0, t1, ref):
    """Primeiro instante entre t0 e t1 com mexida grande (a mão indo parar a gravação). ref: o take."""
    if not mv:
        return None
    passo, lim = mv["passo"], _limiar(mv, *ref)
    for k in range(max(0, int(t0 / passo)), min(len(mv["baixo"]), int(t1 / passo) + 1)):
        if _forca(mv, k) >= lim:
            return k * passo
    return None


def ultima_mexida(mv, t0, t1, ref):
    """Fim da última mexida grande entre t0 e t1 (a mão saindo da frente da lente)."""
    if not mv:
        return None
    passo, lim = mv["passo"], _limiar(mv, *ref)
    for k in range(min(len(mv["baixo"]) - 1, int(t1 / passo)), max(0, int(t0 / passo)) - 1, -1):
        if _forca(mv, k) >= lim:
            return (k + 2) * passo
    return None
