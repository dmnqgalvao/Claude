"""Acha regravações e gaguejos na transcrição e marca o trecho errado como cortado.

Regravação: a pessoa começa uma frase, erra, e fala de novo. A segunda tentativa repete
o começo da primeira. O detector procura um trecho de 3 ou mais palavras que aparece duas
vezes perto, alinha as duas tentativas pelo começo (volta palavra por palavra enquanto
elas forem iguais) e corta tudo da primeira tentativa até logo antes da segunda.

Exemplo: "se você tá enrolando desde o começo do ano ... ainda em | se você tá enrolando
desde o começo do ano ... ainda em 2026" -> corta a primeira tentativa inteira.

Gaguejo: palavra repetida em seguida ("a a", "eu eu") e palavra cortada no meio que vira
a próxima ("pro produzir").

Nunca mexe em palavra que a pessoa marcou à mão (origem "voce").
"""

import re

PEQUENAS = {
    "a", "o", "as", "os", "e", "é", "de", "da", "do", "das", "dos", "em", "no", "na", "nos", "nas",
    "um", "uma", "que", "se", "pra", "pro", "por", "com", "eu", "você", "vc", "ele", "ela", "isso",
    "esse", "essa", "tá", "ta", "não", "nao", "mas", "aí", "ai", "então", "tipo", "né", "ne", "já",
}
# palavras que a pessoa repete de propósito
ENFASE = {"muito", "nada", "não", "nao", "sim", "bem", "super", "tão", "tchau", "olha", "vai", "corre"}

MULETAS = {"é", "e", "eh", "tipo", "né", "ne", "assim", "digo", "aliás", "ou", "quer", "dizer", "não", "nao", "pera", "peraí"}
FIM_FRASE = re.compile(r"(?<!\.\.)(?<!…)[.!?]$")       # reticências não fecham frase
LARGADA = re.compile(r"(\.\.\.|…)$")
QUEBRA = re.compile(r"[.!?…]$")          # onde uma frase acaba (inclusive largada)
MURMURIO = {"não", "nao", "peraí", "pera", "calma", "droga", "ai", "errei", "denovo", "de", "novo", "gente",
            "vou", "é", "ah", "ahn", "hum", "ok", "tá", "ta", "isso", "aí"}

# palavras de conteúdo tão comuns que duas falas diferentes dividem sem ser a mesma ideia
# ("todo o grupo que tá atrás" e "todo mundo atrás tem que"): não contam na regra 7
GENERICAS = {
    "todo", "toda", "todos", "todas", "tudo", "mundo", "tem", "ter", "tinha", "faz", "fazer", "fazendo", "coisa",
    "coisas", "gente", "mais", "menos", "muito", "muita", "quando", "porque", "também", "aqui", "agora", "hoje",
    "sempre", "vai", "vou", "ver", "fica", "ficar", "sabe", "entendeu", "assim", "mesmo", "mesma", "dia", "ser",
    "está", "estar", "esse", "essa", "este", "esta", "isso", "onde", "como", "qual", "quem", "pode", "poder",
    "acho", "vez", "bem", "bom", "boa", "aquele", "aquela", "depois", "antes", "ainda", "só", "sobre", "pelo", "pela",
    "num", "numa", "ao", "aos", "às", "lá", "cá", "nem", "seu", "sua", "meu", "minha", "nosso", "nossa", "ou",
}
# muleta que a pessoa solta antes de começar a frase do take ("E... tem uma técnica")
MULETAS_INICIO = {"e", "aí", "ai", "então", "entao", "é", "eh", "bom", "tipo", "enfim", "ok", "tá", "ta"}

# a pessoa falando com ela mesma ou com quem grava, no meio do take
BASTIDOR = re.compile(r"\b(deixa eu pensar|deixa eu ver|o que (que )?eu (ia|vou) falar|esqueci o que|"
                      r"vou (falar|fazer|come[cç]ar) de novo|de novo,? (do come[cç]o|vai)|errei|me perdi|"
                      r"pera[ií]|espera a[ií]|corta (isso|essa|a[ií])|pode cortar|t[aá] gravando)\b", re.I)

# pergunta ou chamada pro público no fim do vídeo
CHAMADA = re.compile(r"\b(e (você|vocês|tu)\b|me (conta|contem|conte|fala|falem|diz|digam)\b|coment[ae]|nos comentários|"
                     r"esqueci (alguma|algum)|manda (esse|pra)|salva (esse|pra)|compartilha|link (da|na) bio|"
                     r"(vocês|você) (têm|tem|acha|acham|faria|fariam)\b.*\?)", re.I)

MOTIVO = "regravação"
MOTIVO_GAGUEJO = "gaguejo"


def _norm(t):
    return re.sub(r"[^\wÀ-ÿ]", "", (t or "").strip().lower())


_regra = [0]   # regra que está rodando agora: fica anotada na palavra (pra revisão e pra medir)


def _marcar(p, motivo):
    if p.get("origem") == "voce" or p.get("cortada"):
        return False
    p.update(cortada=True, motivo=motivo, origem="auto", regra=_regra[0])
    return True


def _maior_silencio(EN, e, t0, t1):
    """Maior trecho calado (abaixo da voz) entre t0 e t1, em segundos."""
    db, passo, lim = e["db"], e["passo"], EN.limiar_voz(e)
    maior = atual = 0
    for i in range(max(0, int(t0 / passo)), min(len(db), int(t1 / passo))):
        atual = atual + 1 if db[i] < lim else 0
        maior = max(maior, atual)
    return maior * passo


def _voz(EN, e, t0, t1):
    """Quanto tempo tem voz (acima do limiar) entre t0 e t1, em segundos."""
    db, passo, lim = e["db"], e["passo"], EN.limiar_voz(e)
    return sum(1 for i in range(max(0, int(t0 / passo)), min(len(db), int(t1 / passo))) if db[i] >= lim) * passo


def detectar(palavras, janela_palavras=60, janela_s=30.0, minimo=3, energia=None, arquivos=None):
    """Marca regravações e gaguejos. Devolve [(motivo, i_ini, i_fim, texto)] do que cortou."""
    # compara a fala inteira (inclusive o que já foi cortado), menos as hesitações,
    # pra alinhar as tentativas pelo começo de verdade
    seq = [p for p in palavras if p.get("motivo") != "hesitação"]
    tok = [_norm(p["t"]) for p in seq]
    achados = []

    # 1. regravações
    _regra[0] = 1
    j = 1
    while j < len(seq):
        candidatos = []
        for i in range(max(0, j - janela_palavras), j):
            if seq[j]["ini"] - seq[i]["ini"] > janela_s or tok[i] != tok[j] or not tok[i]:
                continue
            k = 0
            while j + k < len(seq) and i + k < j and tok[i + k] == tok[j + k]:
                k += 1
            significativas = sum(1 for x in tok[j:j + k] if x not in PEQUENAS)
            precisa = minimo if j - i <= 25 else minimo + 1
            if k >= precisa and significativas >= 2:
                candidatos.append((i, k))
        feito = False
        # a tentativa mais perto primeiro (é a que a pessoa largou pra recomeçar)
        for i, k in sorted(candidatos, key=lambda c: -c[0]):
            a, b = i, j
            while a > 0 and b - 1 > a and tok[a - 1] == tok[b - 1] and tok[a - 1]:
                a -= 1
                b -= 1
            igual = k + (i - a)          # quanto da 1a tentativa a 2a repete
            tamanho = b - a              # tamanho da 1a tentativa
            # regravação: a 1a tentativa é quase toda o começo da 2a (só o finalzinho
            # difere, que é o erro), ou quase todas as palavras dela voltam logo na 2a
            # (reformulada). Se difere muito, é repetição de propósito e fica.
            seguinte = set(tok[b:b + tamanho + 6])
            volta = sum(1 for x in tok[a:b] if x in seguinte) / max(1, tamanho)
            # anáfora: "não entende nada de mercado, não entende nada de patrimônio". A 1ª
            # vez fecha com vírgula e termina com 2 ou mais palavras de conteúdo diferentes
            resto = [x for x in tok[a + igual:b] if x and x not in PEQUENAS]
            anafora = seq[b - 1]["t"].strip().endswith(",") and len(resto) >= 2 and \
                not set(resto) & set(tok[b:b + tamanho + 4])
            if 0 < tamanho <= 45 and not anafora and (tamanho - igual <= max(3, int(0.4 * tamanho)) or volta >= 0.75):
                trecho = seq[a:b]
                if any([_marcar(p, MOTIVO) for p in trecho]):
                    achados.append((MOTIVO, trecho[0]["i"], trecho[-1]["i"], " ".join(p["t"] for p in trecho)))
                j = max(j + 1, b + 1)   # sempre anda; olha de novo logo depois do recomeço (3ª tentativa)
                feito = True
                break
        if not feito:
            j += 1

    # 2. recomeços curtos: "o meu o meu processo", "eu acho, é, eu acho", "pri primeiro",
    #    "o meu pri o meu primeiro". A 1a tentativa (1 a 4 palavras) vem colada na 2a,
    #    no máximo com uma muleta no meio; a última palavra dela pode estar pela metade.
    def igual(x, y, ultima):
        return x == y or (ultima and len(x) >= 2 and len(y) > len(x) and y.startswith(x))

    _regra[0] = 2
    vivas = [p for p in palavras if not p.get("cortada")]
    vt = [_norm(p["t"]) for p in vivas]
    j = 1
    while j < len(vivas):
        feito = False
        for n in (4, 3, 2, 1):
            for meio in (0, 1):
                a = j - n - meio
                if a < 0 or j + n > len(vivas) + (0 if n > 1 else 0):
                    continue
                if meio and vt[j - 1] not in MULETAS:
                    continue
                if vivas[j]["ini"] - vivas[a]["fim"] > 2.5:
                    continue
                prim, seg = vt[a:a + n], vt[j:j + n]
                if len(seg) < n or not all(prim) or not all(seg):
                    continue
                if not all(igual(prim[k], seg[k], k == n - 1) for k in range(n)):
                    continue
                inteira = prim == seg
                if n == 1 and inteira:
                    # palavra repetida: gaguejo de palavra curta ou mal pronunciada, ou
                    # recomeço depois de uma pausinha ("Imagina... Imagina que")
                    pausa = vivas[j]["ini"] - vivas[a]["fim"] > 0.25
                    if prim[0] in ENFASE or not (pausa or len(prim[0]) <= 3 or vivas[a].get("prob", 1) < 0.6):
                        continue
                    if energia:
                        # o reconhecimento às vezes escreve a mesma palavra duas vezes, a 1ª em
                        # cima do silêncio de antes ("resultado, comenta comenta aqui"). Sem voz
                        # própria, ela vira fantasma: sai da legenda e não corta nada
                        from . import energia as EN
                        x = vivas[a]
                        if _voz(EN, energia, x["ini"] + 0.04, min(x["fim"], vivas[j]["ini"]) - 0.02) < 0.06:
                            if _marcar(x, MOTIVO_GAGUEJO):
                                x["tempo_orig"] = [x["ini"], x["fim"]]
                                x["ini"] = x["fim"] = round(min(x["fim"], vivas[j]["ini"]), 3)
                            continue
                if n == 1 and not inteira and prim[0] in PEQUENAS:
                    continue      # "pra praia", "pro programa"
                if FIM_FRASE.search(vivas[a + n - 1]["t"].strip()) and vivas[j]["ini"] - vivas[a + n - 1]["fim"] < 0.9:
                    continue      # "o Vidya. O Vidya sempre fez", "não é. É um funcional": frase nova
                if n == 1 and prim[0] == "que" and a > 0 and vt[a - 1] in ("por", "porque", "o", "pq"):
                    continue      # "por que que eu falo isso?", "o que que é isso?"
                if n >= 2 and inteira and all(x in ENFASE for x in prim):
                    continue
                # repetição de ênfase ("fecha roda, fecha roda", "vai pra cima, vai pra cima"):
                # expressão inteira, que fecha com palavra de conteúdo e com vírgula, e a
                # segunda vez termina a frase. Recomeço ("para transformar os, para
                # transformar os") termina em palavra pequena e segue a frase
                if n >= 2 and inteira and prim[-1] not in PEQUENAS and \
                        re.search(r"[,!.?]$", vivas[a + n - 1]["t"].strip()) and \
                        (QUEBRA.search(vivas[j + n - 1]["t"].strip()) or re.search(r"[,!]$", vivas[j + n - 1]["t"].strip())):
                    continue
                trecho = vivas[a:j]
                if any([_marcar(p, MOTIVO_GAGUEJO if n == 1 else MOTIVO) for p in trecho]):
                    achados.append((MOTIVO_GAGUEJO if n == 1 else MOTIVO, trecho[0]["i"], trecho[-1]["i"],
                                    " ".join(p["t"] for p in trecho) + " | " + " ".join(p["t"] for p in vivas[j:j + n])))
                feito = True
                break
            if feito:
                break
        j += 1

    # 3. frase abandonada e refeita com outro começo: quase todas as palavras de conteúdo
    #    de uma frase voltam na frase seguinte, logo depois
    vivas = [p for p in palavras if not p.get("cortada")]
    frases, atual = [], []
    for k, p in enumerate(vivas):
        atual.append(p)
        prox = vivas[k + 1] if k + 1 < len(vivas) else None
        if QUEBRA.search(p["t"]) or prox is None or prox["ini"] - p["fim"] > 0.9:
            frases.append(atual)
            atual = []
    conteudo = lambda f: [x for x in (_norm(p["t"]) for p in f) if x and x not in PEQUENAS]
    # 4. a mesma frase gravada de novo bem depois (take inteiro repetido): fica a última.
    #    Conta como a mesma frase quando quase todas as palavras de conteúdo voltam e no
    #    máximo uma fica de fora ("problema no coração" e "problema de visão" ficam as duas).
    _regra[0] = 4
    for n, fa in enumerate(frases):
        ca = conteudo(fa)
        if len(ca) < 2 or any(p.get("cortada") for p in fa):
            continue
        for fb in frases[n + 1:]:
            if fb[0]["ini"] - fa[-1]["fim"] > 150:
                break
            cb = set(conteudo(fb))
            fora = [x for x in ca if x not in cb]
            if len(cb) >= 0.5 * len(ca) and len(fora) <= max(1, len(ca) // 6) and (len(ca) - len(fora)) / len(ca) >= 0.75:
                if any([_marcar(p, MOTIVO) for p in fa]):
                    achados.append((MOTIVO, fa[0]["i"], fa[-1]["i"], " ".join(p["t"] for p in fa)))
                break

    # 5. começo largado: pedacinho (até 3 palavras, ou até 6 terminando em reticências) sem
    #    fim de frase, e uma frase depois (até 5 min, a pessoa às vezes regrava tudo) que
    #    começa com as mesmas palavras ("O pessoa..." -> "O que fez uma pessoa")
    def parecida(x, y):
        return x == y or (len(x) >= 4 and len(y) >= 4 and x[:4] == y[:4])

    _regra[0] = 5
    for n, fa in enumerate(frases[:-1]):
        largada = bool(LARGADA.search(fa[-1]["t"]))
        if (len(fa) > (6 if largada else 3)) or (FIM_FRASE.search(fa[-1]["t"]) and not largada) \
                or any(p.get("cortada") for p in fa):
            continue
        ta = [_norm(p["t"]) for p in fa]
        for fb in frases[n + 1:]:
            if fb[0]["ini"] - fa[-1]["fim"] > 300:
                break
            tb = [_norm(p["t"]) for p in fb[:len(ta) + 4]]
            conteudo_a = [x for x in ta if x and x not in PEQUENAS]
            if ta and any(parecida(ta[0], x) for x in tb[:3]) and \
                    sum(1 for x in ta if any(parecida(x, y) for y in tb)) >= max(1, len(ta) - 1) and \
                    all(any(parecida(x, y) for y in tb) for x in conteudo_a):
                if any([_marcar(p, MOTIVO) for p in fa]):
                    achados.append((MOTIVO, fa[0]["i"], fa[-1]["i"], " ".join(p["t"] for p in fa)))
                break

    # 7. a mesma ideia regravada com outras palavras (outro take, "5" e "5 opção 2"):
    #    janela de 6 palavras de conteúdo; se 4 delas voltam juntas mais adiante (até 2,5 min)
    #    numa janela de 10, a 1ª vez é tentativa velha e sai
    _regra[0] = 7
    # começo de cada arquivo (outro take) depois do primeiro: conta como parada
    emendas = [a["ini"] for a in (arquivos or [])[1:]]
    viv = [p for p in palavras if not p.get("cortada")]
    cont = [(k, _norm(p["t"])) for k, p in enumerate(viv) if _norm(p["t"]) and _norm(p["t"]) not in PEQUENAS]
    marcar = set()
    # número da frase de cada palavra viva (a janela não atravessa fim de frase)
    nfrase, f = {}, 0
    for k, p in enumerate(viv):
        nfrase[k] = f
        if QUEBRA.search(p["t"]) or (k + 1 < len(viv) and viv[k + 1]["ini"] - p["fim"] > 0.9):
            f += 1
    # palavras do assunto do vídeo ("pele", "lábio" e "glow" numa publi de skincare) voltam
    # em frase atrás de frase: valem tanto quanto as genéricas pra provar regravação
    em_frases = {}
    for k, w in cont:
        em_frases.setdefault(w, set()).add(nfrase[k])
    genericas = GENERICAS | {w for w, fs in em_frases.items() if len(fs) >= 4}
    for n in range(len(cont) - 5):
        janela = cont[n:n + 6]
        if nfrase[janela[0][0]] != nfrase[janela[-1][0]] and nfrase[janela[-1][0]] - nfrase[janela[0][0]] > 1:
            continue
        t0 = viv[janela[-1][0]]["fim"]
        palav = {w for _, w in janela}
        for m in range(n + 6, len(cont) - 3):
            if viv[cont[m][0]]["ini"] - t0 > 150:
                break
            seq_dep = [w for _, w in cont[m:m + 10]]
            comuns = palav & set(seq_dep)
            perto = viv[cont[m][0]]["ini"] - t0 <= 40
            # mesma ordem nas duas versões (é a mesma frase reescrita, não assunto parecido)
            ordem_a = [w for _, w in janela if w in comuns]
            ordem_b = [w for w in seq_dep if w in comuns]
            mesma_ordem = ordem_a == sorted(ordem_a, key=lambda w: ordem_b.index(w))
            # e pelo menos 2 das coincidências são palavras que dizem o assunto (não "todo",
            # "mundo", "tem"): falas vizinhas sobre a mesma coisa dividem essas à toa
            # ou um pedaço de 3 palavras seguidas volta igualzinho ("ciclismo muda muito")
            jw = [w for _, w in janela]
            seguidas = any(jw[x:x + 3] == seq_dep[y:y + 3] for x in range(len(jw) - 2) for y in range(len(seq_dep) - 2))
            fortes = len(comuns - genericas) >= 2 or (perto and seguidas)
            # quem regrava para antes de recomeçar: entre a 1ª versão e a 2ª tem uma parada
            # (1,5 s ou mais). Fala corrida que retoma as mesmas palavras é a pessoa
            # insistindo na ideia (abertura que volta no fechamento, anáfora) e fica
            if fortes:
                k0, k1 = palavras.index(viv[janela[-1][0]]), palavras.index(viv[cont[m][0]])
                parou = any(palavras[t + 1]["ini"] - palavras[t]["fim"] >= 1.5 for t in range(k0, k1)) or \
                    any(viv[janela[0][0]]["ini"] < x <= palavras[k1]["ini"] for x in emendas)
                fortes = parou
            if fortes and (len(comuns) >= 4 or (perto and len(comuns) >= 3 and mesma_ordem)):
                # longe (mais de 40 s), a frase regravada volta quase inteira. Se só as
                # palavras do assunto voltam ("pele", "lábio", "glow" num vídeo de produto, a
                # abertura retomada no fim), o resto da frase fica sem par e ela é fala boa
                if not perto:
                    fr = [w for k, w in cont if nfrase[k] == nfrase[janela[0][0]] and w not in genericas] or ["?"]
                    adiante = {w for _, w in cont[m:m + len(fr) + 6]}
                    if sum(1 for w in fr if w in adiante) < 0.6 * len(fr):
                        continue
                # marca só até o fim da frase onde a janela começa: a frase seguinte pode
                # ser outra tomada (o começo do próximo arquivo)
                ultima_frase = nfrase[janela[0][0]]
                marcar.update(k for k in range(janela[0][0], janela[-1][0] + 1) if nfrase[k] <= ultima_frase)
                break
    grupo = []
    for k in sorted(marcar) + [None]:
        if k is not None and grupo and k == grupo[-1] + 1:
            grupo.append(k)
            continue
        if len(grupo) >= 4:
            trecho = viv[grupo[0]:grupo[-1] + 1]
            if any([_marcar(p, MOTIVO) for p in trecho]):
                achados.append((MOTIVO, trecho[0]["i"], trecho[-1]["i"], " ".join(p["t"] for p in trecho)))
        grupo = [k] if k is not None else []

    # 6. murmúrio de correção ("não, não, não", "peraí, de novo") e palavra solta entre
    #    pausas longas ("Agora," sozinho): não é conteúdo
    _regra[0] = 6
    vivas = [p for p in palavras if not p.get("cortada")]
    for n, fa in enumerate(frases):
        if any(p.get("cortada") for p in fa):
            continue
        ta = [_norm(p["t"]) for p in fa]
        antes = fa[0]["ini"] - frases[n - 1][-1]["fim"] if n else 9
        depois = frases[n + 1][0]["ini"] - fa[-1]["fim"] if n + 1 < len(frases) else 9
        murmurio = ta and all(x in MURMURIO for x in ta) and len(ta) <= 6
        # a pausa tem que ser silêncio de verdade: se o vão é uma tentativa que já saiu
        # ("vamos | para transformar os, | para transformar os seus"), a palavra faz parte da frase
        pos = palavras.index(fa[0]), palavras.index(fa[-1])
        colada = (pos[0] > 0 and palavras[pos[0] - 1].get("cortada") and fa[0]["ini"] - palavras[pos[0] - 1]["fim"] < 0.8) or \
                 (pos[1] + 1 < len(palavras) and palavras[pos[1] + 1].get("cortada") and palavras[pos[1] + 1]["ini"] - fa[-1]["fim"] < 0.8)
        solta = len(fa) == 1 and not FIM_FRASE.search(fa[0]["t"]) and antes > 0.8 and depois > 0.8 and not colada
        if murmurio or solta:
            if any([_marcar(p, MOTIVO) for p in fa]):
                achados.append((MOTIVO, fa[0]["i"], fa[-1]["i"], " ".join(p["t"] for p in fa)))

    # 8. muleta solta no começo do take ("E... tem uma técnica", "Aí... o ideal"): primeira
    #    palavra depois de um intervalo (outro take), separada da frase por uma pausa
    _regra[0] = 8
    vivas = [p for p in palavras if not p.get("cortada")]
    for k, p in enumerate(vivas[:-1]):
        comeco = k == 0 or p["ini"] - vivas[k - 1]["fim"] > 0.9
        if not comeco or _norm(p["t"]) not in MULETAS_INICIO:
            continue
        prox = vivas[k + 1]
        pausa = prox["ini"] - p["fim"]
        if energia:
            from . import energia as EN
            pausa = max(pausa, _maior_silencio(EN, energia, p["ini"], prox["ini"] + 0.05))
        if pausa >= 0.25 or LARGADA.search(p["t"]):
            if _marcar(p, MOTIVO):
                achados.append((MOTIVO, p["i"], p["i"], p["t"] + " (muleta no começo do take)"))

    # 10. bastidor: "Deixa eu pensar o que eu vou falar", "peraí, vou de novo"
    _regra[0] = 10
    for fa in frases:
        texto = " ".join(p["t"] for p in fa)
        if len(fa) <= 12 and BASTIDOR.search(texto) and not any(p.get("cortada") for p in fa):
            if any([_marcar(p, MOTIVO) for p in fa]):
                achados.append((MOTIVO, fa[0]["i"], fa[-1]["i"], texto + " (bastidor)"))

    # 11. a mesma chamada final gravada em versões diferentes, uma atrás da outra ("E você,
    #     o que faria diferente?" / "E você, como acha que vai ser?"): fica a última
    _regra[0] = 11
    vivas_f = [f for f in frases if not all(p.get("cortada") for p in f)]
    fim_fala = vivas_f[-1][-1]["fim"] if vivas_f else 0
    corrida = []
    for f in vivas_f + [None]:
        eh = f is not None and len(f) <= 16 and f[0]["ini"] >= 0.6 * fim_fala and \
            CHAMADA.search(" ".join(p["t"] for p in f)) and \
            (not corrida or (f[0]["ini"] - corrida[-1][-1]["fim"] <= 3.0 and
                             len(set(conteudo(f)) & set(conteudo(corrida[-1]))) >= 2))
        if eh:
            corrida.append(f)
            continue
        for g in corrida[:-1]:
            if any([_marcar(p, MOTIVO) for p in g if not p.get("cortada")]):
                achados.append((MOTIVO, g[0]["i"], g[-1]["i"], " ".join(p["t"] for p in g) + " (outra versão da chamada final)"))
        corrida = [f] if f is not None and len(f) <= 16 and f[0]["ini"] >= 0.6 * fim_fala and \
            CHAMADA.search(" ".join(p["t"] for p in f)) else []

    # 9. frase refeita logo em seguida: 70% das palavras de conteúdo voltam na próxima
    _regra[0] = 9
    for fa, fb in zip(frases, frases[1:]):
        ca, cb = conteudo(fa), set(conteudo(fb))
        if len(ca) < 3 or fb[0]["ini"] - fa[-1]["fim"] > 6 or fa[-1]["t"].strip().endswith("?"):
            continue
        volta = sum(1 for x in ca if x in cb) / len(ca)
        if volta >= 0.7 and len(fa) <= len(fb) + 3:
            if any([_marcar(p, MOTIVO) for p in fa]):
                achados.append((MOTIVO, fa[0]["i"], fa[-1]["i"], " ".join(p["t"] for p in fa)))
    return achados


def desfazer(palavras):
    n = 0
    for p in palavras:
        if p.get("origem") == "auto" and p.get("motivo") in (MOTIVO, MOTIVO_GAGUEJO):
            p.update(cortada=False)
            p.pop("motivo", None)
            p.pop("origem", None)
            p.pop("regra", None)
            if p.get("tempo_orig"):
                p["ini"], p["fim"] = p.pop("tempo_orig")
            n += 1
    return n


def revisar(palavras):
    """Texto que ficou, frase por frase, com o que parece erro marcado pra revisão.
    Devolve linhas prontas pra imprimir."""
    vivas = [p for p in palavras if not p.get("cortada")]
    frases, atual = [], []
    for k, p in enumerate(vivas):
        atual.append(p)
        prox = vivas[k + 1] if k + 1 < len(vivas) else None
        if QUEBRA.search(p["t"]) or prox is None or prox["ini"] - p["fim"] > 0.9:
            frases.append(atual)
            atual = []
    linhas = []
    conteudo = lambda f: [x for x in (_norm(p["t"]) for p in f) if x and x not in PEQUENAS]
    for n, f in enumerate(frases):
        tok = [_norm(p["t"]) for p in f]
        avisos = []
        # começo igual ao de uma das 2 frases anteriores
        for ant in frases[max(0, n - 2):n]:
            ta = [_norm(p["t"]) for p in ant]
            k = 0
            while k < min(len(ta), len(tok)) and ta[k] == tok[k]:
                k += 1
            if k >= 2 and any(x not in PEQUENAS for x in tok[:k]):
                avisos.append(f"começa igual a uma frase anterior ({' '.join(tok[:k])})")
        # parecida com uma frase que vem depois (até 2 min): pode ser a mesma frase refeita
        ca = conteudo(f)
        if len(ca) >= 2:
            for m, fb in enumerate(frases[n + 1:], n + 1):
                if fb[0]["ini"] - f[-1]["fim"] > 120:
                    break
                cb = set(conteudo(fb))
                volta = sum(1 for x in ca if x in cb) / len(ca)
                if volta >= 0.5:
                    qual = "na frase seguinte" if m == n + 1 else f"na frase [{fb[0]['i']}-{fb[-1]['i']}]"
                    avisos.append(f"{int(volta * 100)}% das palavras voltam {qual}: pode ser a mesma frase refeita")
                    break
        # frase que termina sem ponto e com pausa: pode ser tentativa abandonada
        prox = frases[n + 1][0] if n + 1 < len(frases) else None
        if prox is not None and not FIM_FRASE.search(f[-1]["t"]) and prox["ini"] - f[-1]["fim"] > 0.9 and len(f) <= 12:
            avisos.append("termina no meio, seguida de pausa")
        # palavra repetida perto, dentro da frase
        for a in range(len(tok)):
            for b in range(a + 1, min(len(tok), a + 4)):
                if tok[a] and tok[a] == tok[b] and tok[a] not in PEQUENAS and tok[a] not in ENFASE:
                    avisos.append(f"'{f[a]['t']}' repetida ({f[a]['i']} e {f[b]['i']})")
        # palavra que o reconhecimento entendeu mal (fala embolada ou errada)
        inseguras = [f"{p['i']}:{p['t']}" for p in f if p.get("prob", 1) < 0.45]
        if inseguras:
            avisos.append("palavras inseguras " + ", ".join(inseguras))
        marca = "  ⚠ " + " · ".join(dict.fromkeys(avisos)) if avisos else ""
        linhas.append(f"[{f[0]['i']}-{f[-1]['i']}] " + " ".join(p["t"] for p in f) + marca)
    return linhas
