"""Linha de comando do Seu Editor. É por aqui que o Claude mexe no projeto.

Uso: python -m motor.cli <comando> ...   (rodar de dentro da pasta da skill)

Comandos:
  tomadas PROJETO [GRUPO TOMADA]           frases gravadas mais de uma vez; troca a tomada que fica
  novo VIDEO [VIDEO...] [--nome N] [--narracao AUDIO] [--ordem dada|nome|data] [--todos]
                                            cria o projeto: um ou vários arquivos, pasta ou link
  arquivos PROJETO                          lista os arquivos do projeto na linha do tempo
  arquivo-modo PROJETO N fala|imagem [--manter INICIO DURACAO]   clipe com fala ou só de imagem
  preencher PROJETO [--cada 2] [--modo tela|metade]   cobre o vídeo com os insertos (narração)
  achar-video [parte do nome]               acha o vídeo quando a pessoa não diz onde está
  transcrever PROJETO [--modelo M]          transcreve com o tempo de cada palavra
  servir PROJETO [--porta P] [--nao-abrir]  abre a interface no navegador
  texto PROJETO                             mostra a transcrição numerada
  cortar PROJETO 12-18 25 [--motivo M]      corta palavras (intervalos de índices)
  manter PROJETO 12-18                      desfaz o corte dessas palavras
  destacar PROJETO 30 41-42 [--remover]     marca palavras de destaque na legenda
  gancho PROJETO "texto" [--duracao 3]      define o gancho escrito do início
  sugerir PROJETO "gancho 1" "gancho 2"...  deixa sugestões de gancho na interface
  insertos PROJETO                          lista as fotos e vídeos da pasta insertos/
  buscar-insertos PROJETO LINK_OU_PASTA     traz insertos do Google Drive, Dropbox, link ou pasta
  camada PROJETO '{"tipo": ...}'            cria ou atualiza uma camada (JSON, veja o SKILL.md)
  camadas PROJETO                           lista as camadas com id, tipo e tempo
  remover PROJETO ID [ID...]                apaga camadas
  legenda PROJETO '{"cor": ...}'            muda o visual da legenda (JSON parcial)
  estilo PROJETO cool|star|basic|glow [--destaque ID] [--texto ID]
  fontes                                    lista as fontes disponíveis (ids)
  fonte "Nome no Google Fonts" | arquivo.ttf [--nome N]   instala uma fonte nova
  cor PROJETO [--auto] [--filtro quente] [--brilho 0.05] [--contraste 1.1] ...
  trilha PROJETO musica.mp3 [--volume 0.14] [--sem-abaixar]   música de fundo (arquivo em insertos/)
  cortar-tempo PROJETO 12.5 14.2 [--desfazer]   corta um trecho por tempo do vídeo original
  receitas                                  lista os jeitos de editar salvos
  receita-aplicar PROJETO "nome"            aplica uma receita e mostra as regras dela
  receita-salvar "nome" [--projeto P] [--descricao D] [--regras R]   cria ou atualiza
  receita-ver "nome"                        mostra a receita inteira
  ajustar PROJETO [--ritmo R] [--posicao 0.64] [--enquadramento ajustar] ...
  status PROJETO "mensagem" [--livre]       mostra o que o Claude está fazendo
  resumo PROJETO                            números do projeto
  exportar PROJETO [--previa]               gera o mp4
"""

import argparse
import json
import os
import re
import shutil
import sys

if __package__ in (None, ""):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    __package__ = "motor"

from . import estilos as E          # noqa: E402
from . import plano as PL           # noqa: E402
from . import projeto as P          # noqa: E402


def dados_dir():
    return P.dados_dir()


def marca_global():
    try:
        with open(os.path.join(dados_dir(), "marca.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def intervalos(itens, total):
    idx = set()
    for item in itens:
        for parte in str(item).split(","):
            parte = parte.strip()
            if not parte:
                continue
            m = re.fullmatch(r"(\d+)\s*-\s*(\d+)", parte)
            if m:
                a, b = sorted((int(m.group(1)), int(m.group(2))))
                idx.update(range(a, b + 1))
            else:
                idx.add(int(parte))
    return sorted(i for i in idx if 0 <= i < total)


def fmt_tempo(t):
    m, s = divmod(t, 60)
    return f"{int(m)}:{s:04.1f}"


def _expandir(origem, todos_do_link=False):
    """Um caminho, uma pasta ou um link vira uma lista de arquivos de mídia (e extras pros insertos)."""
    from . import buscar as B
    origem = os.path.expanduser(origem)
    if not os.path.exists(origem) and re.match(r"https?://", origem):
        destino = os.path.join(os.path.expanduser("~"), "Downloads", "seu-editor")
        print("baixando do link...", file=sys.stderr)
        principal, extras = B.baixar_video(origem, destino, log=lambda m: print(m, file=sys.stderr))
        if todos_do_link:
            return sorted([principal] + extras), []
        return [principal], extras
    if os.path.isdir(origem):
        midias = [os.path.join(origem, n) for n in os.listdir(origem)
                  if n.lower().endswith(P.EXT_VIDEO + P.EXT_AUDIO) and not n.startswith(".")]
        # pasta de vlog: na ordem em que foi gravado
        return sorted(midias, key=lambda c: (os.stat(c).st_birthtime if hasattr(os.stat(c), "st_birthtime")
                                             else os.path.getmtime(c))), []
    if not os.path.exists(origem):
        sys.exit(f"arquivo não encontrado: {origem}")
    return [origem], []


def cmd_novo(a):
    arquivos, extras = [], []
    for v in a.videos:
        lista, ex = _expandir(v, a.todos)
        arquivos += lista
        extras += ex
    if a.narracao:
        # vídeo narrado: a voz é a linha do tempo; os vídeos e fotos viram insertos
        narr = []
        for v in a.narracao:
            narr += _expandir(v)[0]
        extras += arquivos
        arquivos = narr
    if a.ordem == "nome":
        arquivos.sort(key=lambda c: os.path.basename(c).lower())
    elif a.ordem == "data":
        arquivos.sort(key=os.path.getmtime)
    if not arquivos:
        sys.exit("nenhum vídeo ou áudio encontrado")
    nome = a.nome or os.path.splitext(os.path.basename(arquivos[0]))[0]
    base = a.base or os.path.join(os.getcwd(), "seu-editor")
    pasta = os.path.join(base, re.sub(r"[^\w\-]+", "-", nome.lower()).strip("-") or "video")
    sufixo, original = 2, pasta
    while os.path.exists(pasta):
        pasta = f"{original}-{sufixo}"
        sufixo += 1
    os.makedirs(pasta)
    proj = P.projeto_padrao(arquivos, nome, marca_global())
    if a.narracao:
        proj["ajustes"]["zoom_cortes"]["ativo"] = False
        # legenda do narrado: palavra por palavra, empilhada, limpando a cada troca de imagem
        proj["legenda"]["visual"]["formato"] = "empilhada"
        # narração gravada em vídeo (celular, Drive): vale só o som, a imagem vem dos insertos
        for arq in proj["arquivos"]:
            arq["tipo"] = "audio"
            arq["modo"] = "fala"
    P.salvar(pasta, proj)
    if extras:
        os.makedirs(os.path.join(pasta, "insertos"), exist_ok=True)
        for v in extras:
            destino = os.path.join(pasta, "insertos", os.path.basename(v))
            (shutil.move if "seu-editor" in v else shutil.copy)(v, destino)
        print(f"{len(extras)} arquivos foram pra insertos/", file=sys.stderr)
    if P.precisa_proxy(proj):
        P.escrever_estado(pasta, tarefa="preparando", mensagem="juntando os arquivos pra prévia")
        P.gerar_proxy(pasta, proj, aviso=lambda m: print(m, file=sys.stderr))
        P.salvar(pasta, proj)
    P.escrever_estado(pasta, mensagem="projeto criado", tarefa=None)
    if len(proj["arquivos"]) > 1:
        print(f"{len(proj['arquivos'])} arquivos na linha do tempo ({proj['info']['duracao']:.0f}s)", file=sys.stderr)
    print(pasta)


def cmd_arquivos(a):
    proj = P.carregar(a.projeto)
    for n, x in enumerate(proj.get("arquivos") or [], 1):
        m = x.get("manter")
        extra = f" mantém {m[0]:.1f}-{m[1]:.1f}s" if (x.get("modo") == "imagem" and m) else ""
        print(f"{n:2}. {x['nome']:30} {x['tipo']:5} {fmt_tempo(x['ini'])}-{fmt_tempo(x['fim'])} "
              f"({x['fim'] - x['ini']:.1f}s)  {x.get('modo', 'fala')}{extra}")


def cmd_arquivo_modo(a):
    proj = P.carregar(a.projeto)
    x = proj["arquivos"][a.numero - 1]
    x["modo"] = a.modo
    x["modo_manual"] = True
    if a.manter:
        x["manter"] = [a.manter[0], a.manter[0] + a.manter[1]]
    P.salvar(a.projeto, proj)
    print(f"{x['nome']}: {a.modo}")


def cmd_preencher(a):
    """Cobre a linha do tempo com os insertos, um depois do outro, cada um entrando no começo de uma
    palavra (bom pra vídeo narrado e pra trechos de prova)."""
    import random
    from .servidor import listar_insertos
    proj = P.carregar(a.projeto)
    plano = PL.montar_plano(proj)
    itens = [i for i in listar_insertos(a.projeto) if i["tipo"] in ("imagem", "video")]
    if not itens:
        sys.exit("nenhum inserto em insertos/")
    palavras = [w for b in plano["blocos"] for w in b["palavras"]]
    total = plano["duracao_saida"]
    t, k, criadas = a.de, 0, 0
    fim_total = a.ate or total
    anterior, fim_anterior = None, t
    duracoes, posicao_clip = {}, {}
    while t < fim_total - 0.05:
        alvo = min(palavras, key=lambda w: abs(w["ini_out"] - t)) if palavras else None
        ini, ancora = t, None
        if criadas and alvo is not None and abs(alvo["ini_out"] - t) < 0.6 and alvo["ini_out"] < fim_total - 0.3:
            ini, ancora = alvo["ini_out"], alvo["i"]
        dur = min(a.cada, fim_total - ini)
        if fim_total - (ini + dur) < 0.8:   # não deixa sobrar um pedacinho sem imagem no fim
            dur = fim_total - ini
        if dur < 0.3:
            break
        it = itens[k % len(itens)]
        dur_clip = 0.0
        if it["tipo"] == "video":
            dur_clip = duracoes.setdefault(it["nome"], P.sondar(os.path.join(a.projeto, "insertos", it["nome"]))["duracao"])
        c = {"id": "pre" + "".join(random.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(5)),
             "tipo": "video" if it["tipo"] == "video" else "imagem", "arquivo": it["nome"], "modo": a.modo,
             "duracao": round(dur + (0.15 if ini + dur < fim_total - 0.05 else 0), 2),   # leve sobreposição na emenda
             "movimento": "aproxima", "entrada": "nenhuma"}
        if dur_clip:
            # o mesmo clipe usado de novo continua de onde parou, sem repetir a mesma imagem
            ini_clip = posicao_clip.get(it["nome"], 0.0)
            if ini_clip + dur > dur_clip - 0.1:
                ini_clip = 0.0
            c["inicio_clip"] = round(ini_clip, 2)
            posicao_clip[it["nome"]] = ini_clip + dur
        if ancora is not None:
            c["palavra"] = ancora
        else:
            c["ini"] = round(ini, 2)
        if anterior is not None and ini > fim_anterior + 0.01:
            anterior["duracao"] = round(anterior["duracao"] + ini - fim_anterior, 2)   # sem buraco entre as imagens
        proj.setdefault("camadas", []).append(c)
        anterior, fim_anterior = c, ini + dur
        criadas += 1
        k += 1
        t = max(ini + dur, t + 0.3)   # sempre anda pra frente
    P.salvar(a.projeto, proj)
    print(f"{criadas} insertos colocados, {a.cada:.1f}s cada")


def cmd_transcrever(a):
    from . import transcrever as T
    proj = P.carregar(a.projeto)
    if P.proxy_desatualizado(proj):
        # vídeo pesado (4K) ou vários arquivos: cópia leve antes de ouvir
        P.escrever_estado(a.projeto, tarefa="preparando", mensagem="fazendo uma cópia leve do vídeo")
        P.gerar_proxy(a.projeto, proj, aviso=lambda m: print(m, file=sys.stderr))
        P.salvar(a.projeto, proj)
    modelos = os.path.join(dados_dir(), "modelos")
    T.transcrever(a.projeto, modelo=a.modelo, dir_modelos=modelos)
    proj = P.carregar(a.projeto)
    print(f"{len(proj['palavras'])} palavras transcritas")


def cmd_servir(a):
    from . import servidor
    proj = P.carregar(a.projeto)
    if proj.get("palavras") and not (proj.get("energia_arquivo") and os.path.exists(proj["energia_arquivo"])):
        try:
            from . import energia as EN
            EN.calcular(a.projeto, proj)
            P.salvar(a.projeto, proj)
        except Exception as e:
            print(f"sem energia do áudio: {e}", file=sys.stderr)
    if P.proxy_desatualizado(proj):
        P.escrever_estado(a.projeto, tarefa="preparando", mensagem="juntando os arquivos pra prévia")
        P.gerar_proxy(a.projeto, proj, aviso=lambda m: print(m, file=sys.stderr))
        P.salvar(a.projeto, proj)
        P.escrever_estado(a.projeto, tarefa=None, mensagem="prévia pronta")
    servidor.servir(a.projeto, porta=a.porta, abrir=not a.nao_abrir, dados=dados_dir())


def cmd_texto(a):
    proj = P.carregar(a.projeto)
    pal = proj["palavras"]
    if not pal:
        print("(sem transcrição ainda)")
        return
    arqs = proj.get("arquivos") or []
    atual_arq = None
    linha = []
    for k, p in enumerate(pal):
        if len(arqs) > 1:
            na = next((n for n, x in enumerate(arqs) if x["ini"] <= p["ini"] < x["fim"]), None)
            if na is not None and na != atual_arq:
                if linha:
                    print(" ".join(linha)); linha = []
                x = arqs[na]
                print(f"\n── arquivo {na + 1}: {x['nome']} ({x.get('modo', 'fala')}) ──")
                atual_arq = na
        if k and p["ini"] - pal[k - 1]["fim"] > 0.6:
            print(" ".join(linha))
            print(f"   [pausa {p['ini'] - pal[k - 1]['fim']:.1f}s]")
            linha = []
        if not linha:
            linha.append(f"({fmt_tempo(p['ini'])})")
        t = p["t"]
        if p.get("cortada"):
            t = f"~{t}~"
        if p.get("destaque"):
            t = f"*{t}*"
        linha.append(f"{p['i']}:{t}")
    print(" ".join(linha))
    print("\nlegenda: ~cortada~  *destaque*  (m:ss) início da linha no vídeo original")


def _editar_palavras(a, campo, valor, motivo=None):
    proj = P.carregar(a.projeto)
    idx = intervalos(a.indices, len(proj["palavras"]))
    for i in idx:
        p = proj["palavras"][i]
        p[campo] = valor
        if campo == "cortada":
            if valor:
                p["motivo"] = motivo or "claude"
                p["origem"] = "claude"
            else:
                p.pop("motivo", None)
                p["origem"] = "claude"
    P.salvar(a.projeto, proj)
    return idx


def cmd_cortar(a):
    idx = _editar_palavras(a, "cortada", True, a.motivo)
    print(f"{len(idx)} palavras cortadas ({a.motivo})")


def cmd_manter(a):
    idx = _editar_palavras(a, "cortada", False)
    print(f"{len(idx)} palavras de volta")


def cmd_destacar(a):
    idx = _editar_palavras(a, "destaque", not a.remover)
    print(f"{len(idx)} palavras {'sem' if a.remover else 'com'} destaque")


def cmd_gancho(a):
    from . import estilos as E
    proj = P.carregar(a.projeto)
    g = proj["gancho"]
    if a.modelo:
        E.aplicar_modelo_gancho(g, a.modelo)
    g.update(ativo=bool(a.texto.strip()) or g.get("modelo") == "palavras", texto=a.texto.strip())
    if a.linha is not None:
        g["linha_pequena"] = a.linha
    if a.etiqueta is not None:
        g["etiqueta"] = a.etiqueta
    if a.imagens is not None:
        g["imagens"] = [os.path.basename(x) for x in a.imagens]
    if a.icones is not None:
        g["icones"] = a.icones
    if a.cor_icones:
        g["cor_icones"] = a.cor_icones
    if a.legenda_junto:
        g["legenda_junto"] = True
    if a.imagens_atras:
        g["imagens_atras"] = True
    if a.posicao is not None:
        g["posicao"] = a.posicao
    if a.duracao:
        g["duracao"] = a.duracao
    P.salvar(a.projeto, proj)
    print("gancho definido")


def cmd_sugerir(a):
    proj = P.carregar(a.projeto)
    proj.setdefault("sugestoes", {})["ganchos"] = [t.strip() for t in a.textos if t.strip()]
    P.salvar(a.projeto, proj)
    print(f"{len(proj['sugestoes']['ganchos'])} sugestões de gancho na interface")


def _ler_json(texto):
    try:
        d = json.loads(texto)
    except ValueError as e:
        sys.exit(f"JSON inválido: {e}")
    if not isinstance(d, dict):
        sys.exit("o JSON precisa ser um objeto {...}")
    return d


def cmd_insertos(a):
    from .servidor import listar_insertos
    itens = listar_insertos(a.projeto)
    if not itens:
        print("(nenhum arquivo em insertos/. Peça pra pessoa arrastar fotos e vídeos na aba camadas,"
              " ou copie os arquivos pra " + os.path.join(a.projeto, "insertos") + ")")
    for it in itens:
        caminho = os.path.join(a.projeto, "insertos", it["nome"])
        extra = ""
        if it["tipo"] == "video":
            extra = f" · {P.sondar_video(caminho)['duracao']:.1f}s"
        print(f"{it['tipo']:7} {it['nome']}{extra}  ->  {caminho}")


def cmd_camada(a):
    import random
    proj = P.carregar(a.projeto)
    c = _ler_json(a.json)
    lista = proj.setdefault("camadas", [])
    existente = next((x for x in lista if x.get("id") and x.get("id") == c.get("id")), None)
    if existente:
        for k, v in c.items():
            if v is None:
                existente.pop(k, None)
            else:
                existente[k] = v
        c = existente
    else:
        if c.get("tipo") not in ("impacto", "imagem", "video", "desenho", "texto", "efeito", "som", "cascata"):
            sys.exit("tipo precisa ser impacto, imagem, video, desenho, texto, cascata, efeito ou som")
        c.setdefault("id", c["tipo"][:3] + "".join(random.choice("abcdefghijkmnpqrstuvwxyz23456789") for _ in range(5)))
        if c.get("palavra") is None and c.get("ini") is None:
            c["ini"] = 0
        lista.append(c)
    P.salvar(a.projeto, proj)
    print(c["id"])


def cmd_camadas(a):
    proj = P.carregar(a.projeto)
    plano = PL.montar_plano(proj)
    if not plano["camadas"]:
        print("(nenhuma camada)")
    for c in plano["camadas"]:
        desc = c.get("texto") or c.get("arquivo") or c.get("forma") or ""
        ancora = f"palavra {c['palavra']}" if c.get("palavra") is not None else f"{c.get('ini', 0)}s"
        print(f"{c['id']:10} {c['tipo']:8} {fmt_tempo(c['ini_out'])}-{fmt_tempo(c['fim_out'])} ({ancora})  {desc}")


def cmd_remover(a):
    proj = P.carregar(a.projeto)
    antes = len(proj.get("camadas", []))
    proj["camadas"] = [c for c in proj.get("camadas", []) if c.get("id") not in set(a.ids)]
    proj["titulos"] = []
    P.salvar(a.projeto, proj)
    print(f"{antes - len(proj['camadas'])} camadas removidas")


def cmd_legenda(a):
    proj = P.carregar(a.projeto)
    proj["legenda"]["visual"].update(_ler_json(a.json))
    P.salvar(a.projeto, proj)
    print("visual da legenda atualizado")


def cmd_fonte(a):
    from . import fontes as F
    if os.path.exists(a.nome_ou_arquivo):
        fid = F.registrar(dados_dir(), [a.nome_ou_arquivo], a.nome or os.path.splitext(os.path.basename(a.nome_ou_arquivo))[0])
    else:
        fid = F.baixar_google(dados_dir(), a.nome_ou_arquivo)
    print(fid)


def cmd_fontes(a):
    for fid, f in E.todas_as_fontes(dados_dir()).items():
        print(f"{fid:18} {f['nome']}{'  (da pessoa)' if f.get('da_pessoa') else ''}")
    print("\nestilos (dupla destaque + texto):")
    for k in E.KITS:
        print(f"  {k['id']:10} destaque={k['destaque']}  texto={k['texto']}")


def cmd_estilo(a):
    proj = P.carregar(a.projeto)
    kit = next((k for k in E.KITS if k["id"] == a.estilo), None)
    f = proj["fontes"]
    if kit:
        f.update(kit=kit["id"], destaque=kit["destaque"], texto=kit["texto"])
    if a.destaque:
        f.update(destaque=a.destaque, kit="personalizado")
    if a.texto:
        f.update(texto=a.texto, kit="personalizado")
    P.salvar(a.projeto, proj)
    print(f"destaque={f['destaque']} texto={f['texto']}")


def cmd_cor(a):
    from . import cor as C
    proj = P.carregar(a.projeto)
    c = proj["cor"]
    if a.auto:
        c.update(C.analisar(P.midia_previa(proj)), auto=True)
    if a.sem_auto:
        c["auto"] = False
    if a.filtro:
        c["look"] = C.APELIDOS.get(a.filtro, a.filtro)
    if a.intensidade is not None:
        c["intensidade"] = a.intensidade
    if a.nitidez is not None:
        c["nitidez"] = a.nitidez
    for campo in ("brilho", "contraste", "saturacao", "temperatura"):
        v = getattr(a, campo)
        if v is not None:
            c[campo] = v
    P.salvar(a.projeto, proj)
    print(json.dumps(c, ensure_ascii=False))


def cmd_trilha(a):
    proj = P.carregar(a.projeto)
    t = proj["trilha"]
    if a.arquivo is not None:
        t["arquivo"] = a.arquivo or None
    if a.volume is not None:
        t["volume"] = a.volume
    if a.sem_abaixar:
        t["abaixar_na_fala"] = False
    P.salvar(a.projeto, proj)
    print(json.dumps(t, ensure_ascii=False))


def cmd_cortar_tempo(a):
    proj = P.carregar(a.projeto)
    lista = proj.setdefault("cortes_tempo", [])
    if a.desfazer:
        proj["cortes_tempo"] = [c for c in lista if not (c["ini"] <= a.ini <= c["fim"])]
    else:
        lista.append({"ini": a.ini, "fim": a.fim})
        for p in proj["palavras"]:
            meio = (p["ini"] + p["fim"]) / 2
            if a.ini <= meio <= a.fim and not p.get("cortada"):
                p.update(cortada=True, motivo="linha do tempo", origem="claude")
    P.salvar(a.projeto, proj)
    print(f"{len(proj['cortes_tempo'])} trechos cortados por tempo")


def cmd_buscar_insertos(a):
    from . import buscar as B
    trazidos = B.buscar(a.projeto, a.origem, log=lambda m: print(m, file=sys.stderr))
    print(f"{len(trazidos)} arquivos em insertos/: " + ", ".join(trazidos))


def cmd_achar_video(a):
    """Acha vídeos quando a pessoa não diz o caminho: os mais recentes ou pelo nome."""
    import glob
    casa = os.path.expanduser("~")
    pastas = [os.path.join(casa, p) for p in ("Downloads", "Desktop", "Movies", "Documents", "Videos",
                                                "Área de Trabalho", "Documentos", "Vídeos")]
    pastas += [os.getcwd()]
    exts = (".mp4", ".mov", ".m4v", ".webm", ".avi", ".mkv")
    achados = {}
    for base in pastas:
        if not os.path.isdir(base):
            continue
        for raiz, dirs, arquivos in os.walk(base):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("CapCut", "Library", "seu-editor", "node_modules")]
            if raiz.count(os.sep) - base.count(os.sep) > 3:
                dirs[:] = []
            for nome in arquivos:
                if nome.lower().endswith(exts) and not nome.startswith("."):
                    caminho = os.path.join(raiz, nome)
                    try:
                        achados[caminho] = os.path.getmtime(caminho)
                    except OSError:
                        pass
    lista = sorted(achados.items(), key=lambda x: -x[1])
    if a.nome:
        termos = [t for t in re.split(r"\W+", a.nome.lower()) if t]
        lista = [x for x in lista if all(t in os.path.basename(x[0]).lower() for t in termos)] or \
                [x for x in lista if any(t in os.path.basename(x[0]).lower() for t in termos)]
    import time as _t
    for caminho, quando in lista[:a.quantos]:
        dur = P.sondar_video(caminho)["duracao"]
        print(f"{_t.strftime('%d/%m %H:%M', _t.localtime(quando))}  {dur:5.0f}s  {caminho}")
    if not lista:
        print("(nenhum vídeo encontrado)")


def cmd_receitas(a):
    from . import receitas as R
    itens = R.listar(dados_dir())
    if not itens:
        print("(nenhuma receita salva ainda)")
    for r in itens:
        print(f"- {r['nome']}: {r['descricao'] or '(sem descrição)'}")


def cmd_receita_ver(a):
    from . import receitas as R
    print(json.dumps(R.ler(dados_dir(), a.nome), ensure_ascii=False, indent=1))


def cmd_receita_salvar(a):
    from . import receitas as R
    proj = None if a.sem_visual or not a.projeto else P.carregar(a.projeto)
    rid = R.salvar(dados_dir(), a.nome, proj, a.descricao or "", a.regras or "")
    print(f"receita salva: {rid}")


def cmd_receita_aplicar(a):
    from . import receitas as R
    r = R.ler(dados_dir(), a.nome)
    proj = R.aplicar(P.carregar(a.projeto), r)
    P.salvar(a.projeto, proj)
    print(f"receita '{r['nome']}' aplicada (fontes, legenda, gancho, ritmo, cor e formato).")
    if proj["cor"].get("auto_pendente"):
        print("a receita usa correção de cor automática: rode `cor PROJETO --auto` neste vídeo.")
    if r.get("regras"):
        print("\nREGRAS DESTA RECEITA (siga ao montar cortes, destaques, gancho e camadas):\n" + r["regras"])


def cmd_ajustar(a):
    proj = P.carregar(a.projeto)
    if a.ritmo:
        proj["ajustes"]["ritmo"] = a.ritmo
        proj["ajustes"].update(P.RITMOS[a.ritmo])
    if a.pausa_max is not None:
        proj["ajustes"].update(pausa_max=a.pausa_max, ritmo="personalizado")
    if a.folga is not None:
        proj["ajustes"].update(folga=a.folga, ritmo="personalizado")
    if a.posicao is not None:
        proj["legenda"]["posicao"] = a.posicao
    if a.velocidade is not None:
        proj["ajustes"]["velocidade"] = a.velocidade
    if a.zoom_cortes is not None:
        zc = proj["ajustes"].setdefault("zoom_cortes", {"ativo": True, "intensidade": 1.3, "frequencia": 0.35})
        zc["ativo"] = a.zoom_cortes > 1.001
        if zc["ativo"]:
            zc["intensidade"] = a.zoom_cortes
    if a.sons_auto is not None:
        proj["ajustes"]["sons_auto"] = a.sons_auto == "sim"
    if a.enquadramento:
        proj["formato"]["enquadramento"] = a.enquadramento
    if a.sem_legenda:
        proj["legenda"]["ativa"] = False
    P.salvar(a.projeto, proj)
    print("ajustes salvos")


def cmd_regravacoes(a):
    from . import regravacoes as R
    proj = P.carregar(a.projeto)
    pal = proj["palavras"]
    if a.desfazer:
        print(f"{R.desfazer(pal)} palavras voltaram")
    else:
        if a.refazer:
            R.desfazer(pal)
            # devolve palavra que a regra antiga de hesitação cortou por engano ("um")
            from .transcrever import HESITACAO, normalizar
            for p in pal:
                if p.get("motivo") == "hesitação" and p.get("origem") == "auto" and not HESITACAO.match(normalizar(p["t"])):
                    p.update(cortada=False); p.pop("motivo", None); p.pop("origem", None)
        from . import energia as EN
        achados = R.detectar(pal, energia=EN.carregar(proj), arquivos=proj.get("arquivos"))
        for motivo, i, f, txt in achados:
            print(f"{motivo:11} {i}-{f}: {txt}")
        marcadas = [(p.get("motivo"), p["i"]) for p in pal if p.get("origem") == "auto" and p.get("motivo") in (R.MOTIVO, R.MOTIVO_GAGUEJO)]
        if not achados:
            print("nenhuma regravação nova." + (f" ({len(marcadas)} palavras já marcadas)" if marcadas else ""))
    P.salvar(a.projeto, proj)


def cmd_entregar(a):
    from . import revisao as R
    R.entregar(a.projeto)
    print("vez da pessoa: ela confere na interface, confirma e avisa no chat")


def cmd_revisao(a):
    from . import revisao as R
    e = P.ler_estado(a.projeto)
    if not e.get("confirmado"):
        print("(ela ainda não clicou em confirmar alterações na interface; o resumo abaixo é do que mudou até agora)")
    print(R.resumo(a.projeto, e.get("recado")))
    R.entregar(a.projeto) if a.nova_rodada else None


def cmd_tipo(a):
    from . import estilos as E
    if a.tipo not in E.TIPOS:
        sys.exit("tipos: " + ", ".join(f"{k} ({v['nome']})" for k, v in E.TIPOS.items()))
    proj = P.carregar(a.projeto)
    if not proj.get("movimento_arquivo") or not os.path.exists(proj["movimento_arquivo"]):
        try:   # projeto transcrito antes da medida de movimento existir
            from . import movimento as MV
            MV.calcular(a.projeto, proj)
        except Exception as e:
            print(f"sem medida de movimento: {e}", file=sys.stderr)
    t = E.aplicar_tipo(proj, a.tipo)
    P.salvar(a.projeto, proj)
    aj = proj["ajustes"]
    fala = f" (fala a {aj['silabas_s']} sílabas/s)" if aj.get("silabas_s") else ""
    print(f"tipo {a.tipo}: {t['nome']} · {aj['velocidade']}x{fala} · ritmo {t['ritmo']} · "
          f"zoom {t['zoom'] or 'sem'} · legenda {t['legenda']} · sons {'sim' if t['sons'] else 'não'}")
    print("leia referencias/estilo-domi.md, seção do tipo, antes de montar textos e insertos")


def cmd_capcut(a):
    from . import capcut as CC
    r = CC.exportar(a.projeto, nome=a.nome, destino=a.destino)
    if a.abrir and not r["capcut_aberto"]:
        CC.abrir_capcut()
    print(json.dumps(r, ensure_ascii=False, indent=1))


def cmd_final(a):
    """O vídeo final que a interface exportou sozinha depois da confirmação ainda vale?"""
    e = P.ler_estado(a.projeto)
    arq = e.get("final_pronto")
    if arq and e.get("final_mtime") and abs(e["final_mtime"] - P.mtime(a.projeto)) < 0.01:
        print(f"pronto e atual: {os.path.join(a.projeto, arq)}")
    elif e.get("final_em_andamento"):
        print("exportando o final em segundo plano; espere terminar (ed status mostra o progresso)")
    else:
        print("sem final atual: o projeto mudou depois da confirmação. Rode ed exportar.")


def cmd_versao(a):
    from . import versao as V
    print(json.dumps(V.checar(dados_dir(), forcar=a.agora), ensure_ascii=False))


def cmd_sem_legenda(a):
    proj = P.carregar(a.projeto)
    idx = intervalos(a.indices, len(proj["palavras"]))
    for i in idx:
        if a.volta:
            proj["palavras"][i].pop("sem_legenda", None)
        else:
            proj["palavras"][i]["sem_legenda"] = True
    P.salvar(a.projeto, proj)
    print(f"{len(idx)} palavras " + ("voltaram pra legenda" if a.volta else "fora da legenda (continuam no vídeo)"))


def cmd_emendas(a):
    """Folha com o primeiro e o último quadro de cada trecho, pra olhar se a pessoa está
    virada, mexendo na roupa ou pegando o celular bem na emenda."""
    import subprocess
    proj = P.carregar(a.projeto)
    plano = PL.montar_plano(proj)
    midia = P.midia_previa(proj)
    pasta = os.path.join(a.projeto, "_previa", "emendas")
    os.makedirs(pasta, exist_ok=True)
    for f in os.listdir(pasta):
        os.remove(os.path.join(pasta, f))
    segs = plano["segmentos"]
    folhas = []
    por_folha = 8
    for pag in range(0, len(segs), por_folha):
        quadros = []
        for n, sg in enumerate(segs[pag:pag + por_folha], pag):
            for lado, t in (("ini", sg["ini"] + 0.04), ("fim", max(sg["ini"], sg["fim"] - 0.06))):
                arq = os.path.join(pasta, f"{n:03d}-{lado}.png")
                rotulo = f"{n} {lado} {t:.2f}s"
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", midia, "-frames:v", "1",
                                "-vf", f"scale=-2:320,drawtext=text='{rotulo}':x=6:y=6:fontsize=18:fontcolor=white:box=1:boxcolor=black@0.6",
                                arq], capture_output=True)
                if os.path.exists(arq):
                    quadros.append(arq)
        if not quadros:
            continue
        folha = os.path.join(pasta, f"folha-{pag // por_folha + 1}.png")
        entradas = sum((["-i", q] for q in quadros), [])
        cols = 4
        # 4 quadros por linha: começo e fim de 2 trechos lado a lado
        lay = []
        for k in range(len(quadros)):
            x = "+".join(["w0"] * (k % cols)) or "0"
            y = "+".join(["h0"] * (k // cols)) or "0"
            lay.append(f"{x}_{y}")
        filtro = "".join(f"[{k}:v]" for k in range(len(quadros))) + f"xstack=inputs={len(quadros)}:layout={'|'.join(lay)}:fill=black"
        if len(quadros) == 1:
            filtro = "[0:v]null"
        subprocess.run(["ffmpeg", "-v", "error", "-y", *entradas, "-filter_complex", filtro, "-frames:v", "1", folha],
                       capture_output=True)
        if os.path.exists(folha):
            folhas.append(folha)
    for f in folhas:
        print(f)
    print(f"{len(segs)} trechos; cada par é o começo (ini) e o fim (fim) de um trecho", file=sys.stderr)


def cmd_tomadas(a):
    """Lista as frases gravadas mais de uma vez; com GRUPO e TOMADA, troca a que fica."""
    from . import tomadas as TM
    proj = P.carregar(a.projeto)
    gs = TM.grupos(proj["palavras"])
    if a.grupo is not None:
        g = next((x for x in gs if x["id"] == a.grupo or x["id"] == "t" + a.grupo), None)
        if not g or not (0 <= a.tomada < len(g["tomadas"])):
            sys.exit("grupo ou tomada não existe: rode ed tomadas PROJETO pra ver a lista")
        n = TM.escolher(proj["palavras"], g, a.tomada)
        P.salvar(a.projeto, proj)
        print(f"tomada {a.tomada} no vídeo ({n} palavras mudaram)")
        return
    if not gs:
        print("nenhuma frase gravada mais de uma vez")
    for g in gs:
        print(f"grupo {g['id']}:")
        for k, t in enumerate(g["tomadas"]):
            print(f"  {k} {'*' if t['no_video'] else ' '} [{t['i_ini']}-{t['i_fim']}] {t['texto']}")


def cmd_conferir(a):
    """Reescuta o que vai pro vídeo e acha fala escondida (repetição, tentativa que o
    reconhecimento juntou). Com --corrigir, corta esses pedaços na linha do tempo."""
    from faster_whisper import decode_audio
    from . import leitor as L
    from . import recuperar as RC
    from . import transcrever as T
    proj = P.carregar(a.projeto)
    plano = PL.montar_plano(proj)
    P.escrever_estado(a.projeto, tarefa="conferindo", mensagem="reescutando o que vai pro vídeo")
    modelo = L.abrir(a.modelo, os.path.join(dados_dir(), "modelos"), log=lambda m: print(m, file=sys.stderr))
    audio = decode_audio(P.midia_previa(proj), sampling_rate=16000)
    rel = RC.conferir(modelo, audio, proj["palavras"], plano["segmentos"], T.PROMPT_BASE,
                      log=lambda m: print(m, file=sys.stderr), arquivos=proj.get("arquivos"))
    novos = []
    for ini, fim, devia, ouvi, extras in rel:
        print(f"[{ini:.2f}-{fim:.2f}]\n   devia: {devia}\n   ouvi : {ouvi}")
        for x, y, txt in extras:
            print(f"   sobra: {x:.2f}-{y:.2f} \"{txt}\"")
            # a sobra pode estar no fim do trecho anterior (repetição dos dois lados da emenda)
            novos.append({"ini": round(x - 0.03, 3), "fim": round(y + 0.03, 3), "motivo": "reescuta"})
    if a.corrigir and novos:
        proj = P.carregar(a.projeto)
        proj.setdefault("cortes_tempo", []).extend(novos)
        proj["cortes_tempo"].sort(key=lambda c: c["ini"])
        P.salvar(a.projeto, proj)
        print(f"{len(novos)} pedaços cortados na linha do tempo (motivo reescuta)")
    elif not rel:
        print("tudo confere: o que vai pro vídeo é o que está no texto")
    P.escrever_estado(a.projeto, tarefa=None, mensagem="conferência pronta")


def cmd_revisar(a):
    from . import regravacoes as R
    proj = P.carregar(a.projeto)
    linhas = R.revisar(proj["palavras"])
    for ln in linhas:
        if not a.so_avisos or "⚠" in ln:
            print(ln)
    n = sum(1 for ln in linhas if "⚠" in ln)
    from . import energia as EN
    e = EN.carregar(proj)
    if e:
        segs = PL.montar_plano(proj)["segmentos"]
        voz = [(k, sg) for k, sg in enumerate(segs) if EN.eh_voz(e, sg["ini"] - 0.02) or EN.eh_voz(e, sg["fim"] + 0.02)]
        if voz:
            print("⚠ emendas em cima de voz (ouça: pode ter ponta de palavra cortada ou resto de outra tomada): "
                  + ", ".join(f"trecho {k} ({sg['ini']:.2f}-{sg['fim']:.2f})" for k, sg in voz))
    vivas = [p for p in proj["palavras"] if not p.get("cortada")]
    if e and len(vivas) > 5:
        medias = sorted(m for m in (EN.media(e, p["ini"], p["fim"]) for p in vivas) if m is not None)
        tipica = medias[len(medias) // 2]
        ult = vivas[-1]
        m_ult = EN.media(e, max(ult["ini"], ult["fim"] - 0.25), ult["fim"])
        if m_ult is not None and m_ult < tipica - 6:
            print(f"⚠ a última palavra ({ult['i']}:{ult['t']}) sai fraca ({m_ult - tipica:+.0f} dB): procure outra tomada do fim")
    print(f"\n{len(linhas)} frases, {n} com aviso pra conferir", file=sys.stderr)


def cmd_rosto(a):
    from . import rosto
    proj = P.carregar(a.projeto)
    if a.trechos:
        from . import recorte as R
        plano = PL.montar_plano(proj)
        midia = P.midia_previa(proj)
        info = P.sondar(midia)
        lista = []
        for sg in plano["segmentos"]:
            arq = (proj.get("arquivos") or [{}])[sg.get("arq", 0)]
            if arq.get("tipo") != "video" or arq.get("modo") == "imagem":
                continue
            r = rosto.achar(midia, sg["ini"], sg["fim"], int(info.get("largura", 1080)), int(info.get("altura", 1920)), n=3)
            if r:
                # o rosto foi medido na prévia: passa pra coordenada do arquivo
                c = (proj.get("proxy_caixas") or {}).get(arq.get("id")) if proj.get("proxy") else None
                if c:
                    r = {"x": (r["x"] - c[0]) / c[2], "y": (r["y"] - c[1]) / c[3]}
                lista.append({"ini": sg["ini"], "fim": sg["fim"], "x": round(r["x"], 4), "y": round(r["y"], 4)})
        proj["rostos_trechos"] = lista
        P.salvar(a.projeto, proj)
        print(f"rosto medido em {len(lista)} de {len(plano['segmentos'])} trechos")
        return
    if a.refazer:
        for arq in proj.get("arquivos") or []:
            arq.pop("rosto", None)
    rosto.marcar_arquivos(proj, log=lambda m: print(m, file=sys.stderr))
    P.salvar(a.projeto, proj)
    for arq in proj.get("arquivos") or []:
        r = arq.get("rosto")
        print(f"{arq['nome']}: " + (f"olhos em x {r['x']:.2f}, y {r['y']:.2f}" if r else "sem rosto"))


def cmd_sons(a):
    from . import estilos as E
    disponiveis = E.sons_disponiveis(dados_dir())
    if a.projeto is None or a.listar:
        print("sons: " + ", ".join(disponiveis))
        if a.projeto is None:
            return
    proj = P.carregar(a.projeto)
    aj = proj["ajustes"]
    mapa = {**E.SONS_MAPA, **(aj.get("sons_mapa") or {})}
    for momento in ("destaque", "palavra", "texto", "foto", "cta"):
        v = getattr(a, momento)
        if v is None:
            continue
        nomes = [x.strip() for x in v.split(",") if x.strip()]
        for n in nomes:
            if n != "nenhum" and n not in disponiveis:
                sys.exit(f"não conheço o som '{n}'. Tenho: {', '.join(disponiveis)}")
        mapa[momento] = nomes if momento == "destaque" else nomes[0]
    if a.volume is not None:
        mapa["volume"] = a.volume
    aj["sons_mapa"] = mapa
    if a.desligar:
        aj["sons_auto"] = False
    elif any(getattr(a, m) is not None for m in ("destaque", "palavra", "texto", "foto", "cta")) or a.volume is not None:
        aj["sons_auto"] = True
    P.salvar(a.projeto, proj)
    print(json.dumps({"sons_auto": aj.get("sons_auto"), **mapa}, ensure_ascii=False))


def cmd_enquadrar(a):
    proj = P.carregar(a.projeto)
    arqs = proj["arquivos"]
    alvos = arqs if a.arquivo == "todos" else [arqs[int(a.arquivo) - 1]]
    for arq in alvos:
        q = P.quadro_de(arq)
        if a.centro:
            q = {"zoom": 1.0, "x": 0.5, "y": 0.5}
        if a.zoom is not None:
            q["zoom"] = a.zoom
        if a.x is not None:
            q["x"] = a.x
        if a.y is not None:
            q["y"] = a.y
        arq["quadro"] = q
        print(f"{arq['nome']}: zoom {q['zoom']:.2f}, x {q['x']:.2f}, y {q['y']:.2f}")
    P.salvar(a.projeto, proj)


def cmd_status(a):
    P.escrever_estado(a.projeto, claude={"trabalhando": not a.livre, "mensagem": a.mensagem})
    print("ok")


def cmd_resumo(a):
    proj = P.carregar(a.projeto)
    plano = PL.montar_plano(proj)
    motivos = {}
    for p in proj["palavras"]:
        if p.get("cortada"):
            motivos[p.get("motivo", "?")] = motivos.get(p.get("motivo", "?"), 0) + 1
    print(json.dumps({
        "original": fmt_tempo(plano["duracao_original"]),
        "editado": fmt_tempo(plano["duracao_saida"]),
        "cortes": plano["cortes"],
        "palavras": len(proj["palavras"]),
        "palavras_cortadas": motivos,
        "fonte_legenda": proj["legenda"]["visual"].get("fonte"),
        "ritmo": proj["ajustes"]["ritmo"],
        "gancho": proj["gancho"]["texto"] if proj["gancho"]["ativo"] else None,
        "camadas": len(plano["camadas"]),
    }, ensure_ascii=False, indent=1))


def cmd_exportar(a):
    from . import render
    print(render.exportar(a.projeto, previa=a.previa, log=lambda m: print(m, file=sys.stderr)))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="seu-editor", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("novo"); s.add_argument("videos", nargs="+"); s.add_argument("--nome"); s.add_argument("--base")
    s.add_argument("--narracao", nargs="+"); s.add_argument("--ordem", choices=["dada", "nome", "data"], default="dada")
    s.add_argument("--todos", action="store_true", help="link de pasta: todos os vídeos viram takes/clipes")
    s.set_defaults(f=cmd_novo)
    s = sub.add_parser("arquivos"); s.add_argument("projeto"); s.set_defaults(f=cmd_arquivos)
    s = sub.add_parser("arquivo-modo"); s.add_argument("projeto"); s.add_argument("numero", type=int)
    s.add_argument("modo", choices=["fala", "imagem"]); s.add_argument("--manter", type=float, nargs=2, metavar=("INICIO", "DURACAO"))
    s.set_defaults(f=cmd_arquivo_modo)
    s = sub.add_parser("preencher"); s.add_argument("projeto"); s.add_argument("--cada", type=float, default=2.0)
    s.add_argument("--modo", choices=["tela", "metade"], default="tela"); s.add_argument("--de", type=float, default=0.0)
    s.add_argument("--ate", type=float); s.set_defaults(f=cmd_preencher)
    s = sub.add_parser("transcrever"); s.add_argument("projeto"); s.add_argument("--modelo", default="large-v3-turbo")
    s.set_defaults(f=cmd_transcrever)
    s = sub.add_parser("servir"); s.add_argument("projeto"); s.add_argument("--porta", type=int, default=4848)
    s.add_argument("--nao-abrir", action="store_true"); s.set_defaults(f=cmd_servir)
    s = sub.add_parser("texto"); s.add_argument("projeto"); s.set_defaults(f=cmd_texto)
    s = sub.add_parser("cortar"); s.add_argument("projeto"); s.add_argument("indices", nargs="+")
    s.add_argument("--motivo", default="claude"); s.set_defaults(f=cmd_cortar)
    s = sub.add_parser("manter"); s.add_argument("projeto"); s.add_argument("indices", nargs="+")
    s.set_defaults(f=cmd_manter)
    s = sub.add_parser("destacar"); s.add_argument("projeto"); s.add_argument("indices", nargs="+")
    s.add_argument("--remover", action="store_true"); s.set_defaults(f=cmd_destacar)
    s = sub.add_parser("gancho"); s.add_argument("projeto"); s.add_argument("texto")
    s.add_argument("--modelo", choices=["caixa", "texto", "rosto", "imagens", "icones", "palavras"])
    s.add_argument("--linha"); s.add_argument("--etiqueta"); s.add_argument("--imagens", nargs="*")
    s.add_argument("--icones", nargs="*"); s.add_argument("--cor-icones"); s.add_argument("--posicao", type=float)
    s.add_argument("--legenda-junto", action="store_true"); s.add_argument("--imagens-atras", action="store_true")
    s.add_argument("--duracao", type=float); s.set_defaults(f=cmd_gancho)
    s = sub.add_parser("sugerir"); s.add_argument("projeto"); s.add_argument("textos", nargs="+")
    s.set_defaults(f=cmd_sugerir)
    s = sub.add_parser("insertos"); s.add_argument("projeto"); s.set_defaults(f=cmd_insertos)
    s = sub.add_parser("camada"); s.add_argument("projeto"); s.add_argument("json"); s.set_defaults(f=cmd_camada)
    s = sub.add_parser("camadas"); s.add_argument("projeto"); s.set_defaults(f=cmd_camadas)
    s = sub.add_parser("remover"); s.add_argument("projeto"); s.add_argument("ids", nargs="+"); s.set_defaults(f=cmd_remover)
    s = sub.add_parser("legenda"); s.add_argument("projeto"); s.add_argument("json"); s.set_defaults(f=cmd_legenda)
    s = sub.add_parser("fonte"); s.add_argument("nome_ou_arquivo"); s.add_argument("--nome"); s.set_defaults(f=cmd_fonte)
    s = sub.add_parser("fontes"); s.set_defaults(f=cmd_fontes)
    s = sub.add_parser("estilo"); s.add_argument("projeto"); s.add_argument("estilo", nargs="?")
    s.add_argument("--destaque"); s.add_argument("--texto"); s.set_defaults(f=cmd_estilo)
    s = sub.add_parser("cor"); s.add_argument("projeto"); s.add_argument("--auto", action="store_true")
    s.add_argument("--sem-auto", action="store_true")
    s.add_argument("--filtro", help="quente-suave, dourado-quente, pessego-vibrante, doc-contraste, neutro-limpo, "
                   "ou natural, dourado, pessego, verao, frio, cinema, filme, suave, pb, nenhum")
    s.add_argument("--intensidade", type=float); s.add_argument("--nitidez", type=float)
    for campo in ("brilho", "contraste", "saturacao", "temperatura"):
        s.add_argument("--" + campo, type=float)
    s.set_defaults(f=cmd_cor)
    s = sub.add_parser("trilha"); s.add_argument("projeto"); s.add_argument("arquivo", nargs="?")
    s.add_argument("--volume", type=float); s.add_argument("--sem-abaixar", action="store_true"); s.set_defaults(f=cmd_trilha)
    s = sub.add_parser("cortar-tempo"); s.add_argument("projeto"); s.add_argument("ini", type=float)
    s.add_argument("fim", type=float, nargs="?", default=0); s.add_argument("--desfazer", action="store_true")
    s.set_defaults(f=cmd_cortar_tempo)
    s = sub.add_parser("buscar-insertos"); s.add_argument("projeto"); s.add_argument("origem")
    s.set_defaults(f=cmd_buscar_insertos)
    s = sub.add_parser("achar-video"); s.add_argument("nome", nargs="?"); s.add_argument("--quantos", type=int, default=5)
    s.set_defaults(f=cmd_achar_video)
    s = sub.add_parser("receitas"); s.set_defaults(f=cmd_receitas)
    s = sub.add_parser("receita-ver"); s.add_argument("nome"); s.set_defaults(f=cmd_receita_ver)
    s = sub.add_parser("receita-salvar"); s.add_argument("nome"); s.add_argument("--projeto")
    s.add_argument("--descricao"); s.add_argument("--regras"); s.add_argument("--sem-visual", action="store_true")
    s.set_defaults(f=cmd_receita_salvar)
    s = sub.add_parser("receita-aplicar"); s.add_argument("projeto"); s.add_argument("nome"); s.set_defaults(f=cmd_receita_aplicar)
    s = sub.add_parser("ajustar"); s.add_argument("projeto")
    s.add_argument("--ritmo", choices=list(P.RITMOS)); s.add_argument("--pausa-max", type=float)
    s.add_argument("--folga", type=float); s.add_argument("--posicao", type=float)
    s.add_argument("--velocidade", type=float); s.add_argument("--zoom-cortes", type=float)
    s.add_argument("--sons-auto", choices=["sim", "nao"])
    s.add_argument("--enquadramento", choices=["preencher", "ajustar"])
    s.add_argument("--sem-legenda", action="store_true"); s.set_defaults(f=cmd_ajustar)
    s = sub.add_parser("versao"); s.add_argument("--agora", action="store_true"); s.set_defaults(f=cmd_versao)
    s = sub.add_parser("final"); s.add_argument("projeto"); s.set_defaults(f=cmd_final)
    s = sub.add_parser("capcut"); s.add_argument("projeto"); s.add_argument("--nome"); s.add_argument("--destino")
    s.add_argument("--abrir", action="store_true"); s.set_defaults(f=cmd_capcut)
    s = sub.add_parser("tipo"); s.add_argument("projeto"); s.add_argument("tipo"); s.set_defaults(f=cmd_tipo)
    s = sub.add_parser("entregar"); s.add_argument("projeto"); s.set_defaults(f=cmd_entregar)
    s = sub.add_parser("revisao"); s.add_argument("projeto"); s.add_argument("--nova-rodada", action="store_true")
    s.set_defaults(f=cmd_revisao)
    s = sub.add_parser("sem-legenda"); s.add_argument("projeto"); s.add_argument("indices", nargs="+")
    s.add_argument("--volta", action="store_true"); s.set_defaults(f=cmd_sem_legenda)
    s = sub.add_parser("emendas"); s.add_argument("projeto"); s.set_defaults(f=cmd_emendas)
    s = sub.add_parser("conferir"); s.add_argument("projeto"); s.add_argument("--corrigir", action="store_true")
    s.add_argument("--modelo", default="large-v3-turbo"); s.set_defaults(f=cmd_conferir)
    s = sub.add_parser("revisar"); s.add_argument("projeto"); s.add_argument("--so-avisos", action="store_true")
    s.set_defaults(f=cmd_revisar)
    s = sub.add_parser("rosto"); s.add_argument("projeto"); s.add_argument("--refazer", action="store_true")
    s.add_argument("--trechos", action="store_true", help="mede o rosto em cada trecho do vídeo editado")
    s.set_defaults(f=cmd_rosto)
    s = sub.add_parser("tomadas"); s.add_argument("projeto"); s.add_argument("grupo", nargs="?")
    s.add_argument("tomada", nargs="?", type=int); s.set_defaults(f=cmd_tomadas)
    s = sub.add_parser("regravacoes"); s.add_argument("projeto")
    s.add_argument("--refazer", action="store_true"); s.add_argument("--desfazer", action="store_true")
    s.set_defaults(f=cmd_regravacoes)
    s = sub.add_parser("sons"); s.add_argument("projeto", nargs="?")
    for m in ("destaque", "palavra", "texto", "foto", "cta"):
        s.add_argument("--" + m)
    s.add_argument("--volume", type=float); s.add_argument("--listar", action="store_true")
    s.add_argument("--desligar", action="store_true"); s.set_defaults(f=cmd_sons)
    s = sub.add_parser("enquadrar"); s.add_argument("projeto")
    s.add_argument("--arquivo", default="1", help="número do arquivo (1, 2...) ou 'todos'")
    s.add_argument("--zoom", type=float); s.add_argument("--x", type=float); s.add_argument("--y", type=float)
    s.add_argument("--centro", action="store_true"); s.set_defaults(f=cmd_enquadrar)
    s = sub.add_parser("status"); s.add_argument("projeto"); s.add_argument("mensagem")
    s.add_argument("--livre", action="store_true"); s.set_defaults(f=cmd_status)
    s = sub.add_parser("resumo"); s.add_argument("projeto"); s.set_defaults(f=cmd_resumo)
    s = sub.add_parser("exportar"); s.add_argument("projeto"); s.add_argument("--previa", action="store_true")
    s.set_defaults(f=cmd_exportar)

    a = ap.parse_args(argv)
    a.f(a)


if __name__ == "__main__":
    main()
