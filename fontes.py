"""Fontes de informacao da internet (Antes da 1.0, item 4b, 11/11/2026).

O app vem com algumas fontes EMBUTIDAS e aceita EXTENSOES: arquivos .py numa pasta escolhida em
Configuracoes (fora da pasta do app). Cada fonte pode ser ligada ou desligada em Configuracoes
(config.json: "fontes_desligadas"); o app funciona com qualquer combinacao.

Uma extensao e um arquivo .py com:

    FONTE = {"id": "minha_fonte", "nome": "Minha fonte",
             "descricao": "para que serve", "termos": "o que os termos de uso permitem",
             "exemplo_link": "site.com/serie/..."}   # so se tiver link_serie()

O nome de uma extensao so aparece em Configuracoes (para ligar e desligar). Nas etiquetas e sugestoes
ela e sempre "Outra fonte"; a divisao aprovada dela vira "Manual" e nunca conta como oficial.

e uma ou mais destas funcoes (as "capacidades"):

    divisao(titulo, nomes)    -> {"fonte": nome, "volumes": {"1": [1, 5], ...}, "link": ..., "aviso": ...}
                                 (busca de divisao; 'nomes' = outros nomes da serie, quando houver)
    capas(titulo, res)        -> completa res["volumes"] {"1": "pasta/arquivo.jpg"} e res["idiomas"]
                                 (so e chamada se as fontes embutidas trouxeram poucas capas)
    paginas(titulo, nomes_ja) -> {"link", "pagina", "paginas_volumes": [[vol, paginas], ...], "aviso"}
                                 (para "Estimar pelas paginas")
    link_serie(link)          -> {chave: valor} para guardar em series_fixas.json, ou None se o link
                                 nao e dessa fonte ("Serie errada? Escolher a certa")
    opcoes()                  -> MARCACAO: marcas a mais nos capitulos importados (ver importacao.py,
                                 "encaixes da marcacao"): opcoes da previa, selo e menu do titulo, tag do .cbz
    ORIGENS = ("...",)        -> (nao e funcao) rotulos de divisao que a extensao grava; aparecem como estao

Arquivos que comecam com "_" ou "teste_" nao sao carregados (os teste_*.py rodam com os testes).
Exemplo comentado: docs/extensao_exemplo.py; explicacao: docs/EXTENSOES.md.
"""
import importlib.util
import json
import os
import threading
from pathlib import Path

from caminhos import DADOS

# As fontes que vem com o app. 'capacidades' so informa a tela (o codigo delas e chamado direto).
EMBUTIDAS = [
    {"id": "mangadex", "nome": "MangaDex",
     "descricao": "acha a série: nomes, situação, desenhista, gêneros, divisão e capas",
     "termos": "uso gratuito com crédito; não permite anúncios nem serviço pago (doação pode)",
     "oficial": True, "capacidades": ["divisao", "capas", "info", "link_serie"],
     "exemplo_link": "mangadex.org/title/..."},
    {"id": "wikipedia", "nome": "Wikipedia",
     "descricao": "divisão em volumes, datas de lançamento, lançamento no Brasil",
     "termos": "conteúdo CC BY-SA: uso livre, com crédito",
     "oficial": True, "capacidades": ["divisao", "info"]},
    {"id": "mangaupdates", "nome": "MangaUpdates",
     "descricao": "situação da série, editoras, até onde o anime chegou",
     "termos": "uso com crédito",
     "oficial": False, "capacidades": ["info"]},
    {"id": "anilist", "nome": "AniList",
     "descricao": "temporadas do anime",
     "termos": "uso gratuito; uso comercial acima de ~US$ 150/mês pede licença",
     "oficial": False, "capacidades": ["info"]},
]
CAPACIDADES = ("divisao", "capas", "paginas", "link_serie", "opcoes")

_TRAVA = threading.Lock()
_CACHE = {"chave": None, "mods": [], "erros": []}


def _config():
    try:
        return json.loads((DADOS / "config.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _gravar_config(cfg):
    p = DADOS / "config.json"
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(cfg, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def pasta_extensoes():
    """A pasta das extensoes (Configuracoes) ou None. MEUS_MANGAS_EXTENSOES vale nos testes."""
    p = os.environ.get("MEUS_MANGAS_EXTENSOES") or _config().get("pasta_extensoes")
    return Path(p) if p else None


def extensoes():
    """Os modulos das extensoes (carregados de novo so se algum arquivo mudou)."""
    pasta = pasta_extensoes()
    arqs = sorted(a for a in pasta.glob("*.py") if not a.name.startswith(("_", "teste_"))) \
        if pasta and pasta.is_dir() else []
    chave = tuple((str(a), a.stat().st_mtime_ns) for a in arqs)
    with _TRAVA:
        if chave == _CACHE["chave"]:
            return list(_CACHE["mods"])
        mods, erros = [], []
        for a in arqs:
            try:
                spec = importlib.util.spec_from_file_location(f"extensao_{a.stem}", a)
                m = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(m)
                f = getattr(m, "FONTE", None)
                if not isinstance(f, dict) or not f.get("id") or not f.get("nome"):
                    raise ValueError("falta FONTE = {'id': ..., 'nome': ...}")
                if any(f["id"] == e["id"] for e in EMBUTIDAS) or any(f["id"] == x.FONTE["id"] for x in mods):
                    raise ValueError(f"id repetido: {f['id']}")
                mods.append(m)
            except Exception as e:
                erros.append(f"{a.name}: {e}")
        _CACHE.update(chave=chave, mods=mods, erros=erros)
        return list(mods)


def erros_extensoes():
    extensoes()
    return list(_CACHE["erros"])


def desligadas():
    return set(_config().get("fontes_desligadas") or [])


def ligada(id_):
    return id_ not in desligadas()


def com(capacidade):
    """As extensoes ligadas que tem essa capacidade, na ordem dos arquivos."""
    return [m for m in extensoes() if callable(getattr(m, capacidade, None)) and ligada(m.FONTE["id"])]


def todas():
    """Para a tela: as embutidas e as extensoes, com o que cada uma faz e se esta ligada."""
    off = desligadas()
    saida = [{**f, "ligada": f["id"] not in off, "extensao": False} for f in EMBUTIDAS]
    for m in extensoes():
        f = m.FONTE
        saida.append({"id": f["id"], "nome": f["nome"], "descricao": f.get("descricao", ""),
                      "termos": f.get("termos", ""), "oficial": bool(f.get("oficial")),
                      "exemplo_link": f.get("exemplo_link"), "extensao": True, "ligada": f["id"] not in off,
                      "capacidades": [c for c in CAPACIDADES if callable(getattr(m, c, None))]})
    return saida


def oficiais():
    """Nomes das fontes do app cuja divisao conta como oficial (ligadas ou nao: a divisao ja guardada
    vale). Extensao nunca conta."""
    return tuple(f["nome"] for f in EMBUTIDAS if f.get("oficial"))


# ---------------------------------------------------------------- nomes que aparecem na tela
IMPORTADO = "Volume importado"               # divisao que veio do proprio arquivo do volume
DIVISAO_SUA = "Manual"                       # sua (editor ou lista) ou de fora das fontes oficiais do app
OUTRA = "Outra fonte"                        # sugestao de uma extensao (o nome dela nao aparece)
GENERICAS = ("Conferida por você", "Manual", "Suas pastas", "Estimativa", "Média dos volumes")


def origem_visivel(origem):
    """Como a origem de um volume aparece: importacao = IMPORTADO; fontes oficiais do app pelo nome;
    qualquer outra (extensao, ou fonte que deixou de ser oficial) = 'Manual'."""
    o = str(origem or "").strip()
    if not o:
        return o
    if o.startswith(IMPORTADO):
        return IMPORTADO
    if o.startswith(GENERICAS + origens_de_extensoes()):
        return o
    boas = [p.strip() for p in o.split("+") if p.strip() in oficiais()]
    return " + ".join(boas) if boas else DIVISAO_SUA


def origens_de_extensoes():
    """Rotulos de divisao que as extensoes ligadas gravam (ORIGENS = (...) no arquivo dela): aparecem
    como estao. Ex.: uma extensao de marcacao que tira um volume da divisao e diz por que."""
    try:
        return tuple(str(o) for m in extensoes() if ligada(m.FONTE["id"]) for o in (getattr(m, "ORIGENS", None) or ()))
    except Exception:
        return ()


def fonte_visivel(nome):
    """Nome de quem fez uma sugestao: fonte oficial do app ou estimativa pelo nome; o resto 'Outra fonte'."""
    n = str(nome or "")
    return n if n in oficiais() or n.startswith(("Estimativa", "Média dos volumes", OUTRA)) else OUTRA


def mudar(id_, ligar):
    ids = {f["id"] for f in todas()}
    if id_ not in ids:
        raise ValueError("fonte desconhecida")
    cfg = _config()
    off = set(cfg.get("fontes_desligadas") or [])
    (off.discard if ligar else off.add)(id_)
    cfg["fontes_desligadas"] = sorted(off)
    _gravar_config(cfg)


def mudar_pasta(caminho):
    """Pasta das extensoes; vazio = nenhuma."""
    caminho = str(caminho or "").strip().strip('"')
    cfg = _config()
    if not caminho:
        cfg.pop("pasta_extensoes", None)
    else:
        p = Path(caminho)
        if not p.is_absolute() or not p.is_dir():
            raise ValueError(f"pasta não encontrada: {caminho}")
        cfg["pasta_extensoes"] = str(p)
    _gravar_config(cfg)
