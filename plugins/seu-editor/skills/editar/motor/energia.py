"""Energia do áudio (volume em dB a cada 10 ms) pra acertar as emendas pela onda.

Guardada em _previa/energia.json na pasta do projeto; o caminho fica em
proj["energia_arquivo"] pra o plano achar sem saber a pasta.
"""

import json
import os
import subprocess

PASSO = 0.01        # 10 ms por valor
_cache = {}


def calcular(pasta, proj):
    from . import projeto as P
    midia = P.midia_previa(proj)
    destino = os.path.join(pasta, "_previa", "energia.json")
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    import numpy as np
    bruto = subprocess.run(["ffmpeg", "-v", "error", "-i", midia, "-vn", "-af", "highpass=f=120", "-ac", "1", "-ar", "16000",
                            "-f", "s16le", "-"], capture_output=True).stdout
    x = np.frombuffer(bruto, np.int16).astype(np.float32) / 32768.0
    n = int(16000 * PASSO)
    k = len(x) // n
    rms = np.sqrt((x[:k * n].reshape(k, n) ** 2).mean(axis=1) + 1e-10)
    db = np.round(20 * np.log10(rms + 1e-9)).astype(int).tolist()
    piso = float(np.percentile(db, 10)) if db else -60.0
    with open(destino, "w") as f:
        json.dump({"passo": PASSO, "db": db, "piso": piso, "midia": midia}, f)
    proj["energia_arquivo"] = destino
    return destino


def carregar(proj):
    arq = proj.get("energia_arquivo")
    if not arq or not os.path.exists(arq):
        return None
    m = os.path.getmtime(arq)
    if arq not in _cache or _cache[arq][0] != m:
        with open(arq) as f:
            e = json.load(f)
        # volume típico da fala (mediana do que está bem acima do silêncio)
        altos = sorted(v for v in e["db"] if v >= e["piso"] + 20)
        e["fala"] = altos[len(altos) // 2] if altos else e["piso"] + 30
        _cache[arq] = (m, e)
    return _cache[arq][1]


def limiar_voz(e):
    """Acima disso é voz: 12 dB abaixo do volume típico da fala (fala ~ -19 dB -> -31 dB)."""
    return max(e["piso"] + 10, e["fala"] - 12)


def voz(e, t0, t1, acima=12.0):
    """Primeiro e último instante com voz entre t0 e t1 (None se não tiver)."""
    if not e:
        return None
    db, passo, limiar = e["db"], e["passo"], e["piso"] + acima
    i0, i1 = max(0, int(t0 / passo)), min(len(db), int(t1 / passo) + 1)
    com = [i for i in range(i0, i1) if db[i] >= limiar]
    if not com:
        return None
    return com[0] * passo, (com[-1] + 1) * passo


def media(e, t0, t1):
    if not e:
        return None
    db, passo = e["db"], e["passo"]
    trecho = db[max(0, int(t0 / passo)):int(t1 / passo) + 1]
    return sum(trecho) / len(trecho) if trecho else None


def db_em(e, t):
    i = int(t / e["passo"])
    return e["db"][i] if e and 0 <= i < len(e["db"]) else None


def eh_voz(e, t, acima=None):
    v = db_em(e, t)
    return v is not None and v >= limiar_voz(e)


def vale(e, t0, t1):
    """Instante de menor volume entre t0 e t1 (melhor lugar pra emendar)."""
    db, passo = e["db"], e["passo"]
    i0, i1 = max(0, int(t0 / passo)), min(len(db) - 1, int(t1 / passo))
    if i1 <= i0:
        return t0
    i = min(range(i0, i1 + 1), key=lambda k: db[k])
    return i * passo + passo / 2


def fim_da_voz(e, t, ate, acima=12.0, silencio=0.04):
    """Se ainda tem voz em t, anda até ela parar (40 ms seguidos abaixo do limiar), no
    máximo até `ate`. Devolve o instante em que a voz acabou."""
    db, passo, limiar = e["db"], e["passo"], limiar_voz(e)
    i, fim = int(t / passo), min(len(db), int(ate / passo))
    quietos = 0
    while i < fim:
        quietos = quietos + 1 if db[i] < limiar else 0
        if quietos * passo >= silencio:
            return (i - quietos + 1) * passo
        i += 1
    return ate


def _forte(e):
    """Voz de verdade: perto do volume da fala (fala típica - 18 dB, ~pico - 24 dB)."""
    return max(e["piso"] + 8, e["fala"] - 18)


def _fraco(e):
    """Começo ou fim de consoante (s, f, ch): bem baixo, mas ainda acima do silêncio."""
    return max(e["piso"] + 6, e["fala"] - 30)


def inicio_da_voz(e, t0, t1, ilha=0.06, recuo=0.12):
    """Primeiro instante de voz entre t0 e t1: a primeira ilha de 60 ms acima do nível
    da voz, recuando pela consoante fraca colada nela (até 120 ms). Barulho de mão no
    celular e respiração antes da fala ficam de fora. None se não tiver voz."""
    if not e:
        return None
    db, passo, forte, fraco = e["db"], e["passo"], _forte(e), _fraco(e)
    n = max(1, int(round(ilha / passo)))
    i0, i1 = max(0, int(t0 / passo)), min(len(db), int(t1 / passo) + 1)
    for i in range(i0, i1):
        if db[i] >= forte and sum(1 for k in range(i, min(len(db), i + n)) if db[k] >= forte) >= n - 1:
            j, lim = i, max(i0, i - int(recuo / passo))
            while j - 1 >= lim and db[j - 1] >= fraco:
                j -= 1
            return j * passo
    return None


def fim_da_voz_forte(e, t0, t1, ilha=0.06, avanco=0.15):
    """Último instante de voz entre t0 e t1 (o espelho de inicio_da_voz)."""
    if not e:
        return None
    db, passo, forte, fraco = e["db"], e["passo"], _forte(e), _fraco(e)
    n = max(1, int(round(ilha / passo)))
    i0, i1 = max(0, int(t0 / passo)), min(len(db) - 1, int(t1 / passo))
    for i in range(i1, i0 - 1, -1):
        if db[i] >= forte and sum(1 for k in range(max(0, i - n + 1), i + 1) if db[k] >= forte) >= n - 1:
            j, lim = i, min(i1, i + int(avanco / passo))
            while j + 1 <= lim and db[j + 1] >= fraco:
                j += 1
            return (j + 1) * passo
    return None
