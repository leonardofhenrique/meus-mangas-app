"""Metadados do .cbz (0.8) no seu padrao (docs/DECISOES.md, secao 7), gravados de dois jeitos:
  - ComicInfo.xml dentro do .cbz (Komga, Kavita, KOReader, CDisplayEx...);
  - comentario do zip no formato ComicBookInfo (o que o Calibre le; docs/METADADOS_CALIBRE.md).

De onde vem cada campo:
  - serie: nome oficial em ingles (MangaDex); sem ele, romaji; sem nada, o nome do titulo;
  - autor: so o desenhista (MangaDex 'artist');
  - generos: tags 'genre' do MangaDex;
  - editora: a americana, se o volume ja saiu nos EUA; senao a japonesa (dados/info_series.json);
  - data: so se for conhecida (hoje nao ha data por volume; fica vazia);
  - comentarios: 'Capítulos 25–29';
  - tags: generos, situacao da serie e 'Mangas' (e a tag de uma extensao de marcacao, se houver).
O que vem do MangaDex e buscado uma vez por titulo e guardado em dados/metadados_series.json.
"""
import json
import re
import time
from pathlib import Path
from xml.sax.saxutils import escape

from caminhos import DADOS

ARQUIVO = "metadados_series.json"
SITUACAO_TAG = {"em andamento": "Em andamento", "completa": "Completa", "em hiato": "Em hiato", "cancelada": "Cancelada"}
def _ler(nome):
    p = DADOS / nome
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except (OSError, ValueError):
        return {}


def _gravar(nome, dados):
    p = DADOS / nome
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(dados, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


# ---------------------------------------------------------------- MangaDex
def id_mangadex(titulo):
    """Serie fixada por voce > a das capas > o link guardado nas informacoes da serie."""
    fixa = (_ler("series_fixas.json").get(titulo) or {}).get("mangadex")
    if fixa:
        return fixa
    capa = (_ler("capas/indice.json").get(titulo) or {}).get("id")
    if capa:
        return capa
    for f in (_ler("info_series.json").get(titulo) or {}).get("fontes") or []:
        m = re.search(r"mangadex\.org/title/([0-9a-f-]{36})", f.get("link") or "")
        if m:
            return m.group(1)
    return None


def do_mangadex(dados):
    """Extrai o que importa da resposta de /manga/{id}?includes[]=artist&includes[]=author."""
    a = (dados or {}).get("attributes") or {}
    titulos = a.get("title") or {}
    alt = a.get("altTitles") or []
    en = titulos.get("en") if a.get("originalLanguage") != "en" else None
    en = en or next((t["en"] for t in alt if "en" in t), None)
    romaji = next((titulos[k] for k in ("ja-ro", "ko-ro", "zh-ro") if k in titulos), None) or \
        next((t[k] for t in alt for k in ("ja-ro", "ko-ro", "zh-ro") if k in t), None)
    rel = (dados or {}).get("relationships") or []
    nomes = lambda tipo: [r["attributes"]["name"] for r in rel if r.get("type") == tipo and (r.get("attributes") or {}).get("name")]  # noqa: E731
    generos = [((t.get("attributes") or {}).get("name") or {}).get("en") for t in a.get("tags") or []
               if (t.get("attributes") or {}).get("group") == "genre"]
    return {"titulo_en": en, "romaji": romaji or titulos.get("en"), "desenhistas": nomes("artist"),
            "autores": nomes("author"), "generos": sorted(g for g in generos if g)}


def buscar(titulo, http_json=None, forcar=False):
    """Busca (uma vez) no MangaDex e guarda em dados/metadados_series.json. Sem internet: o que tiver."""
    guardado = _ler(ARQUIVO)
    if titulo in guardado and not forcar:
        return guardado[titulo]
    import fontes
    md = id_mangadex(titulo) if fontes.ligada("mangadex") else None
    r = {"mangadex": md, "buscado_em": time.strftime("%Y-%m-%d %H:%M")}
    if md:
        if http_json is None:
            from buscar_divisao import http_json
        try:
            d, _ = http_json(f"https://api.mangadex.org/manga/{md}?includes[]=artist&includes[]=author")
        except Exception:
            d = None
        if not d or not d.get("data"):
            return {"mangadex": md}            # nao guarda: tenta de novo na proxima
        r.update(do_mangadex(d["data"]))
    guardado = _ler(ARQUIVO)
    guardado[titulo] = r
    _gravar(ARQUIVO, guardado)
    return r


# ---------------------------------------------------------------- regras
def tag_extra(volume, capitulos_registro, eua_volumes=None, contexto=None):
    """Uma tag a mais no .cbz, de uma extensao de marcacao (tag_cbz), se houver; a base nao poe.
    contexto: {'pasta_titulo', 'titulo', 'ler'} (ler=False: a extensao nao deve ler as paginas agora)."""
    import importacao
    f = importacao._ext("tag_cbz")
    return f(volume, capitulos_registro, eua_volumes, contexto) if f else None


def _faixa(capitulos):
    ns = sorted(n for n in capitulos if n is not None)
    if not ns:
        return ""
    f = lambda n: str(int(n)) if n == int(n) else str(n)  # noqa: E731
    return f"Capítulo {f(ns[0])}" if ns[0] == ns[-1] else f"Capítulos {f(ns[0])}–{f(ns[-1])}"


# o que entra na comparacao do 'cbz desatualizado' (o resto, como a data de gravacao, nao conta)
CAMPOS_COMPARADOS = ("titulo", "serie", "volume", "desenhista", "editora", "comentarios", "tags", "total_volumes")


def montar(titulo, volume, numeros_capitulos, capitulos_registro, paginas, info=None, md=None, total_volumes=None,
           contexto=None):
    """Devolve {'ComicInfo.xml': texto, 'comentario': texto ComicBookInfo, 'campos': dict}."""
    info, md = info or {}, md or {}
    lanc = info.get("lancamentos") or {}
    eua, jp = lanc.get("eua") or {}, lanc.get("japao") or {}
    saiu_eua = eua.get("editora") and (not eua.get("volumes") or int(volume) <= int(eua["volumes"]))
    editora = eua.get("editora") if saiu_eua else jp.get("editora")
    serie = md.get("titulo_en") or md.get("romaji") or titulo
    desenhista = (md.get("desenhistas") or [None])[0]
    generos = md.get("generos") or []
    situacao = SITUACAO_TAG.get(info.get("situacao") or "")
    extra = tag_extra(volume, capitulos_registro, eua.get("volumes"), contexto)
    tags = [t for t in (extra, *generos, situacao, "Mangas") if t]
    nome = f"{titulo} - Volume {int(volume):02d}"
    comentarios = _faixa(numeros_capitulos)
    total = total_volumes or jp.get("volumes")
    campos = {"titulo": nome, "serie": serie, "volume": int(volume), "desenhista": desenhista, "editora": editora,
              "idioma": "en", "comentarios": comentarios, "tags": tags, "tag_extra": extra, "generos": generos,
              "total_volumes": total, "paginas": paginas, "mangadex": md.get("mangadex")}
    x = ['<?xml version="1.0" encoding="utf-8"?>',
         '<ComicInfo xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">']

    def campo(tag, valor):
        if valor not in (None, "", []):
            x.append(f"  <{tag}>{escape(str(valor))}</{tag}>")

    campo("Title", nome)
    campo("Series", serie)
    campo("Number", int(volume))
    campo("Count", total)
    campo("Summary", comentarios)
    campo("Publisher", editora)
    campo("Penciller", desenhista)
    campo("Genre", ", ".join(generos))
    campo("Tags", ", ".join(tags))
    campo("LanguageISO", "en")
    campo("Manga", "YesAndRightToLeft")
    campo("PageCount", paginas)
    if md.get("mangadex"):
        campo("Web", f"https://mangadex.org/title/{md['mangadex']}")
    x.append("</ComicInfo>")
    cbi = {"series": serie, "title": nome, "volume": int(volume), "language": "en", "tags": tags, "comments": comentarios}
    if total:
        cbi["numberOfVolumes"] = total
    if editora:
        cbi["publisher"] = editora
    if generos:
        cbi["genre"] = ", ".join(generos)
    if desenhista:
        cbi["credits"] = [{"person": desenhista, "role": "Artist", "primary": True}]
    comentario = json.dumps({"appID": "MeusMangas/0.8", "lastModified": time.strftime("%Y-%m-%d %H:%M:%S"),
                             "ComicBookInfo/1.0": cbi}, ensure_ascii=False)
    return {"ComicInfo.xml": "\n".join(x) + "\n", "comentario": comentario, "campos": campos}
