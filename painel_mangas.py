"""Painel dos mangas: mostra titulos, volumes, capitulos por volume e o que voce tem.

Uso: python painel_mangas.py   -> abre http://localhost:8765
Le na hora (a cada clique em "Atualizar"):
  - as pastas de origem escolhidas em Configuracoes, inclusive capitulos ja dentro de "Volume NN"
  - mapa_volumes.json (divisao capitulo -> volume)
  - paginas_volumes.json (paginas de cada volume, quando houver)
Nao move pastas. Escreve so em:
  - sugestoes_volumes.json (o que a busca automatica achou, para revisar)
  - mapa_volumes.json (quando voce aprova uma sugestao ou salva uma divisao manual)
  - historico_mapa.json (como o titulo estava antes de cada mudanca, para desfazer)
  - info_series.json (situacao da serie e ultimos lancamentos por pais)
  - anime_manual.json (onde o anime para, quando voce digita a mao)

Titulos novos (sem divisao) entram sozinhos numa fila de busca nas fontes ligadas
(fontes.py), um titulo por vez.
"""
import copy
import json
import os
import shutil
import math
import queue
import re
import sys
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import buscar_divisao
from caminhos import AQUI, DADOS, VERSAO
import capas
import fontes as registro_fontes
import estimativa_paginas
import gerar_cbz
import importacao
import leitor
import metadados
import organizar
import sumario
import info_serie

PORTA = int(os.environ.get("MEUS_MANGAS_PORTA") or 8765)
IMG = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".avif", ".bmp"}
BUSCA_AUTOMATICA = True  # procura sozinho a divisao de titulos novos

TRAVA = threading.Lock()
FILA = queue.Queue()
ESTADO_BUSCA = {}  # titulo -> "na fila" | "buscando" | "erro: ..."  (divisao de volumes)
ESTADO_INFO = {}   # o mesmo, para situacao da serie e lancamentos
ESTADO_CAPAS = {}  # o mesmo, para as capas


def origens():
    """Pastas de onde os mangas vem (config.json), escolhidas por voce. Sem nenhuma (primeira vez),
    a tela pede para escolher. Antes da importacao, eram as pastas que o painel mostrava."""
    cfg = ler_json("config.json")
    return [Path(p) for p in cfg.get("pastas") or []]


def usando_biblioteca():
    """Modo biblioteca: o painel mostra a biblioteca organizada (so muda pela importacao).
    Desligado = modo antigo, mostra as origens."""
    return ler_json("config.json").get("usar_biblioteca") is True


def pastas():
    """Pastas que o painel mostra: a biblioteca (modo biblioteca) ou as origens."""
    return [biblioteca()] if usando_biblioteca() else origens()


def mudar_modo_biblioteca(ligado):
    with TRAVA:
        cfg = ler_json("config.json")
        cfg["usar_biblioteca"] = bool(ligado)
        salvar_json("config.json", cfg)
    if ligado:
        biblioteca().mkdir(parents=True, exist_ok=True)


def ler_mapa():
    """Divisao em volumes de cada titulo. Modo biblioteca: vem do serie.json de cada titulo
    (um dono so). Modo antigo: dados/mapa_volumes.json."""
    if not usando_biblioteca():
        return ler_json("mapa_volumes.json")
    mapa, bib = {}, biblioteca()
    if bib.is_dir():
        for t in bib.iterdir():
            if t.is_dir() and not t.name.startswith("."):
                d = importacao.ler_serie(t).get("divisao")
                if d:
                    mapa[t.name] = d
    return mapa


def salvar_mapa(mapa):
    if not usando_biblioteca():
        return salvar_json("mapa_volumes.json", mapa)
    bib = biblioteca()
    for t in bib.iterdir():
        if not t.is_dir() or t.name.startswith("."):
            continue
        s = importacao.ler_serie(t)
        nova = mapa.get(t.name)
        if nova == s.get("divisao"):
            continue
        s = s or importacao.nova_serie(t.name)
        if nova:
            s["divisao"] = nova
        else:
            s.pop("divisao", None)
        importacao.salvar_serie(t, s)


# padrao para quem ainda nao escolheu (Configuracoes): Documentos\Meus mangas\Biblioteca do usuario
BIBLIOTECA_PADRAO = str(Path.home() / "Documents" / "Meus mangás" / "Biblioteca")


def biblioteca():
    """Pasta da biblioteca organizada (para onde a importacao vai mover os mangas)."""
    return Path(ler_json("config.json").get("biblioteca") or BIBLIOTECA_PADRAO)


def pasta_cbz():
    """Onde ficam os .cbz gerados (Configuracoes). Padrao: a pasta CBZ ao lado da biblioteca."""
    c = ler_json("config.json").get("pasta_cbz")
    return Path(c) if c else biblioteca().parent / "CBZ"


def mudar_pasta_cbz(caminho):
    caminho = (caminho or "").strip().strip('"')
    if not caminho or not Path(caminho).is_absolute():
        raise ValueError("use o caminho completo, ex.: D:\\Mangas\\CBZ")
    Path(caminho).mkdir(parents=True, exist_ok=True)
    with TRAVA:
        cfg = ler_json("config.json")
        cfg["pasta_cbz"] = str(Path(caminho))
        salvar_json("config.json", cfg)


def mudar_biblioteca(caminho):
    """Troca o lugar da biblioteca (Configuracoes). Cria a pasta se nao existir.
    Por enquanto so muda o endereco: nada e movido (a importacao ainda nao existe)."""
    caminho = (caminho or "").strip().strip('"')
    if not caminho:
        raise ValueError("informe uma pasta")
    nova = Path(caminho)
    if not nova.is_absolute():
        raise ValueError("use o caminho completo, ex.: D:\\Mangas\\Biblioteca")
    nova.mkdir(parents=True, exist_ok=True)
    cfg = ler_json("config.json")
    cfg["biblioteca"] = str(nova)
    salvar_json("config.json", cfg)


def mudar_pastas(acao, caminho):
    cfg = ler_json("config.json")
    lista = cfg.get("pastas") or []   # as origens
    caminho = str(Path(caminho.strip().strip('"'))) if caminho else ""
    if acao == "adicionar":
        if not caminho or not Path(caminho).is_dir():
            raise ValueError(f"pasta nao encontrada: {caminho}")
        if any(Path(p).resolve() == Path(caminho).resolve() for p in lista):
            raise ValueError("essa pasta ja esta na lista")
        lista.append(caminho)
    elif acao == "remover":
        lista = [p for p in lista if Path(p).resolve() != Path(caminho).resolve()]
        if not lista:
            raise ValueError("precisa ficar pelo menos uma pasta")
    cfg["pastas"] = lista
    salvar_json("config.json", cfg)


# ---------------------------------------------------------------- importacao (ver importacao.py)
def resumo_importacao(reg):
    return {"titulo": reg["titulo"], "capitulos": len(reg["capitulos"]), "mantidos": len(reg.get("mantidos", [])),
            "descartados": len(reg.get("descartados", [])), "parado": bool(reg.get("parado")),
            "erros": reg.get("erros", []), "antes": reg.get("antes", 0), "depois": reg.get("depois", 0),
            "paginas": reg.get("paginas", 0),
            "volumes_apagados": len(reg.get("volumes_apagados", [])), "volumes_na_origem": len(reg.get("volumes_na_origem", []))}


def estado_importacao():
    e = importacao.estado()
    if e.get("resultado"):
        e["resultado"] = [resumo_importacao(r) for r in e["resultado"]]
    ult = importacao.ultima_importacao()
    return {"estado": e, "ultima": ult and {"quando": ult["quando"], "series": [resumo_importacao(r) for r in ult["series"]]}}


EXCLUIDOS = ".excluidos"     # lixeira da biblioteca (pasta oculta para o painel: comeca com '.')
RE_EXCLUIDO = re.compile(r"^(.*) \((\d{8}-\d{6})\)$")


def _tamanho(pasta):
    total, arquivos = 0, 0
    for raiz, _, fs in os.walk(pasta):
        for f in fs:
            try:
                total += os.path.getsize(os.path.join(raiz, f))
                arquivos += 1
            except OSError:
                pass
    return total, arquivos


def _so_no_modo_biblioteca():
    if not usando_biblioteca():
        raise ValueError("isso só funciona na biblioteca organizada (modo biblioteca)")
    if importacao.estado().get("rodando"):
        raise ValueError("espere a importação terminar")
    if gerar_cbz.estado().get("rodando"):
        raise ValueError("espere terminar de gerar os .cbz")


def excluir_titulo(titulo):
    """Manda o titulo para a lixeira da biblioteca: <biblioteca>/.excluidos/<titulo> (aaaammdd-hhmmss).
    No mesmo disco e so um 'renomear' (instantaneo); da para restaurar em Configuracoes."""
    _so_no_modo_biblioteca()
    bib = biblioteca()
    nome = importacao.nome_valido(titulo)
    origem = bib / (nome or "")
    if not nome or nome != titulo or nome.startswith(".") or not origem.is_dir():
        raise ValueError("título não encontrado na biblioteca")
    lixeira = bib / EXCLUIDOS
    lixeira.mkdir(exist_ok=True)
    destino = lixeira / f"{nome} ({time.strftime('%Y%m%d-%H%M%S')})"
    origem.rename(destino)
    return destino.name


def _titulo_da_biblioteca(titulo):
    _so_no_modo_biblioteca()
    nome = importacao.nome_valido(titulo)
    tdir = biblioteca() / (nome or "")
    if not nome or nome != titulo or nome.startswith(".") or not tdir.is_dir():
        raise ValueError("título não encontrado na biblioteca")
    return tdir


def _plano_organizar(titulo):
    tdir = _titulo_da_biblioteca(titulo)
    idx = (ler_json("capas/indice.json").get(titulo) or {}).get("volumes") or {}

    def capa_de(v):        # capa oficial baixada (EUA > Japao), para volume montado com capitulos avulsos
        rel = idx.get(str(v))
        p = DADOS / "capas" / rel if rel else None
        return p if p and p.is_file() else None

    return tdir, organizar.planejar(tdir, titulo, ler_mapa().get(titulo) or {}, capa_de)


def previa_cbz(titulo):
    """Volumes organizados do titulo, com o que falta (incompleto) e se ja tem .cbz."""
    tdir, plano = _plano_organizar(titulo)
    serie = importacao.ler_serie(tdir)
    feitos = serie.get("cbz") or {}
    registro = serie.get("capitulos") or {}
    info = ler_json("info_series.json").get(titulo) or {}
    md = metadados.buscar(titulo)
    vols = []
    for x in plano["volumes"]:
        if not x["organizado"]:
            continue
        arq = gerar_cbz.caminho_cbz(pasta_cbz(), titulo, x["volume"])
        vols.append({"volume": x["volume"], "de": x["de"], "ate": x["ate"], "completo": x["completo"],
                     "motivos": x["motivos"], "tem_cbz": arq.is_file(),
                     "tag_extra": metadados.tag_extra(x["volume"], [registro.get(c) or {} for c in x["capitulos"]],
                                                    ((info.get("lancamentos") or {}).get("eua") or {}).get("volumes"),
                                                    {"pasta_titulo": tdir, "titulo": titulo, "ler": True}),
                     "gerado_em": (feitos.get(str(x["volume"])) or {}).get("gerado_em")})
    lanc = info.get("lancamentos") or {}
    meta = {"serie": md.get("titulo_en") or md.get("romaji") or titulo, "desenhista": (md.get("desenhistas") or [None])[0],
            "generos": md.get("generos") or [], "situacao": metadados.SITUACAO_TAG.get(info.get("situacao") or ""),
            "editora_eua": (lanc.get("eua") or {}).get("editora"), "volumes_eua": (lanc.get("eua") or {}).get("volumes"),
            "editora_japao": (lanc.get("japao") or {}).get("editora"), "mangadex": bool(md.get("mangadex"))}
    return {"volumes": vols, "pasta": str(pasta_cbz() / titulo), "meta": meta}


def metadados_do_volume(tdir, titulo, md=None):
    """Funcao que o gerar_cbz chama para cada volume: monta o ComicInfo.xml e o ComicBookInfo."""
    guardado = {}

    def montar(volume, paginas):
        if "md" not in guardado:
            guardado["md"] = md if md is not None else metadados.buscar(titulo)      # MangaDex, uma vez
        registro = importacao.ler_serie(tdir).get("capitulos") or {}
        caps = sorted({c for c, _ in paginas}, key=importacao.ordem_natural)
        return metadados.montar(titulo, volume, [importacao.numero(c) for c in caps], [registro.get(c) or {} for c in caps],
                                len(paginas), info=ler_json("info_series.json").get(titulo), md=guardado["md"],
                                contexto={"pasta_titulo": tdir, "titulo": titulo, "ler": True})
    return montar


def cbz_desatualizado(tdir, titulo, volume, gerado, info, md):
    """Por que o .cbz do volume nao bate mais com a biblioteca: [] = em dia.
    Compara com o que foi guardado no serie.json ao gerar (paginas e metadados). Nao vai a internet."""
    motivos = []
    pasta = tdir / organizar.nome_pasta(titulo, volume)
    paginas = gerar_cbz.paginas_do_volume(pasta) if pasta.is_dir() else []
    if not paginas:
        return ["o volume não está mais organizado"]
    if gerado.get("assinatura") and gerar_cbz.assinatura(paginas) != gerado["assinatura"]:
        motivos.append("as páginas do volume mudaram")
    antes = gerado.get("metadados") or {}
    if antes and md is not None:
        registro = importacao.ler_serie(tdir).get("capitulos") or {}
        caps = sorted({c for c, _ in paginas}, key=importacao.ordem_natural)
        agora = metadados.montar(titulo, volume, [importacao.numero(c) for c in caps], [registro.get(c) or {} for c in caps],
                                 len(paginas), info=info, md=md,
                                 contexto={"pasta_titulo": tdir, "titulo": titulo, "ler": False})["campos"]
        mudou = [k for k in metadados.CAMPOS_COMPARADOS if antes.get(k) != agora.get(k)]
        if mudou:
            motivos.append("os metadados mudaram (" + ", ".join(mudou) + ")")
    return motivos


def gerar_cbz_titulo(titulo, volumes=None, incluir_incompletos=False):
    """Comeca a gerar (em segundo plano) os .cbz dos volumes organizados escolhidos."""
    tdir = _titulo_da_biblioteca(titulo)
    p = previa_cbz(titulo)
    quais = {int(v) for v in volumes} if volumes else None
    escolhidos = [x["volume"] for x in p["volumes"]
                  if (quais is None or x["volume"] in quais) and (x["completo"] or incluir_incompletos)]
    if not escolhidos:
        raise ValueError("nenhum volume organizado para gerar")
    gerar_cbz.gerar_em_segundo_plano(tdir, titulo, escolhidos, pasta_cbz(), metadados_do_volume(tdir, titulo))
    return {"volumes": escolhidos}


def previa_organizar(titulo):
    _, plano = _plano_organizar(titulo)
    for x in plano["volumes"]:
        x.pop("capa_arquivo", None)
    return plano


def organizar_titulo(titulo, incluir_incompletos=False):
    tdir, plano = _plano_organizar(titulo)
    with TRAVA:
        return organizar.organizar(tdir, titulo, plano, incluir_incompletos)


def excluidos():
    """O que esta na lixeira da biblioteca, mais recente primeiro."""
    lixeira = biblioteca() / EXCLUIDOS
    if not lixeira.is_dir():
        return []
    lista = []
    for d in lixeira.iterdir():
        m = RE_EXCLUIDO.match(d.name)
        if not d.is_dir() or not m:
            continue
        tam, _ = _tamanho(d)
        q = m.group(2)
        lista.append({"pasta": d.name, "titulo": m.group(1), "bytes": tam,
                      "quando": f"{q[6:8]}/{q[4:6]}/{q[:4]} {q[9:11]}:{q[11:13]}",
                      "capitulos": sum(1 for c in d.iterdir() if c.is_dir() and not c.name.startswith("."))})
    return sorted(lista, key=lambda x: x["pasta"][-16:], reverse=True)


def _na_lixeira(pasta):
    lixeira = biblioteca() / EXCLUIDOS
    nome = str(pasta or "")
    alvo = lixeira / nome
    if not nome or "/" in nome or "\\" in nome or not RE_EXCLUIDO.match(nome) or not alvo.is_dir():
        raise ValueError("não achei esse título na lixeira")
    return alvo


def restaurar_excluido(pasta):
    _so_no_modo_biblioteca()
    alvo = _na_lixeira(pasta)
    titulo = RE_EXCLUIDO.match(alvo.name).group(1)
    volta = biblioteca() / titulo
    if volta.exists():
        raise ValueError(f'já existe um título "{titulo}" na biblioteca')
    alvo.rename(volta)
    return titulo


def apagar_excluido(pasta):
    """Apaga de vez (sem volta) um titulo da lixeira da biblioteca."""
    _so_no_modo_biblioteca()
    shutil.rmtree(_na_lixeira(pasta))


def titulos_conhecidos():
    """Titulos que ja existem, para a importacao juntar com eles (nessa ordem de preferencia):
    a biblioteca, a sua divisao (mapa_volumes.json) e as series das origens."""
    lista = []
    bib = biblioteca()
    if bib.is_dir():
        lista += [{"titulo": d.name, "onde": "biblioteca", "caminho": str(d)}
                  for d in sorted(bib.iterdir()) if d.is_dir() and not d.name.startswith(".")]
    lista += [{"titulo": t, "onde": "sua divisão", "caminho": None} for t in ler_json("mapa_volumes.json") if not t.startswith("_")]
    for o in origens():
        if o.is_dir():
            lista += [{"titulo": importacao.nome_limpo(d.name), "onde": o.name, "caminho": str(d)}
                      for d in sorted(o.iterdir()) if d.is_dir() and not d.name.startswith(".")]
    return lista


def iniciar_importacao(itens, ativar=False):
    """Comeca a importar as series escolhidas na previa (em segundo plano)."""
    itens = [{"caminho": str(importacao.pasta_valida(i.get("caminho"))), "decisoes": i.get("decisoes") or {},
              "titulo": importacao.nome_valido(i.get("titulo")),
              "classes": i.get("classes") if isinstance(i.get("classes"), dict) else None,
              "so": [str(x) for x in i.get("so")] if isinstance(i.get("so"), list) and i.get("so") else None}
             for i in itens or []]
    if not itens:
        raise ValueError("nada marcado para importar")
    bib = biblioteca()
    for i in itens:
        c = Path(i["caminho"])
        if not importacao.existe_origem(c, i["so"]):
            raise ValueError(f"pasta nao encontrada: {c}")
        if c.resolve() == bib.resolve() or bib.resolve() in c.resolve().parents:
            raise ValueError("essa pasta ja e a biblioteca")
    if ativar:
        mudar_modo_biblioteca(True)
    bib.mkdir(parents=True, exist_ok=True)
    mapa_antigo = ler_json("mapa_volumes.json")     # as divisoes que voce ja tinha passam para o serie.json
    fixas = ler_json("series_fixas.json")
    importacao.importar_em_segundo_plano(
        itens, bib,
        divisao_de=lambda t: mapa_antigo.get(t) if isinstance(mapa_antigo.get(t), dict) else None,
        ids_de=lambda t: {k: v for k, v in (fixas.get(t) or {}).items() if k == "mangadex"} or None)


def divisao_atual(titulo):
    """A divisao que o titulo ja tem: a do serie.json (biblioteca) ou, antes de importar, a do
    mapa_volumes.json (que e copiada para o serie.json na importacao)."""
    s = importacao.ler_serie(biblioteca() / titulo) if titulo else {}
    if s.get("divisao"):
        return s["divisao"]
    m = ler_json("mapa_volumes.json").get(titulo)
    return m if isinstance(m, dict) else None


def pode_mostrar(caminho):
    """Miniatura so de pastas das origens ou da biblioteca."""
    c = Path(caminho).resolve()
    if any(Path(e) == c or Path(e) in c.parents for e in ESCOLHIDOS):     # escolhido no Explorer (item B)
        return True
    return any(r.resolve() in c.parents for r in [*origens(), biblioteca()])


def mudar_qualidade(q):
    q = int(q)
    if q not in importacao.QUALIDADES:
        raise ValueError("qualidade invalida")
    with TRAVA:
        cfg = ler_json("config.json")
        cfg.setdefault("importacao", {})["qualidade_jpeg"] = q
        salvar_json("config.json", cfg)


ORIGINAL = {"ko": "manhwa", "zh": "manhua", "zh-hk": "manhua", "en": "webcomic"}


def anime_do_titulo(inf, manual, vols_def, nums, lingua):
    """Junta o que veio do MangaUpdates/AniList com o que voce digitou, e acha o volume.
    So acha o volume em manga japones: manhwa/manhua tem numeracao propria da versao
    original, que nao bate com a das edicoes em volume."""
    if not inf and manual is None:
        return None
    inf = inf or {}
    ate = manual if manual is not None else inf.get("ate_capitulo")
    r = {"tem": bool(inf.get("tem") or manual is not None), "animes": inf.get("animes") or [],
         "mu_inicio": inf.get("mu_inicio"), "mu_fim": inf.get("mu_fim"),
         "ate_capitulo": fmt(ate) if ate is not None else None, "manual": manual is not None,
         "original": ORIGINAL.get(lingua)}
    if ate is not None and not r["original"]:
        def vol_de(c):
            return next((v for v, a, b in vols_def if a <= c <= b), None)
        prox = min((n for n in nums if n > ate), default=math.floor(ate) + 1)
        r.update({"ate_volume": vol_de(ate), "continuar_cap": fmt(prox), "continuar_vol": vol_de(prox)})
    elif ate is None and inf.get("ate_volume") and not r["original"]:
        # o MangaUpdates so disse o volume (ex.: 'Vol 9')
        r.update({"ate_volume": inf["ate_volume"], "continuar_vol": inf["ate_volume"] + 1, "so_volume": True})
    return r


def salvar_anime_manual(titulo, capitulo):
    """Onde o anime para, digitado por voce. Vazio = volta a usar o MangaUpdates."""
    capitulo = str(capitulo or "").strip().replace(",", ".")
    with TRAVA:
        am = ler_json("anime_manual.json")
        if not capitulo:
            am.pop(titulo, None)
        else:
            try:
                am[titulo] = float(capitulo)
            except ValueError:
                raise ValueError("digite só o número do capítulo, ex.: 24")
        salvar_json("anime_manual.json", am)


def fixar_serie(titulo, link):
    """'Serie errada? Escolher a certa': guarda o link da serie (MangaDex ou de uma extensao com
    link_serie) e busca capas e lancamentos de novo com ele. Link vazio = voltar para a busca automatica."""
    link = (link or "").strip()
    with TRAVA:
        fx = ler_json("series_fixas.json")
        atual = fx.get(titulo, {})
        if not link:
            fx.pop(titulo, None)
        elif m := re.search(r"mangadex\.org/title/([0-9a-f-]{36})", link):
            atual["mangadex"] = m.group(1)
            fx[titulo] = atual
        else:
            for ext in registro_fontes.com("link_serie"):
                achou = ext.link_serie(link)
                if achou:
                    atual.update(achou)
                    fx[titulo] = atual
                    break
            else:
                fs = [f for f in registro_fontes.todas() if f["ligada"] and "link_serie" in f["capacidades"]]
                exemplos = [f"{f['nome']} ({f['exemplo_link']})" for f in fs if not f["extensao"] and f.get("exemplo_link")]
                if any(f["extensao"] for f in fs):
                    exemplos.append("o de outra fonte")        # o nome de uma extensao nao aparece
                raise ValueError("cole o link da série: " + " ou ".join(exemplos))
        salvar_json("series_fixas.json", fx)
    # capas antigas desse titulo saem, para baixar as da serie certa
    import shutil
    shutil.rmtree(DADOS / "capas" / capas._slug(titulo), ignore_errors=True)
    enfileirar(titulo, "info")
    enfileirar(titulo, "capas")


ESCOLHIDOS = set()    # o que voce escolheu no Explorer nesta sessao: as miniaturas podem aparecer


# A janela abre num processo Python separado: o tkinter dentro das threads do servidor quebra depois
# de algumas vezes ("main thread is not in main loop") e o botao parecia nao fazer nada (11/11/2026).
# A janela precisa vir para a FRENTE: o Windows nao deixa um programa em segundo plano (o painel) por
# janela na frente do app, e ela abria escondida atras. Por isso: uma janelinha de 1 px sempre no topo
# como "dona" da janela do Explorer e o truque da tecla Alt, que libera o SetForegroundWindow.
_JANELA = r"""
import ctypes, json, sys, tkinter
from tkinter import filedialog
raiz = tkinter.Tk()
raiz.overrideredirect(True)
raiz.geometry("1x1+200+200")
raiz.attributes("-topmost", True)
raiz.update()
try:
    u = ctypes.windll.user32
    hwnd = u.GetParent(raiz.winfo_id()) or raiz.winfo_id()
    u.keybd_event(0x12, 0, 0, 0)
    u.SetForegroundWindow(hwnd)
    u.keybd_event(0x12, 0, 2, 0)
except Exception:
    pass
raiz.focus_force()
if sys.argv[1] == "pasta":
    r = filedialog.askdirectory(parent=raiz, title="Escolha uma pasta de mangás") or ""
else:
    r = list(filedialog.askopenfilenames(parent=raiz, title="Escolha os .cbz para importar (Ctrl/Shift para vários)",
             filetypes=[("Mangá (.cbz, .zip)", "*.cbz *.zip"), ("Todos os arquivos", "*.*")]) or [])
raiz.destroy()
open(sys.argv[2], "w", encoding="utf-8").write(json.dumps(r, ensure_ascii=False))
"""


def janela_do_windows(tipo):
    """'pasta' -> caminho ('' se cancelou); 'cbz' -> [arquivos]."""
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        saida = Path(tmp) / "escolha.json"
        subprocess.run([sys.executable, "-c", _JANELA, tipo, str(saida)], timeout=1800,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            return json.loads(saida.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return "" if tipo == "pasta" else []


def escolher_pasta(importar=False):
    """Abre a janela do Windows para escolher uma pasta (o painel roda no seu PC)."""
    c = janela_do_windows("pasta")
    if c and importar:
        ESCOLHIDOS.add(str(Path(c).resolve()))
    return c


def escolher_cbz():
    """Abre a janela do Windows para escolher um ou varios .cbz/.zip (item B)."""
    fs = [str(Path(f)) for f in janela_do_windows("cbz") or []]
    ESCOLHIDOS.update(str(Path(f).resolve()) for f in fs)
    return fs


def da_origem(caminho):
    """O caminho esta dentro de uma das pastas de origem? (senao veio do Explorer)"""
    c = Path(caminho).resolve()
    return any(o.resolve() == c or o.resolve() in c.parents for o in origens())


def dir_titulo(titulo, raiz=None):
    """Pasta do titulo. 'raiz' = indice da pasta de mangas; sem ele, a primeira que tiver o titulo."""
    ps = pastas()
    if not ps:
        raise ValueError("nenhuma pasta de mangás escolhida ainda (Configurações)")
    if raiz is not None and 0 <= int(raiz) < len(ps):
        return ps[int(raiz)] / titulo
    return next((p / titulo for p in ps if (p / titulo).is_dir()), ps[0] / titulo)


def salvar_json(nome, dados):
    tmp = DADOS / (nome + ".tmp")
    tmp.write_text(json.dumps(dados, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(DADOS / nome)


BUSCA_GERAL = {"total": 0, "feitos": 0, "com_novos": [], "inicio": None, "motivo": None}
INTERVALOS_BUSCA = (7, 15, 30, 0)   # dias; 0 = nunca


def intervalo_busca():
    """De quanto em quanto tempo procura volumes novos sozinho (Configuracoes). Padrao 30 dias."""
    cfg = ler_json("config.json")
    if "busca_intervalo" in cfg:
        return cfg["busca_intervalo"]
    return 0 if cfg.get("busca_mensal") is False else 30


def procurar_todos(motivo="botão"):
    """Procura volumes novos em todos os titulos em andamento, um por vez (a fila ja espera
    entre os sites). O que tiver volume novo vira sugestao na aba Revisar."""
    infos = ler_json("info_series.json")
    mapa = ler_mapa()
    titulos = []
    for raiz in pastas():
        if not raiz.is_dir():
            continue
        for tdir in raiz.iterdir():
            if not tdir.is_dir() or tdir.name in titulos:
                continue
            info = mapa.get(tdir.name)
            situacao = (infos.get(tdir.name) or {}).get("situacao")
            if isinstance(info, dict) and info.get("volumes") and situacao in (None, "em andamento", "em hiato"):
                titulos.append(tdir.name)
    with TRAVA:
        BUSCA_GERAL.update({"total": len(titulos), "feitos": 0, "com_novos": [],
                            "inicio": time.strftime("%Y-%m-%d %H:%M"), "motivo": motivo})
        cfg = ler_json("config.json")
        cfg["ultima_busca_novos"] = time.strftime("%Y-%m-%d")
        salvar_json("config.json", cfg)
    for t in sorted(titulos, key=str.lower):
        enfileirar(t, "novos")
    return len(titulos)


def busca_mensal_se_precisar():
    """Procura volumes novos sozinho no intervalo escolhido em Configuracoes (7, 15, 30 dias ou nunca)."""
    cfg = ler_json("config.json")
    intervalo = intervalo_busca()
    if not intervalo or BUSCA_GERAL["inicio"]:
        return
    ultima = cfg.get("ultima_busca_novos")
    if ultima:
        dias = (time.time() - time.mktime(time.strptime(ultima, "%Y-%m-%d"))) / 86400
        if dias < intervalo:
            return
    threading.Thread(target=procurar_todos, args=(f"automática (a cada {intervalo} dias)",), daemon=True).start()


def enfileirar(titulo, tipo="divisao"):
    estado = {"info": ESTADO_INFO, "capas": ESTADO_CAPAS}.get(tipo, ESTADO_BUSCA)
    if estado.get(titulo) in ("na fila", "buscando"):
        return
    estado[titulo] = "na fila"
    FILA.put((tipo, titulo))


def trabalhador():
    while True:
        tipo, titulo = FILA.get()
        estado = {"info": ESTADO_INFO, "capas": ESTADO_CAPAS}.get(tipo, ESTADO_BUSCA)
        estado[titulo] = ("estimando" if tipo in ("estimar", "estimar0") else
                          "procurando volumes novos" if tipo == "novos" else "buscando")
        try:
            if tipo == "novos":
                # "Procurar volumes novos em todos": so vira sugestao se alguma fonte
                # tiver volume que ainda nao esta no mapa (nada de alerta a toa)
                r = buscar_divisao.buscar(titulo)
                atuais = ler_mapa().get(titulo, {}).get("volumes", {})
                ult = max((int(v) for v in atuais), default=0)
                novos = sorted({int(float(v)) for f in r["fontes"] for v in f.get("volumes", {})
                                if int(float(v)) > ult}, key=int)
                with TRAVA:
                    BUSCA_GERAL["feitos"] += 1
                    if novos:
                        BUSCA_GERAL["com_novos"].append(titulo)
                        sug = ler_json("sugestoes_volumes.json")
                        antiga = sug.get(titulo) or {}
                        r["fontes"] += [f for f in antiga.get("fontes", []) if f["fonte"].startswith("Estimativa")]
                        r["volumes_novos"] = novos
                        sug[titulo] = r
                        salvar_json("sugestoes_volumes.json", sug)
            elif tipo == "divisao":
                r = buscar_divisao.buscar(titulo)
                with TRAVA:
                    sug = ler_json("sugestoes_volumes.json")
                    antiga = sug.get(titulo) or {}
                    # mantem uma estimativa por paginas que ja estava la
                    r["fontes"] += [f for f in antiga.get("fontes", []) if f["fonte"].startswith("Estimativa")]
                    sug[titulo] = r
                    salvar_json("sugestoes_volumes.json", sug)
            elif tipo in ("estimar", "estimar0"):
                info = ler_mapa().get(titulo, {})
                ign = set(info.get("ignorar", []))
                caps = [c for c in capitulos_da_pasta(dir_titulo(titulo)) if c["nome"] not in ign]
                # "estimar" continua depois do ultimo volume; "estimar0" refaz todos do zero
                atuais = {} if tipo == "estimar0" else info.get("volumes", {})
                r = estimativa_paginas.estimar(titulo, caps, atuais, referencia=info)
                with TRAVA:
                    if r.get("paginas_volumes"):
                        pv = ler_json("paginas_volumes.json")
                        pv[titulo] = r["paginas_volumes"]
                        aj = pv.setdefault("_ajustes", {})
                        if r.get("paginas_ajustadas"):
                            aj[titulo] = r["paginas_ajustadas"]
                        else:
                            aj.pop(titulo, None)
                        salvar_json("paginas_volumes.json", pv)
                    sug = ler_json("sugestoes_volumes.json")
                    s = sug.get(titulo) or {"titulo": titulo, "fontes": [], "sugerida": None}
                    s.pop("descartada", None)
                    s["buscado_em"] = time.strftime("%Y-%m-%d %H:%M")
                    s["fontes"] = [f for f in s["fontes"] if not f["fonte"].startswith("Estimativa")] + [r]
                    if not s.get("sugerida") and r["volumes"]:
                        s["sugerida"] = r["fonte"]
                    sug[titulo] = s
                    salvar_json("sugestoes_volumes.json", sug)
            elif tipo == "capas":
                mapa = ler_mapa().get(titulo, {}).get("volumes", {})
                inf = (ler_json("info_series.json").get(titulo) or {}).get("lancamentos") or {}
                esperados = max([len(mapa)] + [int((inf.get(p) or {}).get("volumes") or 0) for p in ("japao", "eua")])
                r = capas.buscar(titulo, esperados)
                with TRAVA:
                    idx = ler_json("capas/indice.json")
                    idx[titulo] = r
                    (DADOS / "capas").mkdir(exist_ok=True)
                    salvar_json("capas/indice.json", idx)
            else:
                r = info_serie.info(titulo)
                with TRAVA:
                    inf = ler_json("info_series.json")
                    inf[titulo] = r
                    salvar_json("info_series.json", inf)
            estado.pop(titulo, None)
        except Exception as e:
            estado[titulo] = f"erro: {e}"
            if tipo == "novos":
                BUSCA_GERAL["feitos"] += 1   # conta mesmo com erro, para o progresso terminar
        time.sleep(2)  # educado com os sites


def guardar_historico(titulo, mapa, motivo):
    """Guarda como o titulo estava no mapa antes de mudar (para o botao Desfazer)."""
    hist = ler_json("historico_mapa.json")
    hist.setdefault(titulo, []).append({"quando": time.strftime("%Y-%m-%d %H:%M"), "motivo": motivo,
                                        "antes": mapa.get(titulo)})
    salvar_json("historico_mapa.json", hist)


def desfazer(titulo):
    with TRAVA:
        hist = ler_json("historico_mapa.json")
        if not hist.get(titulo):
            raise ValueError("nada para desfazer neste titulo")
        ultimo = hist[titulo].pop()
        if not hist[titulo]:
            hist.pop(titulo)
        mapa = ler_mapa()
        if ultimo["antes"] is None:
            mapa.pop(titulo, None)
        else:
            mapa[titulo] = ultimo["antes"]
        salvar_mapa(mapa)
        salvar_json("historico_mapa.json", hist)


def marcar_leitor(titulo, volume, enviado):
    with TRAVA:
        k = ler_json("leitor_enviados.json")
        vols = set(k.get(titulo, []))
        (vols.add if enviado else vols.discard)(str(int(volume)))
        k[titulo] = sorted(vols, key=int)
        if not k[titulo]:
            k.pop(titulo)
        salvar_json("leitor_enviados.json", k)


LEITOR = {"em": 0.0, "estado": None}
TRAVA_LEITOR = threading.Lock()


def titulos_da_biblioteca():
    return sorted({d.name for p in pastas() if p.is_dir() for d in p.iterdir() if d.is_dir() and not d.name.startswith(".")})


def leitor_wifi_config():
    """O leitor pelo Wi-Fi: o IP salvo em Configuracoes."""
    cfg = (ler_json("config.json").get("leitor") or {}).get("wifi") or {}
    host, sugerido = cfg.get("host"), False
    if cfg.get("desligado") or not host:
        return None, {"host": host, "porta": cfg.get("porta", 2222), "sugerido": sugerido, "desligado": bool(cfg.get("desligado"))}
    k = leitor.leitor_wifi(host, cfg.get("porta", 2222), DADOS / "leitor_ssh", cfg.get("raiz"))
    return k, {"host": host, "porta": k["porta"], "sugerido": sugerido, "chave": Path(k["chave"]).is_file()}


def encontrar_leitor():
    k = leitor.encontrar(wifi=leitor_wifi_config()[0])
    if k and k.get("raiz_nova"):              # achou a pasta do KOReader pelo Wi-Fi: guarda para as proximas
        with TRAVA:
            cfg = ler_json("config.json")
            w = cfg.setdefault("leitor", {}).setdefault("wifi", {})
            if w.get("host") in (None, k["host"]):
                w["raiz"] = k["raiz"]
                salvar_json("config.json", cfg)
    return k


def mudar_leitor_wifi(host, porta, desligado=False):
    """Salva o IP e procura o leitor de novo. Espera a procura que ja estiver rodando (senao a resposta
    vinha com o IP antigo e parecia que nao tinha salvo)."""
    host = str(host or "").strip()
    if host and not re.fullmatch(r"[\w.\-]+", host):
        raise ValueError("IP inválido (ex.: 192.168.0.50)")
    with TRAVA:
        cfg = ler_json("config.json")
        antes = cfg.setdefault("leitor", {}).get("wifi") or {}
        cfg["leitor"]["wifi"] = {"host": host or None, "porta": int(porta or 2222), "desligado": bool(desligado)}
        if antes.get("raiz") and antes.get("host") == (host or None):     # mesmo aparelho: a pasta continua
            cfg["leitor"]["wifi"]["raiz"] = antes["raiz"]
        salvar_json("config.json", cfg)
    est = leitor_estado(forcar=True, esperar=True)
    return {**est, "wifi": leitor_wifi_config()[1], "salvo": True}


def leitor_estado(forcar=False, esperar=False):
    """O leitor esta ligado? Qual a pasta de mangas e quantos .cbz ha nela? Guardado por 20 s (olhar o
    Leitor pelo Windows leva ~1 s). Ao olhar, marca a caixinha 'Leitor' nos volumes que ja estao la
    (so marca; nunca desmarca nem apaga nada)."""
    agora = time.time()
    if not forcar and LEITOR["estado"] is not None and agora - LEITOR["em"] < 20:
        return LEITOR["estado"]
    if not TRAVA_LEITOR.acquire(blocking=esperar, timeout=90 if esperar else -1):   # ja tem alguem olhando: devolve o ultimo
        return LEITOR["estado"] or {"ligado": False, "olhando": True}
    try:
        cfg = ler_json("config.json").get("leitor") or {}
        est = {"ligado": False, "pasta": cfg.get("pasta"), "wifi": leitor_wifi_config()[1]}
        try:
            k = encontrar_leitor()
            if k:
                est.update(ligado=True, nome=k["nome"], tipo=k["tipo"], via="Wi-Fi" if k["tipo"] == "wifi" else "cabo")
                if not est["pasta"]:
                    est["sugestao"] = leitor.sugerir_pasta(k)
                else:
                    cbz = leitor.cbz_na_pasta(k, est["pasta"])
                    est["pasta_existe"] = cbz is not None
                    est["cbz"] = len(cbz or [])
                    novos = 0
                    versoes = ler_json("leitor_versoes.json")
                    for titulo, vols in leitor.tamanhos_no_leitor(cbz, titulos_da_biblioteca()).items():
                        ja = set(ler_json("leitor_enviados.json").get(titulo, []))
                        for v, tam in vols.items():
                            if str(v) not in ja:
                                marcar_leitor(titulo, v, True)
                                novos += 1
                            # qual versao esta la: se o tamanho bate com o .cbz de agora, e ele; senao, outro
                            agora = versao_cbz(titulo, v)
                            enviada = ((versoes.get(titulo) or {}).get(str(v)) or {}).get("versao")
                            if agora and tam is not None:
                                igual = str(tam) == agora.split("|")[0]
                                if igual and enviada != agora:
                                    registrar_versao(titulo, v, agora)
                                elif not igual and (not enviada or enviada == agora):
                                    registrar_versao(titulo, v, f"no leitor|{tam}")
                    est["marcados_agora"] = novos
        except Exception as e:
            est["erro"] = str(e)
        LEITOR.update(em=time.time(), estado=est)
        return est
    finally:
        TRAVA_LEITOR.release()


FILA_LEITOR = []        # envio ao leitor: um item por volume {titulo, volume, bytes, status, erro, pedido_em}
TRAVA_ENVIO = threading.Lock()
TRABALHADOR_LEITOR = {"thread": None}


def estado_envio():
    """A fila de envio: o que esta indo, o que espera, o que ja foi (os ultimos 80)."""
    with TRAVA_ENVIO:
        itens = [dict(x) for x in FILA_LEITOR[-80:]]
    pendentes = [x for x in itens if x["status"] in ("na fila", "enviando")]
    return {"rodando": bool(pendentes), "itens": itens, "pendentes": len(pendentes),
            "atual": next((x for x in itens if x["status"] == "enviando"), None)}


def limpar_fila_leitor():
    """Tira da lista o que ja terminou (enviado ou com erro)."""
    with TRAVA_ENVIO:
        FILA_LEITOR[:] = [x for x in FILA_LEITOR if x["status"] in ("na fila", "enviando")]


def _trabalhar_fila():
    while True:
        with TRAVA_ENVIO:
            item = next((x for x in FILA_LEITOR if x["status"] == "na fila"), None)
            if not item:
                TRABALHADOR_LEITOR["thread"] = None
                break
            item["status"] = "enviando"
        try:
            k, pasta = _leitor_pronto()
            leitor.copiar(k, f"{pasta}/{item['titulo']}", gerar_cbz.caminho_cbz(pasta_cbz(), item["titulo"], item["volume"]))
            marcar_enviado(item["titulo"], item["volume"])
            novo = {"status": "enviado", "fim": time.strftime("%H:%M:%S")}
        except Exception as e:
            novo = {"status": "erro", "erro": str(e), "fim": time.strftime("%H:%M:%S")}
        with TRAVA_ENVIO:
            item.update(novo)
        LEITOR["em"] = 0           # o topo conta de novo os .cbz do leitor


def _leitor_pronto():
    k = encontrar_leitor()
    if not k:
        raise ValueError("o leitor não está ligado (ligue pelo cabo e desbloqueie a tela)")
    pasta = (ler_json("config.json").get("leitor") or {}).get("pasta")
    if not pasta:
        raise ValueError("escolha antes a pasta de mangás do leitor (Configurações › Leitor)")
    return k, pasta


def previa_envio(titulo, volumes=None):
    """O que 'Enviar ao leitor' vai fazer: volumes com .cbz, destino e o que ja esta la."""
    k, pasta = _leitor_pronto()
    feitos = importacao.ler_serie(biblioteca() / titulo).get("cbz") or {}
    no_leitor = leitor.volumes_no_leitor(leitor.cbz_na_pasta(k, pasta), [titulo]).get(titulo, set())
    quais = {int(v) for v in volumes} if volumes else None
    vols = []
    for v in sorted({int(x) for x in feitos} | (quais or set())):
        if quais is not None and v not in quais:
            continue
        arq = gerar_cbz.caminho_cbz(pasta_cbz(), titulo, v)
        if arq.is_file():
            vols.append({"volume": v, "bytes": arq.stat().st_size, "ja_no_leitor": v in no_leitor})
    return {"leitor": k["nome"], "destino": f"{pasta}/{titulo}", "volumes": vols}


def enviar_ao_leitor(titulo, volumes, substituir=False):
    """Poe na fila de envio os .cbz escolhidos (os que ja estao no leitor, so com substituir).
    Da para pedir outro titulo enquanto a fila anda; o mesmo volume nao entra duas vezes."""
    p = previa_envio(titulo, volumes)
    lista = [x for x in p["volumes"] if substituir or not x["ja_no_leitor"]]
    if not lista:
        raise ValueError("nada para enviar")
    with TRAVA_ENVIO:
        na_fila = {(x["titulo"], x["volume"]) for x in FILA_LEITOR if x["status"] in ("na fila", "enviando")}
        novos = [{"titulo": titulo, "volume": x["volume"], "bytes": x["bytes"], "status": "na fila",
                  "pedido_em": time.strftime("%H:%M:%S")} for x in lista if (titulo, x["volume"]) not in na_fila]
        FILA_LEITOR.extend(novos)
        if novos and TRABALHADOR_LEITOR["thread"] is None:
            TRABALHADOR_LEITOR["thread"] = threading.Thread(target=_trabalhar_fila, daemon=True)
            TRABALHADOR_LEITOR["thread"].start()
    return {"volumes": [x["volume"] for x in novos], "ja_na_fila": len(lista) - len(novos)}


# ---------------------------------------------------------------- versao enviada ('Leitor desatualizado')
def versao_cbz(titulo, volume):
    """Identifica a versao do .cbz de agora (tamanho e data). None = nao tem .cbz."""
    arq = gerar_cbz.caminho_cbz(pasta_cbz(), titulo, volume)
    if not arq.is_file():
        return None
    st = arq.stat()
    return f"{st.st_size}|{int(st.st_mtime)}"


def registrar_versao(titulo, volume, versao):
    with TRAVA:
        d = ler_json("leitor_versoes.json")
        d.setdefault(titulo, {})[str(int(volume))] = {"versao": versao, "em": time.strftime("%Y-%m-%d %H:%M")}
        salvar_json("leitor_versoes.json", d)


def marcar_enviado(titulo, volume):
    """Foi para o leitor (cabo ou Wi-Fi): marca a caixinha e guarda QUAL .cbz foi."""
    marcar_leitor(titulo, volume, True)
    registrar_versao(titulo, volume, versao_cbz(titulo, volume))


def leitor_desatualizado(titulo, volume, versoes, marcados):
    """O .cbz foi gerado de novo depois de ir para o leitor (ou o do leitor e outro arquivo)?"""
    if str(volume) not in marcados:
        return False
    agora = versao_cbz(titulo, volume)
    enviada = (versoes.get(titulo) or {}).get(str(volume))
    return bool(agora and enviada and enviada.get("versao") != agora)


def mudar_pasta_leitor(caminho):
    """Pasta de mangas no leitor, relativa a raiz dele (ex.: documents/Mangas)."""
    rel = "/".join(p for p in str(caminho or "").replace("\\", "/").split("/") if p not in ("", ".", ".."))
    if not rel:
        raise ValueError("escolha uma pasta do leitor")
    with TRAVA:
        cfg = ler_json("config.json")
        cfg.setdefault("leitor", {})["pasta"] = rel
        salvar_json("config.json", cfg)
    return leitor_estado(forcar=True)


def pastas_do_leitor(caminho=""):
    k = encontrar_leitor()
    if not k:
        raise ValueError("o leitor não está ligado (ligue pelo cabo e desbloqueie a tela)")
    itens = leitor.listar(k, caminho)
    if itens is None:
        raise ValueError("essa pasta não existe no leitor")
    return {"caminho": caminho, "pastas": [i["nome"] for i in itens if i["pasta"]],
            "cbz": sum(1 for i in itens if not i["pasta"] and i["nome"].lower().endswith(".cbz"))}


def capitulos_incompletos(caps):
    """Capitulos com bem menos paginas que o normal do titulo.
    'normal' = tamanho dos capitulos maiores (percentil 75), porque cada mangá tem um
    tamanho de capitulo. Extras (17.5 etc.) nao entram: costumam ser curtos mesmo.
      - 3 paginas ou menos  -> 'vazio' (com certeza quebrado)
      - menos da metade do normal -> 'conferir' (pode ser so um capitulo curto)
    Em titulos cujas pastas sao volumes inteiros (normal >= 90 pag.), so o 'vazio' vale."""
    inteiros = [c for c in caps if c["n"] is not None and c["n"] == int(c["n"]) and not importacao.eh_extra(c["nome"])]
    tams = sorted(c["paginas"] for c in inteiros)
    if len(tams) < 4:
        return [], 0
    normal = tams[int(len(tams) * 0.75)]
    achados = []
    for c in inteiros:
        if c["paginas"] <= 3:
            achados.append({"nome": c["nome"], "paginas": c["paginas"], "nivel": "vazio"})
        elif normal < 90 and c["paginas"] < 0.5 * normal:
            achados.append({"nome": c["nome"], "paginas": c["paginas"], "nivel": "conferir"})
    return achados, normal


def marcar_ciente(uid, chave, dias, estado, desfazer=False):
    """'Estou ciente' na aba Revisar: esconde o item por 'dias' (0 = ate mudar alguma coisa).
    Guarda tambem o 'estado' do item: se o problema mudar, ele volta a aparecer.
    desfazer=True tira a marca (chave '*' = todas do titulo)."""
    with TRAVA:
        c = ler_json("ciente.json")
        d = c.setdefault(uid, {})
        if desfazer:
            if chave == "*":
                d.clear()
            else:
                d.pop(chave, None)
        else:
            dias = int(dias or 0)
            d[chave] = {"estado": estado,
                        "ate": (time.strftime("%Y-%m-%d", time.localtime(time.time() + dias * 86400)) if dias > 0 else None),
                        "em": time.strftime("%Y-%m-%d")}
        if not d:
            c.pop(uid, None)
        salvar_json("ciente.json", c)


def ignorar_incompleto(titulo, nome, ignorar):
    """'Nao esta incompleto': guarda (ou tira) o alerta. Se o capitulo mudar de tamanho, ele volta."""
    with TRAVA:
        d = ler_json("incompletos_ignorados.json")
        lista = set(d.get(titulo, []))
        if nome == "*":
            lista.clear()
        else:
            (lista.add if ignorar else lista.discard)(nome)
        d[titulo] = sorted(lista)
        if not d[titulo]:
            d.pop(titulo)
        salvar_json("incompletos_ignorados.json", d)


def ignorar_duplicado(titulo, chave, ignorar):
    """Guarda (ou tira) um alerta de duplicado que voce disse ser falso."""
    with TRAVA:
        d = ler_json("duplicados_ignorados.json")
        lista = set(d.get(titulo, []))
        if chave == "*":
            lista.clear()
        else:
            (lista.add if ignorar else lista.discard)(chave)
        d[titulo] = sorted(lista)
        if not d[titulo]:
            d.pop(titulo)
        salvar_json("duplicados_ignorados.json", d)


def duplicados(caps):
    """Capitulo x inteiro + partes x.1, x.2... (2 ou mais) = provavel duplicado.
    A 'chave' muda se aparecer uma parte nova, e ai o alerta volta."""
    grupos = {}
    for c in caps:
        if c["n"] is not None:
            grupos.setdefault(int(c["n"]), []).append(c)
    achados = []
    for x, cs in sorted(grupos.items()):
        inteiro = next((c for c in cs if c["n"] == x), None)
        partes = [c for c in cs if c["n"] != x]
        if inteiro and len(partes) >= 2:
            pp = sum(c["paginas"] for c in partes)
            achados.append({
                "chave": "|".join([inteiro["nome"]] + [c["nome"] for c in partes]),
                "inteiro": inteiro["nome"], "paginas": inteiro["paginas"],
                "partes": [c["nome"] for c in partes], "paginas_partes": pp,
                "parecido": abs(pp - inteiro["paginas"]) <= max(3, 0.25 * inteiro["paginas"]),
            })
    return achados


def _n(x):
    x = float(x)
    return int(x) if x == int(x) else x


ORIGEM_DA_FONTE = {"Estimativa por páginas": "Estimativa", "Média dos volumes": "Média dos volumes"}


def origens_novas(antigo, volumes, rotulo, so_estes=None):
    """Origem de cada volume depois de uma mudanca: volume com a mesma faixa de antes mantem
    a origem antiga; o resto (ou so 'so_estes') ganha 'rotulo'."""
    velhas = antigo.get("origem_volumes", {})
    faixas_velhas = {v: [float(a), float(b)] for v, (a, b) in antigo.get("volumes", {}).items()}
    res = {}
    for v, (a, b) in volumes.items():
        mesma = faixas_velhas.get(v) == [float(a), float(b)] and v in velhas
        if so_estes is not None:
            res[v] = rotulo if v in so_estes else velhas.get(v, rotulo)
        else:
            res[v] = velhas[v] if mesma else rotulo
    return res


def salvar_manual(titulo, volumes, ignorar, de_lista=False, incompletos=None):
    """Divisao feita por voce no painel (no editor, ou pela lista colada: de_lista)."""
    limpos = {}
    for v, faixa in volumes.items():
        if not str(v).isdigit() or float(faixa[1]) < float(faixa[0]):
            raise ValueError(f"volume {v} invalido")
        limpos[str(int(v))] = [_n(faixa[0]), _n(faixa[1])]
    ordem = sorted(limpos.items(), key=lambda kv: int(kv[0]))
    for (v1, (a1, b1)), (v2, (a2, b2)) in zip(ordem, ordem[1:]):
        if a2 <= b1:
            raise ValueError(f"os volumes {v1} ({a1:g}-{b1:g}) e {v2} ({a2:g}-{b2:g}) se sobrepoem")
    with TRAVA:
        mapa = ler_mapa()
        guardar_historico(titulo, mapa, "divisao manual")
        antigo = mapa.get(titulo, {})
        novo = {
            "fonte": (f"lista colada por voce no painel em {time.strftime('%d/%m/%Y')}" if de_lista else
                      f"manual - feita por voce no painel em {time.strftime('%d/%m/%Y')}"),
            "confianca": "alta (manual)",
            "volumes": dict(ordem),
            "origem_volumes": origens_novas(antigo, dict(ordem), "Manual"),    # editor ou lista: "Manual" (4d)
        }
        if ignorar:
            novo["ignorar"] = sorted(set(ignorar))
        marcados = sorted({str(int(v)) for v in (incompletos or []) if str(int(v)) in novo["volumes"]}, key=int)
        if marcados:
            novo["volumes_incompletos"] = marcados
        if "obs" in antigo:
            novo["obs"] = antigo["obs"]
        antes_conf = {v: o for v, o in (antigo.get("origem_antes_conferida") or {}).items()
                      if novo["origem_volumes"].get(v) == CONFERIDA}
        if antes_conf:
            novo["origem_antes_conferida"] = antes_conf
        mapa[titulo] = novo
        salvar_mapa(mapa)


def marcar_conferidos(titulo, faixa):
    """Voce diz quais volumes conferiu no sumario oficial ('1-25', 'todos', 'nenhum'): esses viram
    'Conferida por você' (contam como oficial, ✅); os de fora que estavam conferidos voltam para a
    origem de antes. Devolve {'conferidos': [...], 'mudou': n}."""
    faixas = importacao.ler_faixas(faixa)
    with TRAVA:
        mapa = ler_mapa()
        div = mapa.get(titulo)
        if not div or not div.get("volumes"):
            raise ValueError("este título ainda não tem divisão em volumes")
        novo = copy.deepcopy(div)
        origens = novo.setdefault("origem_volumes", {})
        antes = novo.setdefault("origem_antes_conferida", {})
        mudou = 0
        for v in novo["volumes"]:
            atual = origens.get(v) or "Suas pastas"
            if importacao.na_faixa(int(v), faixas):
                if atual != CONFERIDA:
                    antes[v] = atual
                    origens[v] = CONFERIDA
                    mudou += 1
            elif atual == CONFERIDA:
                origens[v] = antes.pop(v, None) or "Manual"
                mudou += 1
        if not antes:
            novo.pop("origem_antes_conferida", None)
        if mudou:
            guardar_historico(titulo, mapa, "volumes conferidos por você")
            mapa[titulo] = novo
            salvar_mapa(mapa)
        return {"conferidos": sorted((int(v) for v, o in origens.items() if o == CONFERIDA)), "mudou": mudou}


CONFERIDA = "Conferida por você"      # voce conferiu no sumario oficial (etapa 3, 11/11/2026)
def extras_da_marcacao(registro, capitulos):
    """Selo e item de menu que uma extensao de marcacao poe no titulo (nada, sem extensao)."""
    saida = {}
    for nome, chave in (("selo", "selo_extra"), ("menu", "menu_extra")):
        f = importacao._ext(nome)
        if f:
            try:
                saida[chave] = f(registro or {}, capitulos)
            except Exception:
                pass
    return saida


def origens_oficiais():
    """Origens que contam como oficiais: as fontes oficiais (fontes.py), o volume que veio fechado
    (.cbz = certeza) e o que voce conferiu no sumario."""
    return registro_fontes.oficiais() + (registro_fontes.IMPORTADO, CONFERIDA)
SUAS = ("Manual", "Suas pastas")   # sua divisao "de olho": neutra (nao conta como estimativa)


def qualidade_divisao(volumes, caps, soltos, ignorar, lancados):
    """Qualidade da divisao em volumes:
      'perfeito'     todos os volumes de fonte oficial (ou conferidos por voce) e nada fora do lugar
      'completo_sua' cobre tudo; alem dos oficiais, so divisao manual: neutra
      'completo'     cobre tudo, mas algum volume e estimativa (ou divisao de fora das fontes do app)
      'incompleto'   falta volume no meio, capitulo solto que ja devia estar num volume
                     lancado, ou volume marcado 'faltam capitulos'
      'sem divisao'  nenhum volume
    Devolve (nivel, motivos)."""
    if not volumes:
        return "sem divisão", ["nenhum volume no mapa"]
    motivos = []
    nums = sorted(v["volume"] for v in volumes)
    buracos = [k for k in range(nums[0], nums[-1] + 1) if k not in nums]
    if buracos:
        motivos.append("falta o vol. " + ", ".join(map(str, buracos)))
    marcados = [v["volume"] for v in volumes if v.get("marcado_incompleto")]
    if marcados:
        motivos.append("faltam capítulos no vol. " + ", ".join(map(str, marcados)))
    fim = max(float(v["ate"]) for v in volumes)
    por_nome = {c["nome"]: c for c in caps}
    soltos_reais = [n for n in soltos if n not in ignorar and por_nome.get(n, {}).get("n") is not None]
    dentro = [n for n in soltos_reais if por_nome[n]["n"] <= fim]
    if dentro:
        motivos.append(f"{len(dentro)} capítulo(s) solto(s) no meio dos volumes")
    if lancados and lancados > nums[-1] and any(por_nome[n]["n"] > fim for n in soltos_reais):
        motivos.append(f"já saiu o vol. {nums[-1] + 1} e há capítulos soltos depois do vol. {nums[-1]}")
    if motivos:
        return "incompleto", motivos
    nao_oficiais = [v["volume"] for v in volumes if not str(v.get("origem") or "").startswith(origens_oficiais())]
    if nao_oficiais:
        origens = sorted({str(v.get("origem") or "?") for v in volumes if v["volume"] in nao_oficiais})
        nivel = "completo_sua" if all(o.startswith(SUAS) for o in origens) else "completo"
        return nivel, [f"{len(nao_oficiais)} de {len(volumes)} volumes por " + " / ".join(origens)]
    conferidos = sum(1 for v in volumes if str(v.get("origem") or "").startswith(CONFERIDA))
    return "perfeito", ["todos os volumes com a divisão de fonte oficial" +
                        (f" ({conferidos} conferido{'s' if conferidos > 1 else ''} por você)" if conferidos else "")]


def formato_do_titulo(tdir, caps):
    """Como o titulo veio: 'por capítulos' (uma pasta por capitulo), 'volume completo'
    (cada pasta ou .cbz e um volume inteiro) ou 'misto'."""
    arquivos = [f for f in tdir.iterdir() if f.is_file() and f.suffix.lower() in (".cbz", ".zip", ".cbr", ".rar")]
    soltas = [c for c in caps if not c["pasta_volume"]]  # pastas direto no titulo
    if not soltas:
        return "volume completo" if arquivos else ("por capítulos" if caps else None)
    tams = sorted(c["paginas"] for c in soltas)
    mediana = tams[len(tams) // 2]
    nomes_vol = sum(1 for c in soltas if re.search(r"(^|\W)(v|vol|volume)\s*\.?\s*\d+", c["nome"], re.I))
    # o nome manda: pasta "Chapter 12" e capitulo, mesmo que seja grande (manhwa tem capitulos longos)
    nomes_cap = sum(1 for c in soltas if re.search(r"(^|\W)(chapter|ch|cap|capitulo|capítulo|episode|ep)\s*\.?\s*\d+", c["nome"], re.I))
    if nomes_cap > len(soltas) / 2:
        em_volume = False
    else:
        em_volume = nomes_vol > len(soltas) / 2 or mediana >= 70
    if arquivos and not em_volume:
        return "misto"
    return "volume completo" if em_volume else "por capítulos"


def mudar_formato(titulo, formato):
    """Voce corrige o formato detectado. Vazio = volta ao automatico."""
    with TRAVA:
        f = ler_json("formato_titulos.json")
        if formato in ("por capítulos", "volume completo", "misto"):
            f[titulo] = formato
        else:
            f.pop(titulo, None)
        salvar_json("formato_titulos.json", f)


def agrupar_pela_media(titulo):
    """Sugere volumes seus para os capitulos soltos depois do ultimo volume, usando a media
    de paginas dos ultimos volumes completos (sem buscar nada na internet)."""
    info = ler_mapa().get(titulo, {})
    vols = sorted(((int(v), float(a), float(b)) for v, (a, b) in info.get("volumes", {}).items()), key=lambda x: x[1])
    if not vols:
        raise ValueError("o titulo ainda nao tem volumes para tirar a media")
    caps = [c for c in capitulos_da_pasta(dir_titulo(titulo)) if c["n"] is not None and c["nome"] not in set(info.get("ignorar", []))]
    somas = []
    for i, (v, a, b) in enumerate(vols):
        prox = vols[i + 1][1] if i + 1 < len(vols) else math.floor(b) + 1
        dentro = [c for c in caps if a <= c["n"] < prox]
        tem = {int(c["n"]) for c in dentro}
        if dentro and all(k in tem for k in range(int(a), int(b) + 1)):
            somas.append(sum(c["paginas"] for c in dentro))
    base = somas[-5:]
    if not base:
        raise ValueError("nenhum volume completo para tirar a media")
    media = sum(base) / len(base)
    fim = math.floor(vols[-1][2]) + 1
    blocos = []
    for c in caps:
        if c["n"] < fim:
            continue
        if blocos and int(c["n"]) == int(blocos[-1][0]):   # x.5 e 'x - Extra' vao junto do x
            blocos[-1][1] = c["n"]
            blocos[-1][2] += c["paginas"]
        else:
            blocos.append([c["n"], c["n"], c["paginas"]])
    novos, ocupacao, i, v = {}, {}, 0, vols[-1][0]
    while i < len(blocos):
        ini, soma = i, 0
        while i < len(blocos) and (soma == 0 or abs(soma + blocos[i][2] - media) <= abs(soma - media)):
            soma += blocos[i][2]
            i += 1
        if soma < 0.85 * media:  # nao fecha um volume com o que sobrou
            i = ini
            break
        v += 1
        novos[str(v)] = [_n(blocos[ini][0]), _n(blocos[i - 1][1])]
        ocupacao[str(v)] = round(soma / media, 2)
    res = {"fonte": "Média dos volumes", "pagina": f"média de {media:.0f} pág. dos últimos {len(base)} volumes completos",
           "volumes": {**{k: list(x) for k, x in info.get("volumes", {}).items()}, **novos},
           "estimados": list(novos), "ocupacao": ocupacao}
    if i < len(blocos):
        res["sobrando"] = f"caps. {blocos[i][0]:g} em diante ainda não dão um volume ({sum(b[2] for b in blocos[i:])} de ~{media:.0f} pág.)"
    if not novos:
        res["volumes"] = {}
        res["aviso"] = res.pop("sobrando", "não há capítulos soltos depois do último volume")
    with TRAVA:
        sug = ler_json("sugestoes_volumes.json")
        s = sug.get(titulo) or {"titulo": titulo, "fontes": [], "sugerida": None}
        s.pop("descartada", None)
        s["buscado_em"] = time.strftime("%Y-%m-%d %H:%M")
        s["fontes"] = [f for f in s["fontes"] if f["fonte"] != res["fonte"]] + [res]
        if novos:
            s["sugerida"] = res["fonte"]
        sug[titulo] = s
        salvar_json("sugestoes_volumes.json", sug)


def nomes_das_sugestoes(lista):
    """O nome de cada sugestao na tela: fonte oficial do app ou estimativa pelo nome; extensao (ou nome
    que nao e mais de fonte oficial) = 'Outra fonte' (numerada, se houver mais de uma)."""
    vis = [registro_fontes.fonte_visivel(f.get("fonte")) for f in lista]
    outras = [i for i, n in enumerate(vis) if n.startswith(registro_fontes.OUTRA)]
    for k, i in enumerate(outras, 1):
        vis[i] = registro_fontes.OUTRA if len(outras) == 1 else f"{registro_fontes.OUTRA} {k}"
    return vis


def aprovar(titulo, fonte):
    with TRAVA:
        sug = ler_json("sugestoes_volumes.json")
        r = sug.get(titulo)
        lista = (r or {}).get("fontes", [])
        visiveis = nomes_das_sugestoes(lista)
        f = next((x for x, n in zip(lista, visiveis) if n == fonte), None)
        if not f or not f["volumes"]:
            raise ValueError("sugestao nao encontrada")
        outras = [n for x, n in zip(lista, visiveis) if x is not f and x["volumes"] and
                  any(x["volumes"].get(v) == faixa for v, faixa in f["volumes"].items())]
        oficial = fonte in registro_fontes.oficiais() or fonte.startswith(("Estimativa", "Média dos volumes"))
        detalhe = (f.get("pagina") or f.get("wiki") or f.get("escolhido") or "") if oficial else ""
        mapa = ler_mapa()
        guardar_historico(titulo, mapa, f"aprovou {fonte}")
        antigo = mapa.get(titulo, {})
        novo = {
            "fonte": f"{fonte}{' (' + detalhe + ')' if detalhe else ''} - busca automatica, aprovada por voce em {time.strftime('%d/%m/%Y')}",
            "confianca": (f"alta (confere com {', '.join(outras)})" if outras else "media (uma fonte so, aprovada por voce)"),
            "volumes": f["volumes"],
        }
        if fonte.startswith("Estimativa"):
            novo["fonte"] = (f"ESTIMATIVA por paginas ({detalhe}) - sua regra: soma sem passar do volume; "
                             f"aprovada por voce em {time.strftime('%d/%m/%Y')}")
            novo["confianca"] = "media (estimativa por paginas, aprovada por voce)"
            if f.get("estimados") and antigo.get("volumes"):
                novo["obs"] = f"Vols. {f['estimados'][0]}-{f['estimados'][-1]} estimados por paginas."
        rotulo = ORIGEM_DA_FONTE.get(fonte, fonte) if oficial else registro_fontes.DIVISAO_SUA
        if f.get("estimados") is not None:  # estimativa/media: so os volumes novos mudam de origem
            novo["origem_volumes"] = origens_novas(antigo, f["volumes"], rotulo, so_estes=set(f["estimados"]))
        else:  # volumes com a mesma faixa de antes mantem a origem antiga
            novo["origem_volumes"] = origens_novas(antigo, f["volumes"], rotulo)
        if fonte == "Média dos volumes":
            novo["fonte"] = f"Agrupamento pela media de paginas - aprovado por voce em {time.strftime('%d/%m/%Y')}"
            novo["confianca"] = antigo.get("confianca", "media")
            for chave in ("fonte",):
                if antigo.get(chave):
                    novo[chave] = antigo[chave] + f" + caps. soltos agrupados pela media ({time.strftime('%d/%m/%Y')})"
        faixas_velhas = {v: [float(a), float(b)] for v, (a, b) in antigo.get("volumes", {}).items()}
        manter = [v for v in antigo.get("volumes_incompletos", [])
                  if v in novo["volumes"] and [float(x) for x in novo["volumes"][v]] == faixas_velhas.get(v)]
        if manter:
            novo["volumes_incompletos"] = manter
        for chave in ("ignorar", "obs"):
            if chave in antigo:
                novo[chave] = (antigo[chave] + " " + novo[chave]) if chave == "obs" and "obs" in novo else antigo[chave]
        mapa[titulo] = novo
        salvar_mapa(mapa)
        sug.pop(titulo, None)
        salvar_json("sugestoes_volumes.json", sug)


def descartar(titulo):
    with TRAVA:
        sug = ler_json("sugestoes_volumes.json")
        if titulo in sug:
            sug[titulo]["descartada"] = True
            salvar_json("sugestoes_volumes.json", sug)


def numero(nome):
    m = re.search(r"(\d+(?:\.\d+)?)\s*$", nome) or re.search(r"(\d+(?:\.\d+)?)", nome)
    return float(m.group(1)) if m else None


def ler_json(nome):
    p = DADOS / nome
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def fmt(n):
    return f"{n:g}" if n is not None else None


def capitulos_da_pasta(titulo_dir):
    """Todos os capitulos que voce tem: soltos e dentro de pastas Volume NN."""
    caps = []
    for item in titulo_dir.iterdir():
        if not item.is_dir() or item.name.startswith("."):
            continue
        if importacao.eh_pasta_volume(item.name):          # 'Volume 05' ou 'Titulo - Volume 05'
            for c in item.iterdir():
                if c.is_dir():
                    caps.append({"nome": c.name, "n": numero(c.name), "pasta_volume": item.name, "caminho": c})
        else:
            caps.append({"nome": item.name, "n": numero(item.name), "pasta_volume": None, "caminho": item})
    for c in caps:
        caminho = c.pop("caminho")
        c["rel"] = str(caminho.relative_to(titulo_dir))
        c["paginas"] = sum(1 for f in caminho.iterdir() if f.suffix.lower() in IMG)
    caps.sort(key=lambda c: (c["n"] is None, c["n"] or 0, c["nome"]))
    return caps


def data_iso(d):
    """'dd/mm/aaaa' ou 'mm/aaaa' -> 'aaaa-mm-dd' (para ordenar)."""
    p = (d or "").split("/")
    if len(p) == 3:
        return f"{p[2]}-{p[1]}-{p[0]}"
    if len(p) == 2:
        return f"{p[1]}-{p[0]}-01"
    return None


def url_capa(rel):
    """Endereco da capa com a data do arquivo: se a capa for trocada, o navegador
    nao mostra a antiga guardada no cache."""
    if not rel:
        return None
    arq = DADOS / "capas" / rel
    v = int(arq.stat().st_mtime) if arq.exists() else 0
    return f"/capas/{urllib.parse.quote(rel)}?v={v}"


def capa_do_volume(titulo, capitulos, capa_baixada, raiz=0):
    """Se o volume ja vem inteiro (uma pasta com muitas paginas), usa a 1a pagina dele;
    senao, a capa baixada (fontes de capas)."""
    if capitulos and capitulos[0]["paginas"] >= 90:
        return "/primeira?" + urllib.parse.urlencode({"t": titulo, "c": capitulos[0]["rel"], "r": raiz})
    return url_capa(capa_baixada)


ULTIMOS_DADOS = {"gravado": 0.0}


def montar_dados():
    busca_mensal_se_precisar()
    d = _montar_dados()
    guardar_ultimos_dados(d)
    return d


def guardar_ultimos_dados(d):
    """Guarda a ultima biblioteca lida (dados/ultima_biblioteca.json, no maximo 1x por minuto): ao abrir o
    app ela aparece na hora, enquanto a leitura nova (lenta logo depois de ligar o PC) roda por tras."""
    agora = time.time()
    if agora - ULTIMOS_DADOS["gravado"] < 60:
        return
    ULTIMOS_DADOS["gravado"] = agora
    try:
        tmp = DADOS / "ultima_biblioteca.json.tmp"
        tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        tmp.replace(DADOS / "ultima_biblioteca.json")
    except OSError:
        pass


def ultimos_dados():
    """A ultima biblioteca guardada (com 'guardada': True) ou None."""
    try:
        d = json.loads((DADOS / "ultima_biblioteca.json").read_text(encoding="utf-8"))
        d["guardada"] = True
        return d
    except (OSError, ValueError):
        return None


def _montar_dados():
    mapa = ler_mapa()
    paginas = ler_json("paginas_volumes.json")
    sugestoes = ler_json("sugestoes_volumes.json")
    infos = ler_json("info_series.json")
    historico = ler_json("historico_mapa.json")
    leitor = ler_json("leitor_enviados.json")
    dup_ignorados = ler_json("duplicados_ignorados.json")
    inc_ignorados = ler_json("incompletos_ignorados.json")
    formatos = ler_json("formato_titulos.json")
    idx_capas = ler_json("capas/indice.json")
    fixas = ler_json("series_fixas.json")
    anime_manual = ler_json("anime_manual.json")
    titulos = []
    raizes = pastas()
    erros = [f"Pasta nao encontrada: {r}" for r in raizes if not r.is_dir()]
    lista = [(i, p) for i, r in enumerate(raizes) if r.is_dir() for p in r.iterdir() if p.is_dir() and not p.name.startswith(".")]
    vezes = {}
    for _, p in lista:
        vezes[p.name] = vezes.get(p.name, 0) + 1
    for raiz, tdir in sorted(lista, key=lambda x: (x[1].name.lower(), x[0])):
        caps = capitulos_da_pasta(tdir)
        info = mapa.get(tdir.name, {})
        ignorar = set(info.get("ignorar", []))
        pags_vol = {int(v): p for v, p in paginas.get(tdir.name, [])}
        vols_def = {int(v): (a, b) for v, (a, b) in info.get("volumes", {}).items()}
        # Pastas "Volume NN" que ja existem e nao estao no mapa (ex.: as que voce montou)
        for c in caps:
            v = importacao.numero_pasta_volume(c["pasta_volume"] or "")
            if v is not None and c["n"] is not None and v not in info.get("volumes", {}) and str(v) not in info.get("volumes", {}):
                a, b = vols_def.get(v, (c["n"], c["n"]))
                vols_def[v] = (min(a, c["n"]), max(b, c["n"]))
        vols_def = sorted(((v, a, b) for v, (a, b) in vols_def.items()), key=lambda x: x[1])
        cbz = {f.stem for f in tdir.iterdir() if f.is_file() and f.suffix.lower() in (".cbz", ".zip")}
        if usando_biblioteca():          # os .cbz gerados ficam na pasta dos .cbz, nao no titulo
            pcbz = pasta_cbz() / tdir.name
            if pcbz.is_dir():
                cbz |= {f.stem for f in pcbz.iterdir() if f.is_file() and f.suffix.lower() == ".cbz"}

        cp = idx_capas.get(tdir.name) or {}
        volumes, usados = [], set()
        gerados = (importacao.ler_serie(tdir).get("cbz") or {}) if usando_biblioteca() else {}
        versoes_leitor = ler_json("leitor_versoes.json") if gerados else {}
        md_guardado = metadados._ler(metadados.ARQUIVO).get(tdir.name) if gerados else None
        for i, (v, a, b) in enumerate(vols_def):
            prox = vols_def[i + 1][1] if i + 1 < len(vols_def) else math.floor(b) + 1
            dentro = [c for c in caps if c["n"] is not None and a <= c["n"] < prox and c["nome"] not in ignorar]
            usados.update(c["nome"] for c in dentro)
            tem_int = {int(c["n"]) for c in dentro}
            faltando = [k for k in range(int(a), int(b) + 1) if k not in tem_int]
            pastas_do_volume = (f"Volume {v:02d}", organizar.nome_pasta(tdir.name, v))
            organizados = sum(1 for c in dentro if c["pasta_volume"] in pastas_do_volume)
            volumes.append({
                "volume": v,
                "de": fmt(a), "ate": fmt(b),
                "capitulos": [{"nome": c["nome"], "paginas": c["paginas"], "no_lugar": c["pasta_volume"] in pastas_do_volume} for c in dentro],
                "faltando": faltando,
                "paginas_caps": sum(c["paginas"] for c in dentro),
                "paginas_volume": pags_vol.get(v),
                "status": ("organizado" if dentro and organizados == len(dentro) else
                           "parcial" if organizados else "proposto"),
                "cbz": any(re.search(rf"Volume\s*0*{v}\b", s, re.I) for s in cbz),
                "cbz_desatualizado": (cbz_desatualizado(tdir, tdir.name, v, gerados[str(v)], infos.get(tdir.name) or {}, md_guardado)
                                      if str(v) in gerados and gerar_cbz.caminho_cbz(pasta_cbz(), tdir.name, v).is_file() else []),
                "leitor": str(v) in leitor.get(tdir.name, []),
                "leitor_desatualizado": bool(gerados) and leitor_desatualizado(tdir.name, v, versoes_leitor, leitor.get(tdir.name, [])),
                "capa": capa_do_volume(tdir.name, dentro, cp.get("volumes", {}).get(str(v)), raiz),
                "origem": (registro_fontes.origem_visivel(info.get("origem_volumes", {}).get(str(v)))
                           or ("Suas pastas" if str(v) not in info.get("volumes", {}) else None)),
                "marcado_incompleto": str(v) in info.get("volumes_incompletos", []),
            })

        com_caps = [vv for vv in volumes if vv["capitulos"]]
        ultimo_vol = com_caps[-1] if com_caps else None
        # aviso automatico: ultimo volume bem menor que a media dos anteriores (so sugestao)
        if ultimo_vol and not ultimo_vol["marcado_incompleto"] and len(com_caps) >= 3:
            ant = [vv["paginas_caps"] for vv in com_caps[-4:-1] if not vv["faltando"]]
            if ant and ultimo_vol["paginas_caps"] < 0.75 * (sum(ant) / len(ant)):
                ultimo_vol["parece_incompleto"] = round(ultimo_vol["paginas_caps"] / (sum(ant) / len(ant)), 2)
        formato_auto = formato_do_titulo(tdir, caps)
        nums = [c["n"] for c in caps if c["n"] is not None]
        soltos = [c["nome"] for c in caps if c["nome"] not in usados]
        # organizado antes e a divisao mudou: capitulo numa pasta de volume que nao e a dele
        lugar = {cc["nome"]: vv["volume"] for vv in volumes for cc in vv["capitulos"]}
        fora_do_lugar = [c["nome"] for c in caps if c["pasta_volume"]
                         and importacao.numero_pasta_volume(c["pasta_volume"]) != lugar.get(c["nome"])]

        # Sugestao da busca automatica (se houver e nao foi descartada)
        s = sugestoes.get(tdir.name)
        sugestao = None
        if s and not s.get("descartada"):
            atual = {str(v): [a, b] for v, (a, b) in info.get("volumes", {}).items()}
            fontes = []
            for f, nome in zip(s["fontes"], nomes_das_sugestoes(s["fontes"])):
                vols = f.get("volumes", {})
                oficial = nome == f["fonte"] and not nome.startswith(registro_fontes.OUTRA)
                fontes.append({
                    "fonte": nome, "link": f.get("link") if oficial else None,
                    "aviso": f.get("aviso") if oficial else ("não achou a divisão" if not vols else None),
                    "detalhe": (f.get("pagina") or f.get("wiki") or f.get("escolhido")) if oficial else None,
                    "ocupacao": f.get("ocupacao"), "estimados": f.get("estimados"), "sobrando": f.get("sobrando"),
                    "conferir": f.get("conferir"),
                    "volumes": vols, "batem": f.get("volumes_que_batem", 0),
                    "novos": sum(1 for v in vols if v not in atual),
                    "diferentes": sum(1 for v, fx in vols.items() if v in atual and atual[v] != fx),
                })
            sug = dict(zip((f["fonte"] for f in s["fontes"]), nomes_das_sugestoes(s["fontes"]))).get(s.get("sugerida"))
            sugestao = {"buscado_em": s.get("buscado_em"), "sugerida": sug, "fontes": fontes,
                        "volumes_novos": s.get("volumes_novos")}
        elif BUSCA_AUTOMATICA and not info and not s and caps:
            enfileirar(tdir.name)
        if BUSCA_AUTOMATICA and tdir.name not in infos and caps:
            enfileirar(tdir.name, "info")
        if BUSCA_AUTOMATICA and tdir.name not in idx_capas and tdir.name in infos and caps:
            enfileirar(tdir.name, "capas")
        datas = [((infos.get(tdir.name) or {}).get("lancamentos") or {}).get(p) or {} for p in ("japao", "eua")]
        ult_lanc = max((data_iso(d.get("data")) for d in datas if d.get("data")), default=None)
        vol_de = {c["nome"]: vv["volume"] for vv in volumes for c in vv["capitulos"]}
        dups, ign = duplicados(caps), set(dup_ignorados.get(tdir.name, []))
        incs, pag_normal = capitulos_incompletos(caps)
        # a chave guarda o tamanho: se voce baixar de novo e o tamanho mudar, o alerta volta
        ign_inc = set(inc_ignorados.get(tdir.name, []))
        for x in incs:
            x["chave"] = f"{x['nome']}|{x['paginas']}"

        titulos.append({
            "sugestao": sugestao,
            "busca": ESTADO_BUSCA.get(tdir.name),
            "titulo": tdir.name,
            "uid": f"{raiz}|{tdir.name}",
            "raiz": raiz,
            "pasta_raiz": str(raizes[raiz]),
            "em_outra_pasta": vezes[tdir.name] > 1,
            "serie_fixa": " + ".join(f"{k}: {v}" for k, v in fixas.get(tdir.name, {}).items()) or None,
            "fonte": info.get("fonte", "sem divisao por volume ainda"),
            "confianca": info.get("confianca", "-" if info else "sem dados"),
            "obs": info.get("obs"),
            "total_capitulos": len(caps),
            "volumes_mapeados": len(volumes),
            "volumes_publicados": max(pags_vol) if pags_vol else None,
            "ultimo_capitulo": fmt(max(nums)) if nums else None,
            "ultimo_capitulo_nome": next((c["nome"] for c in reversed(caps) if c["n"] is not None), None),
            "ultimo_volume": ultimo_vol["volume"] if ultimo_vol else None,
            "ultimo_volume_completo": bool(ultimo_vol and not ultimo_vol["faltando"] and not ultimo_vol["marcado_incompleto"]),
            "formato": formatos.get(tdir.name) or formato_auto,
            "formato_auto": formato_auto,
            "formato_corrigido": tdir.name in formatos,
            "qualidade": qualidade_divisao(volumes, caps, soltos, ignorar,
                                           ((((infos.get(tdir.name) or {}).get("lancamentos") or {}).get("japao") or {}).get("volumes"))),
            "fora_do_lugar": fora_do_lugar,
            "cbz_desatualizados": [vv["volume"] for vv in volumes if vv.get("cbz_desatualizado")],
            "leitor_desatualizados": [vv["volume"] for vv in volumes if vv.get("leitor_desatualizado")],
            "volumes_organizados": sum(1 for vv in volumes if vv["status"] == "organizado"),
            # de onde vieram os capitulos (volume fechado ou soltos): so na biblioteca organizada
            "origem_capitulos": (importacao.resumo_formato(registro_tdir := importacao.ler_serie(tdir).get("capitulos"),
                                                           caps_tdir := [(c["nome"], c["n"]) for c in caps])
                                 if usando_biblioteca() else None),
            # selo e item de menu de uma extensao de marcacao (se houver)
            **(extras_da_marcacao(registro_tdir, caps_tdir) if usando_biblioteca() else {}),
            "fora_de_volume": soltos,
            "volumes": volumes,
            "duplicados": [d for d in dups if d["chave"] not in ign],
            "duplicados_ignorados": sum(1 for d in dups if d["chave"] in ign),
            "incompletos": [x for x in incs if x["chave"] not in ign_inc],
            "incompletos_ignorados": sum(1 for x in incs if x["chave"] in ign_inc),
            "pag_normal": pag_normal,
            "leitor_enviados": len(leitor.get(tdir.name, [])),
            "info": infos.get(tdir.name),
            "anime": anime_do_titulo((infos.get(tdir.name) or {}).get("anime"), anime_manual.get(tdir.name),
                                     vols_def, nums, (infos.get(tdir.name) or {}).get("lingua")),
            "busca_info": ESTADO_INFO.get(tdir.name),
            "busca_capas": ESTADO_CAPAS.get(tdir.name),
            "capa": (url_capa(cp["capa"]) if cp.get("capa") else
                     next((vv["capa"] for vv in volumes if vv["capa"]), None)),
            "adicionado_em": time.strftime("%Y-%m-%d", time.localtime(tdir.stat().st_ctime)),
            "ultimo_lancamento": ult_lanc,
            "ano_inicio": ((infos.get(tdir.name) or {}).get("mangadex") or {}).get("ano"),
            "historico": (historico.get(tdir.name) or [{}])[-1].get("motivo"),
            "paginas_publicadas": {str(v): p for v, p in sorted(pags_vol.items())},
            "paginas_ajustadas": paginas.get("_ajustes", {}).get(tdir.name, {}),
            "todos_capitulos": [{"nome": c["nome"], "n": c["n"], "paginas": c["paginas"],
                                 "volume": vol_de.get(c["nome"])} for c in caps],
        })
    return {"versao": VERSAO, "pasta": str(raizes[0]) if raizes else "", "pastas": [str(r) for r in raizes], "titulos": titulos,
            "ciente": ler_json("ciente.json"), "hoje": time.strftime("%Y-%m-%d"),
            "busca_geral": {**BUSCA_GERAL, "rodando": BUSCA_GERAL["total"] > BUSCA_GERAL["feitos"],
                            "ultima": ler_json("config.json").get("ultima_busca_novos"),
                            "intervalo": intervalo_busca()},
            "biblioteca": str(biblioteca()), "biblioteca_existe": biblioteca().is_dir(), "pasta_cbz": str(pasta_cbz()),
            "origens": [str(o) for o in origens()], "usar_biblioteca": usando_biblioteca(),
            # primeira vez: nenhuma pasta de origem e a biblioteca ainda nao e usada -> a tela pede a pasta
            "primeira_vez": not origens() and not usando_biblioteca(),
            # fontes da internet (item 4b): a tela monta textos, Configuracoes e as cores das origens
            "fontes": registro_fontes.todas(), "fontes_oficiais": list(origens_oficiais()),
            "pasta_extensoes": str(registro_fontes.pasta_extensoes() or ""), "erros_extensoes": registro_fontes.erros_extensoes(),
            "importacao": {**importacao.config(), "rodando": importacao.estado().get("rodando", False)},
            **({"erro": " · ".join(erros)} if erros else {})}


class Handler(BaseHTTPRequestHandler):
    def _enviar(self, corpo, tipo):
        dados = corpo.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", tipo + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def do_GET(self):
        if self.path.startswith("/api/ping"):
            ULTIMO_PING[0] = time.time()
            self._enviar(json.dumps({"ok": True}), "application/json")
            return
        if self.path.startswith(("/api/importar/", "/api/biblioteca/", "/api/leitor/")):
            return self._get_importar()
        if self.path.split("?")[0] == "/sw.js":
            dados = (AQUI / "icone" / "sw.js").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/javascript; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Service-Worker-Allowed", "/")
            self.send_header("Content-Length", str(len(dados)))
            self.end_headers()
            self.wfile.write(dados)
            return
        if self.path.split("?")[0] == "/ligando.html":
            self._enviar((AQUI / "icone" / "ligando.html").read_text(encoding="utf-8"), "text/html")
            return
        if self.path.startswith("/api/dados") and "guardada=1" in self.path:
            d = ultimos_dados()                       # abrir o app: a ultima biblioteca, na hora
            return self._enviar(json.dumps(d or {"guardada": False}, ensure_ascii=False), "application/json")
        if self.path.startswith("/api/dados"):
            try:
                self._enviar(json.dumps(montar_dados(), ensure_ascii=False), "application/json")
            except Exception as e:
                self._enviar(json.dumps({"erro": str(e), "titulos": []}), "application/json")
        elif self.path in ("/", "/index.html"):
            self._enviar((AQUI / "painel_mangas.html").read_text(encoding="utf-8"), "text/html")
        elif self.path.split("?")[0] == "/manifest.webmanifest":
            self._enviar((AQUI / "icone" / "manifest.webmanifest").read_text(encoding="utf-8"), "application/manifest+json")
        elif self.path.startswith("/icone/"):
            base = (AQUI / "icone").resolve()
            arq = (base / urllib.parse.unquote(self.path[len("/icone/"):].split("?")[0])).resolve()
            self._imagem(arq if base in arq.parents else None)
        elif self.path.startswith("/capas/"):
            # capas baixadas (so dentro da pasta capas/)
            base = (DADOS / "capas").resolve()
            arq = (base / urllib.parse.unquote(self.path[len("/capas/"):].split("?")[0])).resolve()
            self._imagem(arq if base in arq.parents else None)
        elif self.path.startswith("/primeira?"):
            # 1a pagina de uma pasta de capitulo/volume (para volumes que ja vem com capa)
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            ps = pastas()
            if not ps:
                return self.send_error(404)
            r = int(q.get("r", ["0"])[0]) if q.get("r", ["0"])[0].isdigit() else 0
            base = ps[r if r < len(ps) else 0].resolve()
            pasta = (base / q.get("t", [""])[0] / q.get("c", [""])[0]).resolve()
            arq = None
            if base in pasta.parents and pasta.is_dir():
                imgs = sorted((f for f in pasta.iterdir() if f.suffix.lower() in IMG),
                              key=lambda f: [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", f.name)])
                arq = imgs[0] if imgs else None
            self._imagem(arq)
        else:
            self.send_error(404)

    def _get_importar(self):
        rota = self.path.split("?")[0]
        try:
            if rota == "/api/importar/origens":
                r = {"esperando": importacao.esperando(origens(), biblioteca(), titulos_conhecidos()), **estado_importacao(),
                     "titulos_biblioteca": sorted({c["titulo"] for c in titulos_conhecidos()})}
            elif rota == "/api/leitor/envio_estado":
                r = estado_envio()
            elif rota == "/api/leitor/estado":
                r = leitor_estado(forcar="forcar=1" in self.path)
            elif rota == "/api/biblioteca/cbz_estado":
                r = gerar_cbz.estado()
            elif rota == "/api/biblioteca/excluidos":
                r = {"excluidos": excluidos() if usando_biblioteca() else []}
            elif rota == "/api/importar/previa_estado":
                r = importacao.estado_previa()
            elif rota == "/api/importar/estado":
                r = estado_importacao()
            elif rota == "/api/importar/miniatura":
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                alvo = q.get("c", [""])[0]
                if "::" in alvo:          # pagina dentro de um .cbz
                    arq = Path(alvo.split("::", 1)[0])
                    imgs = [alvo] if arq.is_file() and arq.suffix.lower() in importacao.ZIP and pode_mostrar(arq) else []
                elif Path(alvo).is_file():     # pagina de um volume em pasta
                    imgs = [alvo] if Path(alvo).suffix.lower() in importacao.IMG and pode_mostrar(alvo) else []
                else:
                    pasta = Path(alvo)
                    imgs = importacao.imagens(pasta) if pasta.is_dir() and pode_mostrar(pasta) else []
                if not imgs:
                    return self.send_error(404)
                try:   # l = largura: miniatura (180) ou a pagina grande para conferir (ate 1600)
                    largura = max(120, min(1600, int(q.get("l", ["180"])[0])))
                except ValueError:
                    largura = 180
                dados = importacao.miniatura(imgs[0], largura)
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(dados)))
                self.end_headers()
                self.wfile.write(dados)
                return
            else:
                return self.send_error(404)
            self._enviar(json.dumps(r, ensure_ascii=False), "application/json")
        except Exception as e:
            self._enviar(json.dumps({"ok": False, "erro": str(e)}), "application/json")

    def _imagem(self, arq):
        if not arq or not arq.is_file() or arq.suffix.lower() not in IMG:
            self.send_error(404)
            return
        dados = arq.read_bytes()
        tipos = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp",
                 ".gif": "image/gif", ".avif": "image/avif", ".bmp": "image/bmp"}
        self.send_response(200)
        self.send_header("Content-Type", tipos.get(arq.suffix.lower(), "application/octet-stream"))
        self.send_header("Cache-Control", "max-age=86400")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def do_POST(self):
        if self.path.startswith("/api/fechei"):          # a janela do app fechou (navigator.sendBeacon)
            FECHOU[0] = time.time()
            self.send_response(204)
            self.end_headers()
            return
        try:
            tamanho = int(self.headers.get("Content-Length") or 0)
            corpo = json.loads(self.rfile.read(tamanho) or b"{}")
            titulo = corpo.get("titulo", "")
            if self.path.startswith(("/api/importar/", "/api/biblioteca/", "/api/leitor/")) or self.path == "/api/modo_biblioteca":
                r = {"ok": True}
                if self.path == "/api/importar/analisar":
                    r.update(importacao.analisar(corpo.get("caminho", "").strip().strip('"'), biblioteca(), titulos_conhecidos()))
                elif self.path == "/api/importar/previa":
                    so = corpo.get("so") if isinstance(corpo.get("so"), list) and corpo.get("so") else None
                    r.update(importacao.previa(corpo.get("caminho", ""), biblioteca(), titulo=corpo.get("titulo"),
                                               conhecidos=titulos_conhecidos(), divisao_de=divisao_atual,
                                               classes=corpo.get("classes") if isinstance(corpo.get("classes"), dict) else None,
                                               so=[str(x) for x in so] if so else None))
                    # veio do Explorer (fora das pastas de origem): a previa pergunta a origem e se apaga
                    r["explorer"] = not da_origem(r["caminho"])
                elif self.path == "/api/importar/analisar_arquivos":
                    r.update(importacao.analisar_arquivos(corpo.get("arquivos"), biblioteca(), titulos_conhecidos()))
                elif self.path == "/api/importar/escolher_cbz":
                    r["arquivos"] = escolher_cbz()
                elif self.path == "/api/importar/escolher_pasta":
                    r["caminho"] = escolher_pasta(importar=True)
                elif self.path == "/api/importar/ajustar_inicio":
                    arq = Path(str(corpo.get("arquivo") or ""))
                    if not ((arq.is_dir() or (arq.is_file() and arq.suffix.lower() in importacao.ZIP)) and pode_mostrar(arq)):
                        raise ValueError("volume não encontrado")
                    sumario.ajustar(arq, corpo.get("capitulo"), corpo.get("delta"))
                elif self.path == "/api/importar/iniciar":
                    iniciar_importacao(corpo.get("itens"), bool(corpo.get("ativar")))
                elif self.path == "/api/importar/parar":
                    importacao.parar()
                elif self.path == "/api/importar/desfazer":
                    if importacao.estado().get("rodando"):
                        raise ValueError("espere a importação terminar")
                    ult = importacao.desfazer_ultima()
                    r["desfeito"] = [resumo_importacao(x) for x in ult["series"]]
                elif self.path == "/api/importar/config":
                    mudar_qualidade(corpo.get("qualidade_jpeg"))
                elif self.path == "/api/modo_biblioteca":
                    mudar_modo_biblioteca(bool(corpo.get("ligado")))
                elif self.path == "/api/biblioteca/organizar_previa":
                    r.update(previa_organizar(corpo.get("titulo")))
                elif self.path == "/api/biblioteca/organizar":
                    r.update(organizar_titulo(corpo.get("titulo"), bool(corpo.get("incluir_incompletos"))))
                elif self.path == "/api/leitor/pastas":
                    r.update(pastas_do_leitor(corpo.get("caminho") or ""))
                elif self.path == "/api/leitor/envio_previa":
                    r.update(previa_envio(corpo.get("titulo"), corpo.get("volumes")))
                elif self.path == "/api/leitor/enviar":
                    r.update(enviar_ao_leitor(corpo.get("titulo"), corpo.get("volumes"), bool(corpo.get("substituir"))))
                elif self.path == "/api/leitor/limpar_fila":
                    limpar_fila_leitor()
                elif self.path == "/api/leitor/wifi":
                    r.update(mudar_leitor_wifi(corpo.get("host"), corpo.get("porta"), bool(corpo.get("desligado"))))
                elif self.path == "/api/leitor/pasta":
                    r.update(mudar_pasta_leitor(corpo.get("caminho")))
                elif self.path == "/api/biblioteca/cbz_previa":
                    r.update(previa_cbz(corpo.get("titulo")))
                elif self.path == "/api/biblioteca/gerar_cbz":
                    r.update(gerar_cbz_titulo(corpo.get("titulo"), corpo.get("volumes"), bool(corpo.get("incluir_incompletos"))))
                elif self.path == "/api/biblioteca/pasta_cbz":
                    mudar_pasta_cbz(corpo.get("caminho"))
                elif self.path == "/api/biblioteca/marcacao":
                    t = importacao.nome_valido(corpo.get("titulo"))
                    f = importacao._ext("aplicar")
                    if not f:
                        raise ValueError("nenhuma extensão de marcação ligada")
                    if not t or not (biblioteca() / t).is_dir():
                        raise ValueError("título não encontrado na biblioteca")
                    r.update(f(biblioteca() / t, corpo.get("resposta")))
                elif self.path == "/api/biblioteca/excluir":
                    r["pasta"] = excluir_titulo(corpo.get("titulo"))
                elif self.path == "/api/biblioteca/restaurar":
                    r["titulo"] = restaurar_excluido(corpo.get("pasta"))
                elif self.path == "/api/biblioteca/apagar_excluido":
                    apagar_excluido(corpo.get("pasta"))
                else:
                    return self.send_error(404)
                self._enviar(json.dumps(r, ensure_ascii=False), "application/json")
                return
            if self.path == "/api/fontes":
                registro_fontes.mudar(str(corpo.get("id") or ""), bool(corpo.get("ligada")))
                self._enviar(json.dumps({"ok": True}), "application/json")
                return
            if self.path == "/api/fontes/pasta":
                registro_fontes.mudar_pasta(corpo.get("caminho"))
                self._enviar(json.dumps({"ok": True}), "application/json")
                return
            if self.path == "/api/pastas":
                mudar_pastas(corpo.get("acao", ""), corpo.get("caminho", ""))
                self._enviar(json.dumps({"ok": True}), "application/json")
                return
            if self.path == "/api/procurar_todos":
                n = procurar_todos("botão")
                self._enviar(json.dumps({"ok": True, "total": n}), "application/json")
                return
            if self.path == "/api/busca_mensal":
                with TRAVA:
                    cfg = ler_json("config.json")
                    dias = int(corpo.get("dias", 30))
                    if dias not in INTERVALOS_BUSCA:
                        raise ValueError("intervalo invalido")
                    cfg["busca_intervalo"] = dias
                    cfg.pop("busca_mensal", None)
                    salvar_json("config.json", cfg)
                self._enviar(json.dumps({"ok": True}), "application/json")
                return
            if self.path == "/api/ciente":
                marcar_ciente(corpo.get("uid", ""), corpo.get("chave", ""), corpo.get("dias", 0),
                              corpo.get("estado", ""), bool(corpo.get("desfazer")))
                self._enviar(json.dumps({"ok": True}), "application/json")
                return
            if self.path == "/api/biblioteca":
                mudar_biblioteca(corpo.get("caminho", ""))
                self._enviar(json.dumps({"ok": True}), "application/json")
                return
            if self.path == "/api/escolher_pasta":
                self._enviar(json.dumps({"ok": True, "caminho": escolher_pasta()}), "application/json")
                return
            if not titulo or Path(titulo).name != titulo or not dir_titulo(titulo, corpo.get("raiz")).is_dir():
                raise ValueError("titulo nao encontrado na pasta")
            if self.path == "/api/buscar":
                enfileirar(titulo)
            elif self.path == "/api/info":
                enfileirar(titulo, "info")
            elif self.path == "/api/estimar":
                enfileirar(titulo, "estimar")
            elif self.path == "/api/estimar0":
                enfileirar(titulo, "estimar0")
            elif self.path == "/api/capas":
                enfileirar(titulo, "capas")
            elif self.path == "/api/agrupar":
                agrupar_pela_media(titulo)
            elif self.path == "/api/conferidos":
                r = marcar_conferidos(titulo, corpo.get("faixa"))
                return self._enviar(json.dumps({"ok": True, **r}, ensure_ascii=False), "application/json")
            elif self.path == "/api/anime":
                salvar_anime_manual(titulo, corpo.get("capitulo"))
            elif self.path == "/api/serie":
                fixar_serie(titulo, corpo.get("link", ""))
            elif self.path == "/api/incompleto":
                ignorar_incompleto(titulo, corpo.get("chave", ""), bool(corpo.get("ignorar")))
            elif self.path == "/api/duplicado":
                ignorar_duplicado(titulo, corpo.get("chave", ""), bool(corpo.get("ignorar")))
            elif self.path == "/api/leitor":
                marcar_leitor(titulo, corpo.get("volume"), bool(corpo.get("enviado")))
            elif self.path == "/api/manual":
                salvar_manual(titulo, corpo.get("volumes") or {}, corpo.get("ignorar") or [],
                              bool(corpo.get("de_lista")),
                              corpo.get("incompletos") or [])
            elif self.path == "/api/formato":
                mudar_formato(titulo, corpo.get("formato", ""))
            elif self.path == "/api/desfazer":
                desfazer(titulo)
            elif self.path == "/api/aprovar":
                aprovar(titulo, corpo.get("fonte", ""))
            elif self.path == "/api/descartar":
                descartar(titulo)
            else:
                self.send_error(404)
                return
            self._enviar(json.dumps({"ok": True}), "application/json")
        except Exception as e:
            self._enviar(json.dumps({"ok": False, "erro": str(e)}), "application/json")

    def log_message(self, *args):
        pass


EDGE = [Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")]


def app_instalado():
    """O painel instalado como aplicativo do Edge. O Edge registra como app do Windows
    (aparece no Get-StartApps), entao abrimos por 'shell:AppsFolder\\<AppID>'.
    O AppID fica guardado no config.json para nao procurar toda vez."""
    import subprocess
    cfg = ler_json("config.json")
    if cfg.get("app_id"):
        return "shell:AppsFolder\\" + cfg["app_id"]
    try:
        saida = subprocess.run(["powershell", "-NoProfile", "-Command",
                                "Get-StartApps | Where-Object { $_.Name -like 'Meus mang*' } | Select-Object -First 1 -ExpandProperty AppID"],
                               capture_output=True, text=True, timeout=20,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
    except Exception:
        saida = ""
    if saida and "!" in saida:
        cfg["app_id"] = saida
        salvar_json("config.json", cfg)
        return "shell:AppsFolder\\" + saida
    return None


def abrir_janela(url):
    """Abre o app instalado (se voce instalou pelo Edge); senao, o Edge em modo app
    (janela propria, sem abas nem barra de endereco); sem Edge, o navegador padrao."""
    import os
    import subprocess
    if "--navegador" not in sys.argv:
        app = app_instalado()
        if app:
            os.startfile(app)
            return
    edge = next((p for p in EDGE if p.exists()), None)
    if edge and "--navegador" not in sys.argv:
        subprocess.Popen([str(edge), f"--app={url}", "--window-size=1400,900"])
    else:
        webbrowser.open(url)


ULTIMO_PING = [None]          # a pagina avisa que esta aberta (GET /api/ping)
FECHOU = [None]               # a pagina avisou que foi fechada (POST /api/fechei, ao fechar a janela)
ESPERA_FECHOU = 10            # s: se a pagina so recarregou, ela avisa que esta aberta antes disso
# Sem aviso nenhum: so depois de 4 h. O Edge CONGELA a pagina parada/minimizada (o aviso a cada 20 s
# para) e com 150 s o painel desligava com o app aberto (decisao de 10/11/2026). Fechar o app de
# verdade manda /api/fechei e desliga em segundos.
SEM_JANELA_DESLIGA = 4 * 3600


def ja_rodando():
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{PORTA}/api/ping", timeout=1.5) as r:
            return r.status == 200
    except Exception:
        return False


def versao_codigo():
    """Data dos arquivos .py do painel: muda quando o codigo e atualizado."""
    return max((f.stat().st_mtime for f in AQUI.glob("*.py")), default=0)


def reiniciar(servidor):
    """Liga um painel novo (com o codigo atualizado) no lugar deste, sem abrir janela."""
    import os
    import subprocess
    # o novo espera a porta ficar livre; esta sai logo depois de ligar o novo
    # (fechar a porta antes derruba este processo antes de ligar o novo)
    args =[a for a in sys.argv[1:] if a not in ("--reiniciando",)]
    if "--sem-navegador" not in args:
        args.append("--sem-navegador")
    cmd = [sys.executable, str(AQUI / "painel_mangas.py"), *args, "--reiniciando"]
    log = open(DADOS / "reinicio.log", "ab")
    # nasce solto deste processo (senao o Windows encerra os dois juntos)
    soltar = 0x00000008 | 0x00000200          # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    try:
        subprocess.Popen(cmd, cwd=str(AQUI), stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                         creationflags=soltar | 0x01000000, close_fds=True)   # + CREATE_BREAKAWAY_FROM_JOB
    except OSError:
        subprocess.Popen(cmd, cwd=str(AQUI), stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                         creationflags=soltar, close_fds=True)
    time.sleep(0.5)
    os._exit(0)


def painel_ocupado():
    """Tem busca em andamento? (fila, busca geral de volumes novos ou algum titulo buscando).
    Busca que deu erro nao conta: ela parou."""
    return (not FILA.empty() or BUSCA_GERAL["total"] > BUSCA_GERAL["feitos"] or
            importacao.estado().get("rodando") or importacao.estado_previa().get("rodando") or
            gerar_cbz.estado().get("rodando") or estado_envio()["rodando"] or
            any(v in ("na fila", "buscando", "estimando", "procurando volumes novos")
                for e in (ESTADO_BUSCA, ESTADO_INFO, ESTADO_CAPAS) for v in list(e.values())))


def deve_desligar(agora, inicio, ultimo_ping, fechou, ocupado):
    """Motivo para desligar (modo --sozinho) ou None. Nunca no meio de importacao, .cbz, envio..."""
    if ocupado:
        return None
    if fechou and (ultimo_ping is None or ultimo_ping <= fechou) and agora - fechou > ESPERA_FECHOU:
        return "o app foi fechado"
    if ultimo_ping is None and not fechou and agora - inicio > 300:
        return "ligou e ninguém abriu o painel"
    if ultimo_ping is not None and agora - ultimo_ping > SEM_JANELA_DESLIGA:
        return "horas sem notícia do app"
    return None


def vigia_desligar(servidor):
    """Modo --sozinho (lancador):
    - desliga o Python quando o app fica fechado (o Edge desacelera paginas minimizadas,
      avisando a cada ~1 min, por isso a folga);
    - se o codigo do painel mudar (atualizacao), reinicia sozinho com a versao nova."""
    import os
    inicio, versao = time.time(), versao_codigo()
    while True:
        time.sleep(5)
        # codigo novo: so reinicia com o painel livre (reiniciar no meio de uma importacao
        # cortaria a importacao como um desligamento, e ela nao entraria no historico)
        if versao_codigo() != versao and not painel_ocupado():
            time.sleep(2)  # espera terminar de gravar
            reiniciar(servidor)
        if deve_desligar(time.time(), inicio, ULTIMO_PING[0], FECHOU[0], painel_ocupado()):
            os._exit(0)


def registrar_link():
    """Registra o link meusmangas:// (so para o seu usuario). A tela 'Ligando o painel…'
    do app usa esse link para ligar o Python escondido, sem janela preta."""
    try:
        import winreg
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        exe = pythonw if pythonw.exists() else Path(sys.executable)
        cmd = f'"{exe}" "{AQUI / "painel_mangas.py"}" --sozinho --sem-navegador'
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\meusmangas") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "URL:Meus mangás (ligar o painel)")
            winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\meusmangas\shell\open\command") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, cmd)
    except Exception:
        pass


if __name__ == "__main__":
    url = f"http://localhost:{PORTA}"
    sozinho = "--sozinho" in sys.argv
    if "--reiniciando" not in sys.argv and ja_rodando():
        # ja tem um painel ligado: so abre a janela (se pedido) e sai
        if "--sem-navegador" not in sys.argv:
            abrir_janela(url)
        sys.exit(0)
    registrar_link()
    threading.Thread(target=trabalhador, daemon=True).start()
    for _ in range(20):  # ao reiniciar, a porta pode demorar um instante para soltar
        try:
            servidor = ThreadingHTTPServer(("127.0.0.1", PORTA), Handler)
            break
        except OSError:
            time.sleep(0.5)
    else:
        sys.exit(1)
    if sozinho:
        ULTIMO_PING[0] = time.time() if "--reiniciando" in sys.argv else None  # a janela ja estava aberta
        threading.Thread(target=vigia_desligar, args=(servidor,), daemon=True).start()
    else:
        print(f"Painel rodando em {url}  (feche esta janela para parar)")
    if "--sem-navegador" not in sys.argv:
        abrir_janela(url)
    servidor.serve_forever()
