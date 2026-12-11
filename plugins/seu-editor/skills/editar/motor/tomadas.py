"""Tomadas: a mesma frase gravada mais de uma vez.

O detector de regravações deixa a última tomada e corta as outras. Medido nas edições da
Domi, isso acerta na maioria das vezes, mas em parte delas ela escolheu outra tomada pelo jeito
que soou (entonação, expressão), e isso o texto não mostra. Aqui as tentativas viram grupos
pra pessoa ouvir e trocar.

Grupo: a tomada que está no vídeo + as tentativas cortadas que dizem a mesma coisa.
Trocar: a escolhida volta e a outra sai com motivo "tomada" (origem "voce", que o detector
não desfaz). A troca pode ser desfeita escolhendo a outra de novo.
"""

import re

PEQUENAS = {
    "a", "o", "as", "os", "e", "é", "de", "da", "do", "das", "dos", "em", "no", "na", "nos", "nas",
    "um", "uma", "que", "se", "pra", "pro", "por", "com", "eu", "você", "ele", "ela", "isso",
    "esse", "essa", "tá", "ta", "não", "mas", "aí", "então", "né", "já",
}
QUEBRA = re.compile(r"[.!?…]$")
MOTIVOS = ("regravação", "tomada")


def _norm(t):
    return re.sub(r"[^\wÀ-ÿ]", "", (t or "").lower())


def _conteudo(ws):
    return [x for x in (_norm(p["t"]) for p in ws) if x and x not in PEQUENAS]


def _parecido(a, b):
    ca, cb = set(_conteudo(a)), set(_conteudo(b))
    if not ca or not cb or len(ca & cb) < 2:
        return 0.0
    return len(ca & cb) / min(len(ca), len(cb))


def _alternativas(palavras):
    """Trechos seguidos de palavras cortadas como regravação (ou trocadas pela pessoa)."""
    runs, atual = [], []
    for p in palavras:
        alt = p.get("cortada") and p.get("motivo") in MOTIVOS and p.get("t") != "[fala]"
        if alt and atual and p["ini"] - atual[-1]["fim"] > 1.5:
            runs.append(atual)
            atual = []
        if alt:
            atual.append(p)
        elif atual and not p.get("cortada"):
            runs.append(atual)
            atual = []
    if atual:
        runs.append(atual)
    # uma tentativa por frase: "bala de sopa. Essa marca, essa marca lançou" são duas
    frases = []
    for run in runs:
        f = []
        for p in run:
            f.append(p)
            if QUEBRA.search(p["t"].strip()):
                frases.append(f)
                f = []
        if f:
            frases.append(f)
    return [f for f in frases if len(f) >= 3]


def _tomada_que_ficou(palavras, run):
    """O trecho mantido que diz a mesma coisa: logo depois da tentativa (o normal) ou, depois
    de uma troca, logo antes."""
    return _procurar(palavras, run, depois=True) or _procurar(palavras, run, depois=False)


def _procurar(palavras, run, depois):
    n = len(run)
    if depois:
        k_run = palavras.index(run[-1])
        vivas = [p for p in palavras[k_run + 1:] if not p.get("cortada") and p.get("t") != "[fala]"][:200]
    else:
        k_run = palavras.index(run[0])
        vivas = [p for p in palavras[:k_run] if not p.get("cortada") and p.get("t") != "[fala]"][-200:]
    pos = {id(p): k for k, p in enumerate(palavras)}
    vivas = [(pos[id(p)], p) for p in vivas]
    # o começo de cada frase candidata, da mais perto pra mais longe
    inicios = range(len(vivas)) if depois else range(len(vivas) - 1, -1, -1)
    dur_run = run[-1]["fim"] - run[0]["ini"]
    melhor, nota = None, 0.0
    for a in inicios:
        k0, p0 = vivas[a]
        # só começo de frase: depois de ponto, de pausa ou de um trecho cortado
        if a and not (QUEBRA.search(vivas[a - 1][1]["t"].strip()) or k0 - vivas[a - 1][0] > 1
                      or p0["ini"] - vivas[a - 1][1]["fim"] > 0.9):
            continue
        if abs(p0["ini"] - run[-1]["fim"]) > 150 and abs(run[0]["ini"] - p0["fim"]) > 150:
            continue
        # a frase que começa aqui: até o ponto final (ou o tamanho da tentativa + 6)
        fim = a + 1
        while fim < len(vivas) and fim - a < n + 6 and not QUEBRA.search(vivas[fim - 1][1]["t"].strip()) \
                and vivas[fim][0] - vivas[fim - 1][0] <= 3 \
                and vivas[fim][1]["fim"] - p0["ini"] <= dur_run * 1.5 + 1.5:
            fim += 1
        janela = [p for _, p in vivas[a:fim]]
        s = _parecido(run, janela)
        # o começo tem que bater (é a mesma frase recomeçada, não uma frase do meio)
        if s > nota and _parecido(run[:4], janela[:6]) >= 0.5:
            melhor, nota = janela, s
        if nota >= 0.8:
            break
    return melhor if nota >= 0.5 else None


def grupos(palavras):
    """[{"id", "tomadas": [{"ini","fim","i_ini","i_fim","texto","no_video"}]}] em ordem de tempo."""
    out = []
    usados = {}
    for run in _alternativas(palavras):
        ficou = _tomada_que_ficou(palavras, run)
        if not ficou:
            continue
        chave = ficou[0]["i"]
        t_run = {"ini": run[0]["ini"], "fim": run[-1]["fim"], "i_ini": run[0]["i"], "i_fim": run[-1]["i"],
                 "texto": " ".join(p["t"] for p in run), "no_video": False}
        if chave in usados:
            usados[chave]["tomadas"].insert(-1, t_run)
            continue
        g = {"id": f"t{chave}", "tomadas": [t_run, {
            "ini": ficou[0]["ini"], "fim": ficou[-1]["fim"], "i_ini": ficou[0]["i"], "i_fim": ficou[-1]["i"],
            "texto": " ".join(p["t"] for p in ficou), "no_video": True}]}
        usados[chave] = g
        out.append(g)
    # tentativa que mora dentro da tomada de outro grupo (palavra repetida pelo reconhecimento)
    for g in out:
        g["tomadas"] = [t for t in g["tomadas"] if t["no_video"] or not any(
            h is not g and any(u["no_video"] and u["i_ini"] <= t["i_ini"] and t["i_fim"] <= u["i_fim"] for u in h["tomadas"])
            for h in out)]
    return [g for g in out if len(g["tomadas"]) > 1]


def escolher(palavras, grupo, k):
    """Põe a tomada k do grupo no vídeo e tira a que estava. Devolve quantas palavras mudaram."""
    alvo = grupo["tomadas"][k]
    atual = next(t for t in grupo["tomadas"] if t["no_video"])
    if alvo is atual:
        return 0
    por_i = {p["i"]: p for p in palavras}
    n = 0
    for i in range(atual["i_ini"], atual["i_fim"] + 1):
        p = por_i.get(i)
        if p and not p.get("cortada"):
            p.update(cortada=True, motivo="tomada", origem="voce")
            n += 1
    for i in range(alvo["i_ini"], alvo["i_fim"] + 1):
        p = por_i.get(i)
        if p and p.get("cortada") and p.get("motivo") in MOTIVOS:
            p.update(cortada=False, origem="voce")
            p.pop("motivo", None)
            p.pop("regra", None)
            n += 1
    return n
