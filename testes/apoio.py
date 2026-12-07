"""Apoio dos testes: biblioteca falsa, dados temporarios e painel de teste.

Importar este modulo ANTES do painel: ele aponta MEUS_MANGAS_DADOS para uma pasta
temporaria, entao nenhum teste mexe nos seus mangas nem em dados/.
"""
import atexit
import json
import os
import shutil
import sys
import tempfile
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DADOS_REAIS = RAIZ / "dados"

if not os.environ.get("MEUS_MANGAS_DADOS"):
    _tmp = Path(tempfile.mkdtemp(prefix="meus_mangas_teste_"))
    os.environ["MEUS_MANGAS_DADOS"] = str(_tmp / "dados")
    atexit.register(shutil.rmtree, _tmp, True)
TMP = Path(os.environ["MEUS_MANGAS_DADOS"]).parent
sys.path.insert(0, str(RAIZ))

import caminhos  # noqa: E402

if caminhos.DADOS.resolve() == DADOS_REAIS.resolve():
    raise SystemExit("os testes iam usar os seus dados de verdade; parei")

import painel_mangas as p  # noqa: E402
import importacao as _importacao  # noqa: E402

# Nos testes, ninguem le capa + sumario pelo OCR do Windows: sem isso, o app usa o palpite pelo nome
# (.cbz = volume). Os testes da deteccao trocam por uma leitura falsa.
_importacao.PAGINAS_DE_VOLUME = lambda *a, **k: None

p.BUSCA_AUTOMATICA = False   # nada de buscar na internet durante os testes

MANGAS = TMP / "mangas"
PASTA1 = MANGAS / "Origem A"
PASTA2 = MANGAS / "Origem B"


def _capitulo(pasta, paginas):
    pasta.mkdir(parents=True, exist_ok=True)
    for i in range(paginas):
        (pasta / f"{i:03d}.jpg").write_bytes(b"")


def gravar(nome, dados):
    (caminhos.DADOS / nome).parent.mkdir(parents=True, exist_ok=True)
    (caminhos.DADOS / nome).write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")


def ler(nome):
    arq = caminhos.DADOS / nome
    return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}


def preparar():
    """Cria (de novo) a biblioteca falsa e os dados de teste."""
    shutil.rmtree(MANGAS, ignore_errors=True)
    shutil.rmtree(caminhos.DADOS, ignore_errors=True)
    caminhos.DADOS.mkdir(parents=True)
    # Alpha Saga: 10 capitulos de 20 paginas, divisao de site oficial, tambem na pasta Origem B
    for n in range(1, 11):
        _capitulo(PASTA1 / "Alpha Saga" / f"Chapter {n:03d}", 20)
    _capitulo(PASTA2 / "Alpha Saga" / "Chapter 001", 20)
    # Beta Quest: sem divisao; cap. 4 vazio, cap. 6 curto, cap. 3 com partes 3.1 e 3.2
    for n in range(1, 9):
        _capitulo(PASTA1 / "Beta Quest" / f"Chapter {n}", {4: 2, 6: 8}.get(n, 20))
    _capitulo(PASTA1 / "Beta Quest" / "Chapter 3.1", 10)
    _capitulo(PASTA1 / "Beta Quest" / "Chapter 3.2", 10)
    # Gamma: cada pasta e um volume inteiro
    for v in (1, 2):
        _capitulo(PASTA1 / "Gamma" / f"Gamma v{v:02d}", 100)
    # Delta (Volume): manhwa com "capitulos" enormes, mas o nome diz Chapter
    for n in (1, 2, 3):
        _capitulo(PASTA1 / "Delta (Volume)" / f"Chapter {n}", 100)
    # Epsilon: capitulos soltos + um .cbz
    for n in (1, 2):
        _capitulo(PASTA1 / "Epsilon" / f"Chapter {n}", 20)
    (PASTA1 / "Epsilon" / "Epsilon v01.cbz").write_bytes(b"PK")
    gravar("config.json", {"pastas": [str(PASTA1), str(PASTA2)], "busca_intervalo": 0,
                           "biblioteca": str(TMP / "biblioteca")})
    gravar("mapa_volumes.json", {
        "_como_ler": "comentario",
        "Alpha Saga": {"fonte": "MangaDex", "confianca": "alta",
                       "volumes": {"1": [1, 5], "2": [6, 10]},
                       "origem_volumes": {"1": "MangaDex", "2": "MangaDex"}},
    })
    anime_alpha = {"tem": True, "animes": [{"titulo": "Alpha Saga", "formato": "TV", "episodios": 12,
                                            "ano": 2024, "situacao": "terminou"}],
                   "mu_inicio": "Vol 1, Chap 1", "mu_fim": "Chap 7", "ate_capitulo": 7.0, "ate_volume": None}
    anime_delta = {"tem": True, "animes": [], "mu_inicio": "Chap 1", "mu_fim": "Chap 47 (S1)",
                   "ate_capitulo": 47.0, "ate_volume": None}
    gravar("info_series.json", {
        "Alpha Saga": {"titulo": "Alpha Saga", "situacao": "em andamento", "lingua": "ja", "fontes": [],
                       "lancamentos": {"japao": {"volumes": 2}}, "anime": anime_alpha},
        "Delta (Volume)": {"titulo": "Delta (Volume)", "situacao": "completa", "lingua": "ko", "fontes": [],
                           "lancamentos": {}, "anime": anime_delta},
    })
    with p.TRAVA:
        for e in (p.ESTADO_BUSCA, p.ESTADO_INFO, p.ESTADO_CAPAS):
            e.clear()
        while not p.FILA.empty():
            p.FILA.get_nowait()
        p.BUSCA_GERAL.update({"total": 0, "feitos": 0, "com_novos": [], "inicio": None, "motivo": None})


def ligar_painel(handler=None):
    """Sobe o painel de teste numa porta livre (sem o trabalhador da fila: nada vai para a internet)."""
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), handler or p.Handler)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor, f"http://127.0.0.1:{servidor.server_address[1]}"


def get_json(url):
    with urllib.request.urlopen(url, timeout=20) as r:
        return json.load(r)


def post_json(url, corpo):
    req = urllib.request.Request(url, json.dumps(corpo).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)


def titulo(dados, nome, raiz=0):
    return next(t for t in dados["titulos"] if t["titulo"] == nome and t["raiz"] == raiz)
