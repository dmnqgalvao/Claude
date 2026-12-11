"""Transforma o projeto num plano de edição.

O plano diz quais trechos do vídeo original ficam (segmentos), onde cada
bloco de legenda aparece no vídeo editado e quando entram gancho e títulos.
A interface usa o plano pra prévia e o render usa o mesmo plano pra
exportar, então o que a pessoa vê é o que sai.
"""

import re

from . import estilos as E
from . import projeto as P

PONTUACAO_FINAL = re.compile(r"[.!?…]$")
PONTUACAO_PAUSA = re.compile(r"[,;:]$")


def limpar_texto(t, sem_pontuacao=True, caixa_alta=False):
    t = t.strip()
    if sem_pontuacao:
        # tira pontuação das pontas, mantém interrogação (muda o sentido da frase)
        t = re.sub(r"^[\"'“”‘’(\[«»\-–—]+", "", t)
        t = re.sub(r"[\"'“”‘’)\]«».,;:!…\-–—]+$", "", t)
    if caixa_alta:
        t = t.upper()
    return t


def cor_final(cor):
    """Curvas por canal + saturação + nitidez. Prévia (SVG) e exportação (FFmpeg) usam os mesmos números."""
    from . import cor as C
    cv = C.curvas(cor)
    identidade = [round(i / 16, 4) for i in range(17)]
    cv["nitidez"] = round(float((cor or {}).get("nitidez", 0) or 0), 3)
    from . import projeto as P
    lut = C.luts(P.dados_dir()).get((cor or {}).get("look") or "")
    cv["lut"] = ({"id": cor["look"], "arquivo": lut["arquivo"], "url": lut["url"],
                  "intensidade": max(0.0, min(1.0, float(cor.get("intensidade", 1.0))))} if lut else None)
    cv["neutra"] = (cv["r"] == identidade and cv["g"] == identidade and cv["b"] == identidade
                    and abs(cv["saturacao"] - 1) < 1e-3)
    return cv


def calcular_segmentos(proj):
    palavras = proj.get("palavras", [])
    aj = proj.get("ajustes", {})
    folga = float(aj.get("folga", 0.10))
    pausa_max = float(aj.get("pausa_max", 0.40))
    cortar_pausas = bool(aj.get("cortar_pausas", True))
    duracao = float(proj.get("info", {}).get("duracao", 0)) or (palavras[-1]["fim"] + 1 if palavras else 0)


    segs = []
    atual = None
    anterior = None
    corte_ini = None   # início da primeira palavra cortada depois da anterior
    corte_fim = None   # fim da última palavra cortada antes da atual

    def folga_depois(p):
        extra = 0.08 if PONTUACAO_FINAL.search(p["t"].strip()) else 0.0
        return folga + extra

    # pausa entre palavras pelo tempo do reconhecimento só a partir de 0,2 s; as menores
    # (respiro na vírgula) saem pela onda, que é mais precisa
    pausa_palavras = max(pausa_max, 0.20)
    rg = P.regua(aj, palavras)

    def pausa_que_fica(ant):
        if rg and PONTUACAO_FINAL.search(ant["t"].strip()):
            return max(pausa_palavras, rg["pausa_fim"])
        return pausa_palavras

    for p in palavras:
        if p.get("cortada") and p["fim"] - p["ini"] < 0.1 and p.get("origem") != "voce":
            continue   # palavra fantasma do reconhecimento (40 ms): não vira corte no meio da frase
        if p.get("cortada"):
            if anterior is not None and corte_ini is None:
                corte_ini = p["ini"]
            corte_fim = p["fim"]
            continue
        if atual is None:
            inicio = p["ini"] - folga
            if corte_fim is not None:
                inicio = max(inicio, corte_fim)
            atual = [max(0.0, min(inicio, p["ini"])), p["fim"]]
            anterior = p
            corte_ini = corte_fim = None
            continue

        pausa = p["ini"] - anterior["fim"]
        tem_corte = corte_ini is not None
        if tem_corte or (cortar_pausas and pausa > pausa_que_fica(anterior)):
            fim = anterior["fim"] + folga_depois(anterior)
            inicio = p["ini"] - folga
            if rg and not tem_corte:
                # ela encurta, nunca arranca a pausa inteira: sobra ar dos dois lados
                longa = pausa > 1.0
                fim = anterior["fim"] + (rg["sobra_longa"] * 0.6 if longa else rg["sobra_depois"])
                inicio = p["ini"] - (rg["sobra_longa"] * 0.4 if longa else rg["sobra_antes"])
            if tem_corte:
                fim = max(anterior["fim"], min(fim, corte_ini))
                inicio = min(p["ini"], max(inicio, corte_fim))
            else:
                # se a folga das duas pontas encostar, a pausa fica inteira
                meio = (anterior["fim"] + p["ini"]) / 2
                fim = min(fim, meio)
                inicio = max(inicio, meio)
            if inicio <= fim + 0.02:
                atual[1] = p["fim"]
            else:
                atual[1] = fim
                segs.append(atual)
                atual = [inicio, p["fim"]]
        else:
            atual[1] = p["fim"]
        anterior = p
        corte_ini = corte_fim = None

    if atual is not None:
        fim = anterior["fim"] + folga_depois(anterior)
        if corte_ini is not None:
            fim = min(fim, corte_ini)
        atual[1] = min(duracao, max(fim, anterior["fim"]))
        segs.append(atual)
    if not palavras and duracao:
        segs = [[0.0, duracao]]

    # cortes feitos direto na linha do tempo (tempo do vídeo original)
    for c in sorted(proj.get("cortes_tempo", []), key=lambda c: c["ini"]):
        novos = []
        for ini, fim in segs:
            if c["fim"] <= ini or c["ini"] >= fim:
                novos.append([ini, fim])
                continue
            if c["ini"] > ini:
                novos.append([ini, c["ini"]])
            if c["fim"] < fim:
                novos.append([c["fim"], fim])
        segs = novos

    segs = apertar_emendas(segs, palavras, proj)
    if cortar_pausas:
        segs = pausas_pela_onda(segs, proj, pausa_max, folga)
    if rg:
        segs = _juntar_curtos(segs, palavras, rg["trecho_min"], cortes_tempo=proj.get("cortes_tempo", []))
    # trechos que a pessoa esticou na linha do tempo ficam, mesmo que a régua tirasse
    manter = sorted((float(m["ini"]), float(m["fim"])) for m in proj.get("manter_tempo", []) if m["fim"] > m["ini"])
    if manter:
        juntos = []
        for a, b in sorted([tuple(x) for x in segs] + manter):
            if juntos and a <= juntos[-1][1] + 0.001:
                juntos[-1][1] = max(juntos[-1][1], b)
            else:
                juntos.append([a, b])
        segs = juntos
    segs = encaixar_arquivos(proj, segs)
    vel = max(0.5, min(2.0, float(aj.get("velocidade", 1.0))))
    saida = []
    acumulado = 0.0
    vivas = [p for p in palavras if not p.get("cortada")]
    arqs = proj.get("arquivos") or []
    for ini, fim in segs:
        if fim - ini < 0.04:
            continue
        arq = arquivo_de(proj, (ini + fim) / 2)
        # trecho sem nenhuma palavra num arquivo de fala (sobra de fala errada entre dois
        # cortes, tentativa que o reconhecimento não escreveu): sai
        modo = arqs[arq].get("modo") if arq < len(arqs) else "fala"
        if palavras and modo != "imagem" and not any(
                ini - 0.02 <= (p["ini"] + p["fim"]) / 2 <= fim + 0.02 for p in vivas):
            continue
        saida.append({"ini": round(ini, 3), "fim": round(fim, 3), "out": round(acumulado, 4), "vel": vel, "zoom": 1.0,
                      "arq": arq})
        acumulado += (fim - ini) / vel
    if (aj.get("zoom_cortes") or {}).get("ativo"):
        saida = dividir_longos(saida, palavras, proj=proj)
    zoom_nos_cortes(saida, aj.get("zoom_cortes") or {}, palavras)
    return saida


VOGAIS = re.compile(r"[aeiouáéíóúâêôãõàüy]+", re.I)


def silabas_por_segundo(proj):
    """Ritmo da fala no que fica no vídeo (sem as pausas cortadas), em sílabas por segundo."""
    aj = dict(proj.get("ajustes", {}), velocidade=1.0, zoom_cortes={})
    segs = calcular_segmentos({**proj, "ajustes": aj})
    tempo = sum(s["fim"] - s["ini"] for s in segs)
    sil = sum(len(VOGAIS.findall(p["t"])) for p in proj.get("palavras", []) if not p.get("cortada"))
    return sil / tempo if tempo > 1 else None


def velocidade_pela_fala(proj, teto, selfie=False):
    """Acelera menos quem já fala rápido. Selfie: a partir de 5,5 sílabas/s fica 1,0x (1,1x soou
    apressado). Nos outros tipos ela acelera até quem fala rápido, mas não passa de ~6,6
    sílabas/s e nunca desce de 1,1x (publi a 6 sílabas/s: 1,1x)."""
    r = silabas_por_segundo(proj)
    if not r:
        return teto, None
    alvo, piso = (5.5, 1.0) if selfie else (6.6, min(1.1, float(teto)))
    return round(max(piso, min(float(teto), alvo / r)), 2), round(r, 2)


def _esticada(p):
    """Palavra mais longa que o normal pro número de letras: tem silêncio grudado nela."""
    letras = len(re.sub(r"\W", "", p["t"]))
    return (p["fim"] - p["ini"]) > 0.08 * letras + 0.24


def _protegida(proj, a, b):
    """Silêncio [a, b] dentro de uma palavra de tamanho normal é fala baixinha ou arrastada,
    não pausa: fica. Dentro de palavra esticada além do normal, é respiro grudado e sai."""
    for p in proj.get("palavras", []):
        if p.get("cortada") or p["fim"] <= a + 0.02 or p["ini"] >= b - 0.02:
            continue
        if not _esticada(p):
            return True
    return False


def _silencio_cortavel(proj, a, b):
    """Quanto do silêncio [a, b] pode sair sem comer palavra. O reconhecimento cola o
    respiro no fim ou no começo da palavra vizinha ("pelotão,| menos"): o pedaço da palavra
    além do tamanho esperado pro número de letras é respiro e sai. Palavra inteira dentro
    do silêncio é fala baixinha e fica. Devolve (a, b) ajustado ou None."""
    for p in proj.get("palavras", []):
        if p.get("cortada") or p["fim"] <= a + 0.02 or p["ini"] >= b - 0.02:
            continue
        esperado = 0.075 * len(re.sub(r"\W", "", p["t"])) + 0.12
        pega_fim = b >= p["fim"] - 0.02 or a >= p["ini"] + esperado
        pega_ini = a <= p["ini"] + 0.02 or b <= p["fim"] - esperado
        if a <= p["ini"] + 0.02 and b >= p["fim"] - 0.02:
            return None                      # a palavra toda está "calada": fala baixinha
        if pega_fim and not (a <= p["ini"] + 0.02):
            a = max(a, min(p["fim"], p["ini"] + esperado))
        elif pega_ini:
            b = min(b, max(p["ini"], p["fim"] - esperado))
        elif not _esticada(p):
            return None                      # silêncio no meio de palavra normal: sílaba fraca
    return (a, b) if b > a else None


def _sem_palavra_inteira(proj, a, b):
    """Nenhuma palavra mantida cai inteira dentro de [a, b]."""
    return not any(not p.get("cortada") and p["ini"] >= a - 0.01 and p["fim"] <= b + 0.01
                   for p in proj.get("palavras", []))


def pausas_pela_onda(segs, proj, pausa_max, folga):
    """O reconhecimento estica palavras ("Que", "Mas", "e") por cima do silêncio que vem
    antes ou depois, e aí a pausa não aparece entre as palavras. Aqui o silêncio é medido
    na onda: todo trecho calado mais longo que a pausa máxima (mínimo 0,24 s, como ela corta)
    sai, deixando a folga de cada lado."""
    from . import energia as EN
    e = EN.carregar(proj)
    if not e or proj.get("ajustes", {}).get("pausas_onda") is False:
        return segs
    db, passo, lim, fraco = e["db"], e["passo"], EN.limiar_voz(e), EN._fraco(e)
    minimo = max(0.08, pausa_max) + 2 * folga
    rg = P.regua(proj.get("ajustes", {}), proj.get("palavras"))
    vivas = [p for p in proj.get("palavras", []) if not p.get("cortada")]
    out = []
    for ini, fim in segs:
        if rg:
            out += _pausas_regua(ini, fim, proj, e, rg, pausa_max, vivas)
            continue
        atual = ini
        i, i1 = int(ini / passo) + 1, int(fim / passo) - 1
        calado, picos = None, 0
        while i <= i1:
            if db[i] < lim:
                calado = i if calado is None else calado
                picos = 0
            elif calado is not None and picos < 3:
                picos += 1          # estalo ou respiração de até 30 ms não quebra o silêncio
            else:
                if calado is not None:
                    fim_cal = i - picos
                    if (fim_cal - calado) * passo >= minimo:
                        a0, b0 = calado * passo + folga, fim_cal * passo - folga
                        # silêncio de verdade (quase no chão, não é fala baixinha nem fim de
                        # sílaba fraca): sai mesmo com a palavra do reconhecimento por cima
                        trecho = db[calado:fim_cal]
                        quieto = sum(1 for v in trecho if v < fraco) >= 0.8 * len(trecho)
                        ab = (a0, b0) if quieto and _sem_palavra_inteira(proj, a0, b0) else \
                            _silencio_cortavel(proj, a0, b0)
                        if ab and ab[1] - ab[0] >= max(0.06, minimo - 2 * folga) and ab[0] - atual >= 0.12:
                            out.append([round(atual, 3), round(ab[0], 3)])
                            atual = ab[1]
                calado, picos = None, 0
            i += 1
        out.append([round(atual, 3), round(fim, 3)])
    return [s for s in out if s[1] - s[0] >= 0.12]


def _juntar_curtos(segs, palavras, minimo, pausa_maxima=0.3, cortes_tempo=()):
    """Pedaço menor que 0,8 s separado do vizinho só por uma pausa curta (sem nada cortado
    no meio) volta a ficar junto: ela quase nunca deixa trecho tão curto."""
    cortadas = [(p["ini"] + p["fim"]) / 2 for p in palavras if p.get("cortada")]
    cortadas += [(c["ini"] + c["fim"]) / 2 for c in cortes_tempo]
    out = [list(s) for s in segs]
    k = 0
    while k + 1 < len(out):
        a, b = out[k], out[k + 1]
        gap = b[0] - a[1]
        so_pausa = not any(a[1] - 0.02 <= c <= b[0] + 0.02 for c in cortadas)
        if so_pausa and 0 <= gap <= pausa_maxima and min(a[1] - a[0], b[1] - b[0]) < minimo - 0.01:
            out[k] = [a[0], b[1]]
            del out[k + 1]
            continue
        k += 1
    return out


def _pausas_regua(ini, fim, proj, e, rg, pausa_max, vivas):
    """Pausa medida na onda, com a régua dela: até 0,4 s (0,55 s em fim de frase) fica
    inteira; maior é encurtada deixando 0,14 s depois da fala e 0,09 s antes da próxima
    (pausa de mais de 1 s: ~0,35 s no total). Nenhum pedaço fica menor que 0,8 s: se
    ficaria, aquela pausa não é cortada."""
    from . import energia as EN
    db, passo, lim, fraco = e["db"], e["passo"], EN.limiar_voz(e), EN._fraco(e)
    cortes = []
    i, i1 = int(ini / passo) + 1, int(fim / passo) - 1
    calado, picos = None, 0
    while i <= i1:
        if db[i] < lim:
            calado = i if calado is None else calado
            picos = 0
        elif calado is not None and picos < 3:
            picos += 1
        else:
            if calado is not None:
                fim_cal = i - picos
                t0, t1 = calado * passo, fim_cal * passo
                antes = next((p for p in reversed(vivas) if p["ini"] < t0 + 0.05), None)
                fica = rg["pausa_fim"] if antes and PONTUACAO_FINAL.search(antes["t"].strip()) else pausa_max
                if t1 - t0 > fica:
                    longa = t1 - t0 > 1.0
                    a0 = t0 + (rg["sobra_longa"] * 0.6 if longa else rg["sobra_depois"])
                    b0 = t1 - (rg["sobra_longa"] * 0.4 if longa else rg["sobra_antes"])
                    trecho = db[calado:fim_cal]
                    quieto = sum(1 for v in trecho if v < fraco) >= 0.8 * len(trecho)
                    ab = (a0, b0) if quieto and _sem_palavra_inteira(proj, a0, b0) else _silencio_cortavel(proj, a0, b0)
                    if ab and ab[1] - ab[0] >= 0.06:
                        cortes.append([ab[0], ab[1]])
            calado, picos = None, 0
        i += 1
    # trecho mínimo: tira o corte que deixaria um pedaço curto demais
    while cortes:
        bordas = [ini] + [x for c in cortes for x in c] + [fim]
        pedacos = [(bordas[2 * k + 1] - bordas[2 * k], k) for k in range(len(cortes) + 1)]
        menor, k = min(pedacos)
        if menor >= rg["trecho_min"]:
            break
        vizinhos = [c for c in (k - 1, k) if 0 <= c < len(cortes)]
        cortes.pop(min(vizinhos, key=lambda c: cortes[c][1] - cortes[c][0]))
    out, atual = [], ini
    for a, b in cortes:
        out.append([round(atual, 3), round(a, 3)])
        atual = b
    out.append([round(atual, 3), round(fim, 3)])
    return [s for s in out if s[1] - s[0] >= 0.12]


def apertar_emendas(segs, palavras, proj):
    """Acerta cada trecho pela onda do áudio, não pelo tempo que o reconhecimento deu pras
    palavras (ele costuma marcar o fim cedo e a última letra cai fora):
    - começo: ~50 ms antes da voz; se a emenda cair em cima de voz (resto de outra tomada
      colado), vai pro ponto mais baixo da onda perto do início da palavra;
    - fim: se ainda tem voz no ponto de corte, estica até a voz acabar (até 0,3 s, sem
      entrar na próxima palavra); se sobra silêncio, termina ~80 ms depois da voz.
    Trecho que sobra com menos de 0,25 s sai (o "take de milésimos")."""
    if proj.get("ajustes", {}).get("apertar") is False:
        return segs
    from . import energia as EN
    e = EN.carregar(proj)
    if not e:
        return segs
    from . import movimento as MV
    mv = MV.carregar(proj)
    rg = P.regua(proj.get("ajustes", {}), palavras)
    antes_voz = rg["antes"] if rg else 0.05
    todas = sorted(palavras, key=lambda p: p["ini"])
    vivas = [p for p in todas if not p.get("cortada")]
    out = []
    for ini, fim in segs:
        ref = (ini, fim)
        on = fv = None
        dentro = [p for p in vivas if ini - 0.02 <= (p["ini"] + p["fim"]) / 2 <= fim + 0.02]
        if not dentro:
            out.append([ini, fim])
            continue
        prim, ult = dentro[0], dentro[-1]
        # começo
        # 30 ms antes da voz de verdade: o reconhecimento costuma esticar a 1ª palavra do
        # take desde o 0,0 s, e o barulho da mão apertando pra gravar não é voz
        on = EN.inicio_da_voz(e, ini, prim["fim"])
        if on is not None:
            ini = max(ini, min(on - antes_voz, prim["fim"] - 0.08))
        else:
            v_ini = EN.voz(e, ini, prim["fim"], acima=8)
            if v_ini:
                ini = max(ini, min(v_ini[0] - 0.05, prim["ini"] + 0.15))
        if EN.eh_voz(e, ini, acima=14) and ini > prim["ini"] - 0.12:
            ini = EN.vale(e, max(0.0, prim["ini"] - 0.12), prim["ini"] + 0.06)
        # fim
        # não entra na próxima palavra que FICA no vídeo; a próxima cortada (outra tomada)
        # pode ter o começo marcado cedo, então vale a onda
        prox = next((p for p in vivas if p["ini"] >= ult["fim"] - 0.01 and p is not ult), None)
        limite = min(fim + 0.3, prox["ini"] - 0.02 if prox else fim + 0.3)
        if (EN.eh_voz(e, fim - 0.01) or EN.eh_voz(e, fim + 0.02)) and limite > fim:
            fv = EN.fim_da_voz(e, fim, limite)
            fim = EN.vale(e, fim, limite) if fv >= limite - 0.005 else min(limite, fv + 0.05)
        else:
            # palavra de tamanho normal (pode ser só falada baixinho) fica inteira; só a
            # esticada além do normal (silêncio grudado) é aparada pela voz
            letras = len(re.sub(r"\W", "", ult["t"]))
            normal = (ult["fim"] - ult["ini"]) <= 0.11 * letras + 0.3
            piso_fim = ult["fim"] - 0.03 if normal else ult["ini"] + 0.1
            fv = EN.fim_da_voz_forte(e, ult["ini"], fim)
            if fv is not None and rg:
                # 0,12 s depois da voz (0,16 no fim de frase), nunca menos de 0,08 s, sem
                # entrar na próxima fala nem em voz de outra tomada
                dep = rg["depois_fim"] if PONTUACAO_FINAL.search(ult["t"].strip()) else rg["depois"]
                alvo = min(fv + dep, fim + 0.2, prox["ini"] - rg["antes"] if prox else fv + dep)
                outra = EN.inicio_da_voz(e, fv + 0.03, alvo + 0.01)
                if outra is not None:
                    alvo = min(alvo, outra - 0.02)
                fim = max(alvo, fv + min(rg["piso_saida"], max(0.02, alvo - fv)))
            elif fv is not None:
                fim = min(fim, max(fv + 0.05, min(piso_fim, fv + 0.12)))
            else:
                v_fim = EN.voz(e, ult["ini"], fim, acima=10)
                if v_fim:
                    fim = min(fim, max(v_fim[1] + 0.08, piso_fim))
        # a mão na frente da lente: no começo, entra depois que ela sai; no fim, sai antes
        # dela ir parar a gravação (o áudio não vê isso)
        if mv:
            if on is not None:
                m = MV.ultima_mexida(mv, ini - 0.05, on, ref)
                if m is not None:
                    ini = max(ini, min(m + 0.03, on - 0.01))
            fim_voz = fv if fv is not None else ult["fim"]
            m = MV.primeira_mexida(mv, fim_voz - 0.03, fim + 0.05, ref)
            if m is not None:
                fim = max(fim_voz + (rg["piso_saida"] if rg else 0.02), min(fim, m - 0.03))
        if fim - ini >= 0.25:
            out.append([round(ini, 3), round(fim, 3)])
    return out


def arquivo_de(proj, t):
    arqs = proj.get("arquivos") or []
    for k, a in enumerate(arqs):
        if a["ini"] - 1e-3 <= t < a["fim"] + 1e-3:
            return k
    return 0


def encaixar_arquivos(proj, segs):
    """Arquivos só de imagem (clipe de vlog sem fala, paisagem) entram pelo trecho "manter",
    não pelos cortes da fala. Depois tudo é quebrado na emenda entre um arquivo e outro."""
    arqs = proj.get("arquivos") or []
    if not arqs:
        return segs
    imagem = [a for a in arqs if a.get("modo") == "imagem"]
    for a in imagem:
        novos = []
        for ini, fim in segs:
            if fim <= a["ini"] or ini >= a["fim"]:
                novos.append([ini, fim])
                continue
            if ini < a["ini"]:
                novos.append([ini, a["ini"]])
            if fim > a["fim"]:
                novos.append([a["fim"], fim])
        segs = novos
        dur = a["fim"] - a["ini"]
        m = a.get("manter") or [max(0.0, dur / 2 - 1.25), min(dur, dur / 2 + 1.25)]
        m0, m1 = max(0.0, float(m[0])), min(dur, float(m[1]))
        if m1 - m0 > 0.1:
            segs.append([a["ini"] + m0, a["ini"] + m1])
    segs.sort()
    quebrados = []
    for ini, fim in segs:
        for a in arqs:
            ia, ib = max(ini, a["ini"]), min(fim, a["fim"])
            if ib - ia > 0.04:
                quebrados.append([ia, ib])
    return quebrados


def _frases_dos_segmentos(segs, palavras):
    """Número da frase em que cada segmento começa. Frase nova quando a palavra anterior
    (que ficou no vídeo) termina com ponto, interrogação ou exclamação, ou depois de uma
    pausa longa na gravação, ou quando muda de arquivo."""
    vivas = [p for p in palavras if not p.get("cortada")]
    frase, ids, k, ant = 0, [], 0, None
    for i, s in enumerate(segs):
        while k < len(vivas) and vivas[k]["fim"] <= s["ini"] + 0.02:
            ant = vivas[k]
            k += 1
        prim = vivas[k] if k < len(vivas) and vivas[k]["ini"] < s["fim"] else None
        if i > 0 and (s.get("troca") or prim is None or ant is None or PONTUACAO_FINAL.search(ant["t"].strip())
                      or prim["ini"] - ant["fim"] > 1.2 or s.get("arq") != segs[i - 1].get("arq")):
            frase += 1
        ids.append(frase)
    return ids


def dividir_longos(segs, palavras, limite=5.0, proj=None):
    """Fala de mais de ~5 s sem corte: corta sem tirar nada, só pra trocar a câmera (ela
    faz isso no CapCut). O corte cai no maior respiro entre duas palavras perto do meio."""
    vivas = [p for p in palavras if not p.get("cortada")]
    out = []
    for s in segs:
        pedacos = [s]
        while pedacos[-1]["fim"] - pedacos[-1]["ini"] > limite:
            atual = pedacos[-1]
            dentro = [p for p in vivas if atual["ini"] < p["ini"] and p["fim"] < atual["fim"]]
            meio = (atual["ini"] + atual["fim"]) / 2
            largura = (atual["fim"] - atual["ini"]) * 0.3
            cands = [k for k in range(len(dentro) - 1)
                     if abs((dentro[k]["fim"] + dentro[k + 1]["ini"]) / 2 - meio) < largura]
            if not cands:
                break
            # o lugar mais silencioso entre duas palavras (respiro), pela onda quando tiver
            from . import energia as EN
            e = EN.carregar(proj) if proj else None
            def nota(k):
                t = (dentro[k]["fim"] + dentro[k + 1]["ini"]) / 2
                v = EN.db_em(e, t) if e else None
                return (v if v is not None else 0) - 40 * (dentro[k + 1]["ini"] - dentro[k]["fim"])
            k = min(cands, key=nota)
            corte = round((dentro[k]["fim"] + dentro[k + 1]["ini"]) / 2, 3)
            vel = atual["vel"]
            a = dict(atual, fim=corte)
            b = dict(atual, ini=corte, out=round(atual["out"] + (corte - atual["ini"]) / vel, 4), troca=True)
            pedacos[-1:] = [a, b]
        out += pedacos
    return out


def zoom_nos_cortes(segs, cfg, palavras=()):
    """Punch-in pela escala do corte, sem animação. O zoom só muda quando começa uma frase
    nova: dentro da mesma frase todos os cortes ficam no mesmo plano, pra não quebrar o
    raciocínio. Alterna plano normal e fechado entre as frases, nunca duas fechadas seguidas."""
    if not cfg.get("ativo") or len(segs) < 2:
        return
    freq = max(0.0, min(0.6, float(cfg.get("frequencia", 0.35)) * 1.4))
    forte = float(cfg.get("intensidade", 1.3))
    leve = 1 + (forte - 1) * 0.72
    ids = _frases_dos_segmentos(segs, palavras) if palavras else list(range(len(segs)))
    n_frases = ids[-1] + 1 if ids else 0
    nivel = {}
    n, anterior = 0, 1.0
    for f in range(n_frases):
        dur = sum(s["fim"] - s["ini"] for s, i in zip(segs, ids) if i == f)
        z = 1.0
        if f > 0 and anterior == 1.0 and dur >= 0.6 and int((f + 1) * freq) > int(f * freq):
            z = round(forte if n % 2 == 0 else leve, 3)
            n += 1
        nivel[f] = anterior = z
    for s, i in zip(segs, ids):
        s["zoom"] = nivel.get(i, 1.0)


# lugares das pilhas da legenda empilhada: (x, y do topo, alinhamento), um por troca de imagem
LUGARES_PILHA = [(.1, .22, "left"), (.5, .38, "center"), (.9, .28, "right"), (.1, .5, "left"),
                 (.5, .2, "center"), (.9, .48, "right"), (.5, .55, "center")]


def blocos_empilhados(mantidas, segs, proj, total, visual):
    """Legenda empilhada (vídeo narrado): cada palavra entra quando é falada, uma por linha,
    e a pilha limpa quando a imagem troca (corte ou inserto novo). Cada pilha fica num
    lugar diferente da tela. Destaques alternam entre palavra grande e palavra na caixa."""
    das_camadas = [_ini_out_camada(c, proj, segs) for c in proj.get("camadas", [])
                   if c.get("tipo") in ("imagem", "video") and c.get("modo") in ("tela", "metade")
                   and not c.get("oculta")]
    trocas = sorted({round(s["out"], 3) for s in segs} | {round(t, 3) for t in das_camadas if t is not None})

    def plano_de(t):
        k = 0
        for i, x in enumerate(trocas):
            if x <= t + 0.02:
                k = i
        return k

    maximo = int(visual.get("palavras_pilha", 5))
    blocos, atual = [], []
    for w in mantidas:
        if not w["t"]:
            continue
        if atual and (plano_de(w["ini_out"]) != plano_de(atual[0]["ini_out"]) or len(atual) >= maximo
                      or w["ini_out"] - atual[-1]["fim_out"] > 0.8):
            blocos.append(atual)
            atual = []
        atual.append(w)
    if atual:
        blocos.append(atual)
    saida, n_dest = [], 0
    for k, b in enumerate(blocos):
        ini = b[0]["ini_out"]
        prox_troca = next((x for x in trocas if x > b[-1]["ini_out"] + 0.02), total)
        prox_bloco = blocos[k + 1][0]["ini_out"] if k + 1 < len(blocos) else total
        fim = max(b[-1]["fim_out"] + 0.15, min(prox_troca, prox_bloco, b[-1]["fim_out"] + 1.2))
        fim = min(fim, prox_bloco, total)
        palavras = []
        for w in b:
            tipo = None
            if w["destaque"]:
                tipo = "grande" if n_dest % 2 == 0 else "caixa"
                n_dest += 1
            palavras.append({"i": w["i"], "t": w["t"], "destaque": w["destaque"], "tipo": tipo,
                             "ini_out": w["ini_out"], "fim_out": w["fim_out"],
                             "ini_src": w["ini_src"], "fim_src": w["fim_src"]})
        x, y, alin = LUGARES_PILHA[k % len(LUGARES_PILHA)]
        saida.append({"ini_out": round(ini, 3), "fim_out": round(fim, 3), "palavras": palavras,
                      "empilhada": True, "x": x, "y": y, "alinhamento": alin, "destaque": False})
    return saida


def _ini_out_camada(c, proj, segs):
    if c.get("ini") is not None:
        return float(c["ini"])
    pal = proj.get("palavras", [])
    i = c.get("palavra")
    if i is None or i >= len(pal):
        return None
    p = pal[i]
    si = _segmento_de(p, segs)
    return _para_saida(p["ini"], segs, si) if si is not None else None


def aplicar_foco(segs, proj):
    """Recorte de cada trecho: centraliza o rosto (olhos um pouco acima do meio) sem sair da
    imagem. Usa o rosto medido naquele trecho (rostos_trechos) quando tiver, senão o do
    arquivo. Se no plano normal o rosto estiver fora do centro, aproxima de leve (até 1,12x)
    só o necessário pra centralizar. Sem rosto conhecido, usa o centro com o terço de cima."""
    arqs = proj.get("arquivos") or []
    ajustar = proj.get("formato", {}).get("enquadramento") == "ajustar"
    centralizar = proj.get("ajustes", {}).get("centralizar", True)
    trechos = proj.get("rostos_trechos") or []
    fixo = proj.get("ajustes", {}).get("zoom_fixo")
    if fixo:
        # selfie e vídeo natural: o mesmo plano o vídeo todo (zoom trocando e rosto
        # recentrado a cada take dá cara de edição automática)
        trechos, centralizar = [], False
    for s in segs:
        if fixo:
            s["zoom"] = float(fixo)
        a = arqs[s.get("arq", 0)] if s.get("arq", 0) < len(arqs) else None
        r = None
        if a:
            meio = (s["ini"] + s["fim"]) / 2
            local = next((t for t in trechos if t["ini"] - 0.05 <= meio <= t["fim"] + 0.05), None)
            rosto = {"x": local["x"], "y": local["y"]} if local else a.get("rosto")
            if rosto:
                x, y, w, h = P.retangulo_arquivo(a, ajustar, P.quadro_de(a, ajustar))
                r = (x + rosto["x"] * w, y + rosto["y"] * h)
        z = float(s.get("zoom", 1.0))
        if r and centralizar and z <= 1.001 and not ajustar and abs(r[0] - 0.5) > 0.03:
            precisa = 0.5 / r[0] if r[0] < 0.5 else 0.5 / (1 - r[0])
            z = s["zoom"] = round(min(1.12, max(1.0, precisa)), 3)
        if z <= 1.001:
            s.pop("foco", None)
            continue
        lim = 1 - 1 / z
        if r:
            s["foco"] = [round(max(0.0, min(lim, r[0] - P.ALVO_ROSTO[0] / z)), 4),
                         round(max(0.0, min(lim, r[1] - P.ALVO_ROSTO[1] / z)), 4)]
        else:
            s["foco"] = [round(lim / 2, 4), round(lim * 0.42, 4)]


def _para_saida(t, segs, idx_seg):
    s = segs[idx_seg]
    t = min(max(t, s["ini"]), s["fim"])
    return s["out"] + (t - s["ini"]) / s.get("vel", 1.0)


def _segmento_de(p, segs):
    meio = (p["ini"] + p["fim"]) / 2
    for i, s in enumerate(segs):
        if s["ini"] - 0.001 <= meio <= s["fim"] + 0.001:
            return i
    for i, s in enumerate(segs):
        if s["ini"] < p["fim"] and p["ini"] < s["fim"]:
            return i
    return None


def montar_plano(proj):
    segs = calcular_segmentos(proj)
    total = (segs[-1]["out"] + (segs[-1]["fim"] - segs[-1]["ini"]) / segs[-1]["vel"]) if segs else 0.0
    leg = proj.get("legenda", {})
    fontes_proj = proj.get("fontes") or {}
    visual = E.resolver_fonte(E.visual_completo(E.LEGENDA_PADRAO, leg.get("visual")), fontes_proj)
    for chave in ("fonte_destaque", "fonte_destaque2"):
        if (visual.get(chave) or "").startswith("@"):
            visual[chave] = E.resolver_fonte({"fonte": visual[chave]}, fontes_proj)["fonte"]
    max_palavras = int(visual.get("palavras") or 3)
    max_letras = int(visual.get("max_caracteres") or E.max_letras(visual) * 2)
    caixa_alta = bool(visual.get("caixa_alta"))
    substitui = visual.get("modo_destaque") == "substitui"
    sem_pont = bool(leg.get("sem_pontuacao", True))

    # palavras que ficam, já com o tempo no vídeo editado
    so_imagem = [(a["ini"], a["fim"]) for a in proj.get("arquivos") or [] if a.get("modo") == "imagem"]
    mantidas = []
    for p in proj.get("palavras", []):
        if p.get("cortada") or p.get("sem_legenda"):
            continue   # sem_legenda: a palavra fica no vídeo, só não aparece na legenda
        meio = (p["ini"] + p["fim"]) / 2
        if any(a <= meio < b for a, b in so_imagem):
            continue
        si = _segmento_de(p, segs) if segs else None
        if si is None:
            continue
        bruto = p["t"].strip()
        ant = mantidas[-1] if mantidas else None
        # o reconhecimento quebra número, dinheiro e palavra com hífen em pedaços
        # ("R" "$" "3" ".520" ",00", "100" "%", "matéria" "-prima"): junta de volta
        if (ant is not None and ant["seg"] == si and p["ini"] - ant["fim_src"] < 0.3
                and (re.match(r"^[,.%$]", bruto) or (bruto.startswith("-") and len(bruto) > 1)
                     or (ant["bruto"].endswith("$") and bruto[:1].isdigit()))):
            ant["bruto"] += (" " if ant["bruto"].endswith("$") and bruto[:1].isdigit() else "") + bruto
            texto = limpar_texto(ant["bruto"], sem_pont, caixa_alta)
            ant["t"] = texto.lower() if visual.get("minusculas") and not caixa_alta else texto
            ant["fim_src"] = p["fim"]
            ant["fim_out"] = round(_para_saida(p["fim"], segs, si), 3)
            ant["destaque"] = ant["destaque"] or bool(p.get("destaque"))
            continue
        texto = limpar_texto(p["t"], sem_pont, caixa_alta)
        if visual.get("minusculas") and not caixa_alta:
            texto = texto.lower()
        mantidas.append({
            "i": p["i"], "t": texto, "bruto": p["t"].strip(),
            "seg": si, "destaque": bool(p.get("destaque")),
            "ini_src": p["ini"], "fim_src": p["fim"],
            "ini_out": round(_para_saida(p["ini"], segs, si), 3),
            "fim_out": round(_para_saida(p["fim"], segs, si), 3),
        })

    blocos = []
    atual = []
    letras = 0
    for w in mantidas:
        if not w["t"]:
            continue
        quebra = False
        if atual:
            ant = atual[-1]
            if len(atual) >= max_palavras:
                quebra = True
            elif letras + 1 + len(w["t"]) > max_letras:
                quebra = True
            elif PONTUACAO_FINAL.search(ant["bruto"]) or PONTUACAO_PAUSA.search(ant["bruto"]):
                quebra = True
            elif ant["seg"] != w["seg"] or w["ini_src"] - ant["fim_src"] > 0.35:
                # corte ou pausa entre as duas: costuma ser troca de frase, mesmo sem pontuação
                quebra = True
            elif w["ini_out"] - ant["fim_out"] > 0.6:
                quebra = True
            elif substitui and (w["destaque"] != ant["destaque"] or (w["destaque"] and len(atual) >= 2)):
                quebra = True
        if quebra:
            blocos.append(atual)
            atual, letras = [], 0
        atual.append(w)
        letras += len(w["t"]) + (1 if letras else 0)
    if atual:
        blocos.append(atual)

    # uma coisa por vez: enquanto tem palavra de impacto, cascata ou texto na tela, a
    # legenda some (ninguém lê duas coisas ao mesmo tempo)
    if proj.get("ajustes", {}).get("legenda_com_texto") is not True:
        ocupado = []
        for c in proj.get("camadas", []):
            if c.get("tipo") in ("impacto", "cascata", "texto") and not c.get("oculta") and c.get("estilo") != "cta":
                t0 = _ini_out_camada(c, proj, segs)
                if t0 is not None:
                    ocupado.append((t0, t0 + float(c.get("duracao", 2.0))))
        if ocupado:
            mantidas = [w for w in mantidas if not any(a - 0.05 <= w["ini_out"] < b for a, b in ocupado)]

    if visual.get("formato") == "empilhada":
        saida_blocos = blocos_empilhados(mantidas, segs, proj, total, visual)
        blocos = []
    else:
        saida_blocos = []
    for k, b in enumerate(blocos):
        ini = b[0]["ini_out"]
        fim = b[-1]["fim_out"]
        prox = blocos[k + 1][0]["ini_out"] if k + 1 < len(blocos) else None
        if prox is not None and prox - fim < 0.7:
            fim = prox
        else:
            fim = min(total, fim + 0.25)
        palavras = []
        for j, w in enumerate(b):
            ativa_fim = b[j + 1]["ini_out"] if j + 1 < len(b) else fim
            palavras.append({
                "i": w["i"], "t": w["t"], "destaque": w["destaque"],
                "ini_out": w["ini_out"], "fim_out": round(ativa_fim, 3),
                "ini_src": w["ini_src"], "fim_src": w["fim_src"],
            })
        bloco = {
            "ini_out": round(ini, 3), "fim_out": round(fim, 3),
            "ini_src": b[0]["ini_src"], "fim_src": b[-1]["fim_src"],
            "palavras": palavras,
        }
        if substitui and all(w["destaque"] for w in b):
            bloco["destaque"] = True
            bloco["alt"] = sum(1 for x in saida_blocos if x.get("destaque")) % 2
        saida_blocos.append(bloco)

    # camadas: palavras de impacto, insertos, desenhos e textos fixos.
    # Quem tem "palavra" fica preso ao momento em que ela é falada, então
    # continua sincronizado mesmo depois de novos cortes.
    por_indice = {w["i"]: w for w in mantidas}
    ordenadas = sorted(mantidas, key=lambda w: w["i"])
    todas = list(proj.get("camadas", []))
    for k, t in enumerate(proj.get("titulos", [])):   # projetos antigos
        todas.append({"id": f"titulo-{k}", "tipo": "texto", "estilo": "titulo", "texto": t.get("texto", ""),
                      "palavra": t.get("palavra"), "duracao": t.get("duracao", 2.0), "x": 0.5, "y": 0.2})
    camadas = []
    for c in todas:
        if c.get("oculta"):
            continue
        def tempo_da(i):
            alvo = por_indice.get(i)
            if alvo is None:
                alvo = next((w for w in ordenadas if w["i"] >= i), None)
            return None if alvo is None else alvo["ini_out"]

        linhas = None
        if c.get("tipo") == "cascata":
            linhas = []
            for ln in c.get("linhas") or []:
                t0 = tempo_da(ln["palavra"]) if ln.get("palavra") is not None else ln.get("ini")
                if t0 is not None:
                    linhas.append({**ln, "ini_out": round(t0, 3)})
            if not linhas:
                continue
            c = {**c, "palavra": None, "ini": linhas[0]["ini_out"]}
            if c.get("palavra_fim") is not None and tempo_da(c["palavra_fim"]) is not None:
                c["duracao"] = max(0.4, tempo_da(c["palavra_fim"]) - linhas[0]["ini_out"])
            else:
                c.setdefault("duracao", linhas[-1]["ini_out"] - linhas[0]["ini_out"] + 1.3)
        if c.get("palavra") is not None:
            t0 = tempo_da(c["palavra"])
            if t0 is None:
                continue
            ini = t0 + float(c.get("atraso", 0))
        else:
            ini = float(c.get("ini", 0))
        ini = max(0.0, min(ini, total))
        dur_padrao = 0.6 if c.get("tipo") == "som" else 2.0
        fim = total if c.get("ate_o_fim") else min(total, ini + float(c.get("duracao", dur_padrao)))
        if fim - ini < 0.05:
            continue
        extra = {"linhas": linhas} if linhas else {}
        if c.get("tipo") in ("impacto", "texto", "cascata"):
            tabela, padrao = {"impacto": (E.IMPACTO, "pincel"), "texto": (E.TEXTOS, "frase"),
                              "cascata": (E.CASCATA, "padrao")}[c["tipo"]]
            d = tabela.get(c.get("estilo")) or tabela[padrao]
            extra = {**extra, "visual": E.resolver_fonte(E.visual_completo(d["visual"], c.get("visual")), fontes_proj),
                     "entrada": c.get("entrada") or d["entrada"],
                     "rot": c.get("rot", d.get("rotacao", 0))}
        if c.get("tipo") == "video" and c.get("inicio_clip") is None:
            extra = {**extra, "inicio_clip": 0.15}   # 1º quadro de muito clipe é preto
        camadas.append({**c, **extra, "ini_out": round(ini, 3), "fim_out": round(fim, 3)})

    for c in camadas:
        if c.get("tipo") == "efeito" and c.get("efeito") == "escada":
            passos = [1.15, 1.3, 1.45, 1.6]
            n = 0
            for s in segs:
                fim_s = s["out"] + (s["fim"] - s["ini"]) / s["vel"]
                if fim_s > c["ini_out"] + 0.05 and s["out"] < c["fim_out"] - 0.05:
                    s["zoom"] = passos[min(n, len(passos) - 1)]
                    n += 1
    aplicar_foco(segs, proj)

    gancho = None
    g = proj.get("gancho", {})
    modelo = g.get("modelo") or "caixa"
    if g.get("ativo") and (g.get("texto", "").strip() or modelo == "palavras"):
        fim_g = round(min(total, float(g.get("duracao", 3.0))), 3)
        gancho = {"texto": g.get("texto", "").strip(), "ini_out": 0.0, "fim_out": fim_g,
                  "posicao": float(g.get("posicao", E.MODELOS_GANCHO.get(modelo, {}).get("posicao", 0.2))),
                  "modelo": modelo, "linha_pequena": (g.get("linha_pequena") or "").strip(),
                  "etiqueta": (g.get("etiqueta") or "").strip(), "icones": g.get("icones"),
                  "cor_icones": g.get("cor_icones")}
        if modelo == "palavras":
            # a fala do começo, uma palavra por vez; as palavras em destaque ficam grandes
            gancho["palavras"] = [{"t": w["t"], "ini_out": w["ini_out"], "fim_out": w["fim_out"],
                                   "destaque": w["destaque"]} for w in mantidas if w["t"] and w["ini_out"] < fim_g]
        if modelo != "caixa" and not g.get("legenda_junto"):
            # nos modelos de abertura o título fica sozinho na tela, sem legenda por cima
            saida_blocos = [b for b in saida_blocos if b["ini_out"] >= fim_g - 0.05]
        if modelo == "imagens":
            # fotos em volta da cabeça, atrás da pessoa recortada, entrando uma a uma
            fotos = [f for f in (g.get("imagens") or []) if f][:6]
            atras = g.get("imagens_atras", False)
            for k, (arq, (x, y, tam, rot)) in enumerate(zip(fotos, E.LUGARES_FOTOS_GANCHO)):
                camadas.append({"id": f"gimg{k}", "tipo": "imagem", "arquivo": arq, "modo": "cartao",
                                "moldura": g.get("moldura_imagens") or "sombra", "proporcao": "4/5",
                                "x": x, "y": y, "tamanho": tam, "rot": rot, "entrada": "pop",
                                "movimento": "parado", "atras": bool(atras), "som": "nenhum",
                                "ini_out": round(min(fim_g - 0.3, 0.25 + 0.17 * k), 3), "fim_out": fim_g})

    sons = []
    aj = proj.get("ajustes", {})
    auto = bool(aj.get("sons_auto"))
    from .estilos import SONS_MAPA
    mapa = {**SONS_MAPA, **(aj.get("sons_mapa") or {})}
    vol_geral = float(mapa.get("volume", 1.0))

    def som(nome, t, vol, origem=None):
        if nome and nome != "nenhum" and 0 <= t < total:
            sons.append({"som": nome, "ini_out": round(max(0.0, t), 3), "volume": round(vol, 3), "id": origem})

    def auto_som(momento, t, vol, origem=None, alt=0):
        nome = mapa.get(momento)
        if isinstance(nome, list):
            nome = nome[alt % len(nome)] if nome else None
        som(nome, t, vol * vol_geral, origem)

    for c in camadas:
        tipo = c.get("tipo")
        cartao = tipo in ("imagem", "video") and c.get("modo") in ("cartao", "metade")
        adiant = -0.12 if cartao else (-0.08 if tipo in ("impacto", "texto", "cascata") else 0.0)
        if tipo == "som":
            som(c.get("som"), c["ini_out"], float(c.get("volume", 0.6)), c.get("id"))
        elif c.get("som"):
            som(c["som"], c["ini_out"] + float(c.get("som_atraso", adiant)), float(c.get("som_volume", 0.3)), c.get("id"))
        elif auto:
            # o som acompanha o texto e a imagem que entra, nunca o corte
            if tipo == "cascata":
                for ln in c.get("linhas") or []:
                    auto_som("palavra", ln["ini_out"] - 0.2, 0.18, c.get("id"))
            elif tipo == "impacto":
                auto_som("palavra", c["ini_out"] - 0.2, 0.18, c.get("id"))
            elif tipo == "texto":
                cta = c.get("estilo") == "cta"
                auto_som("cta" if cta else "texto", c["ini_out"] - 0.2, 0.18, c.get("id"))
            elif cartao and c.get("entrada") != "nenhuma":
                auto_som("foto", c["ini_out"] - 0.2, 0.2, c.get("id"))
    if auto:
        for b in saida_blocos if leg.get("ativa", True) else []:
            if b.get("destaque"):
                auto_som("destaque", b["ini_out"] - 0.2, 0.16, alt=b.get("alt", 0))

    duracao_original = float(proj.get("info", {}).get("duracao", 0))
    return {
        "segmentos": segs,
        "blocos": saida_blocos if leg.get("ativa", True) else [],
        "camadas": camadas,
        "sons": sons,
        "cor": cor_final(proj.get("cor")),
        "trilha": proj.get("trilha") if (proj.get("trilha") or {}).get("arquivo") else None,
        "gancho": gancho,
        "legenda": visual,
        "gancho_visual": E.visual_gancho(proj.get("gancho", {}), fontes_proj),
        "gancho_fonte_texto": (fontes_proj or {}).get("texto") or E.KIT_PADRAO["texto"],
        "gancho_fonte_destaque2": (fontes_proj or {}).get("destaque2") or (fontes_proj or {}).get("destaque")
                                  or E.KIT_PADRAO["destaque"],
        "duracao_saida": round(total, 3),
        "duracao_original": round(duracao_original, 3),
        "cortes": max(0, len(segs) - 1),
        "velocidade": segs[0]["vel"] if segs else 1.0,
    }
