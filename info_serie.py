"""Situacao da serie e ultimos lancamentos por pais.

  - Situacao (em andamento / completa / hiato / cancelada): MangaDex, com o
    MangaUpdates como segunda opiniao.
  - Japao e EUA: quantos volumes saíram (MangaUpdates) e, quando a Wikipedia
    tem a tabela de volumes, o numero e a data do ultimo lancado.
  - Anime: onde o anime para no manga vem do MangaUpdates (campo "Anime Start/End
    Chapter"); temporadas, episodios e se esta passando vem do AniList.
  - Brasil: editora brasileira pela Wikipedia em portugues. Quase nunca ha
    numero de volumes lancados aqui; nesse caso fica "nao informado".

Teste manual: python info_serie.py "Nome da pasta"
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request

from buscar_divisao import UA, _args_topo, _template, http_json, http_texto, limpar, mangadex, numero, parecido

SITUACOES = {"ongoing": "em andamento", "completed": "completa", "hiatus": "em hiato", "cancelled": "cancelada"}
MESES = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august",
                                     "september", "october", "november", "december"], 1)}


def _post_json(url, dados):
    req = urllib.request.Request(url, data=json.dumps(dados).encode(), headers={**UA, "Content-Type": "application/json"})
    for k in range(3):
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                return json.load(r)
        except Exception:
            time.sleep(2 * (k + 1))
    return None


# ---------------------------------------------------------------- MangaUpdates
def mangaupdates(titulo, mu_link=None, nomes=()):
    """Volumes no Japao e nos EUA, pelo MangaUpdates."""
    sid = None
    if mu_link and re.fullmatch(r"[0-9a-z]+", mu_link):
        sid = int(mu_link, 36) if not mu_link.isdigit() or len(mu_link) > 7 else None
    if sid is None:
        r = _post_json("https://api.mangaupdates.com/v1/series/search", {"search": titulo, "perpage": 10})
        melhor = None
        for x in (r or {}).get("results", []):
            rec = x["record"]
            if rec.get("type") not in ("Manga", "Manhwa", "Manhua"):
                continue
            s = max(parecido(n, x.get("hit_title") or rec["title"]) for n in [titulo, *nomes[:6]])
            if s >= 0.75 and (melhor is None or s > melhor[0]):
                melhor = (s, rec["series_id"])
        sid = melhor[1] if melhor else None
    if sid is None:
        return None
    s, _ = http_json(f"https://api.mangaupdates.com/v1/series/{sid}", tentativas=3)
    if not s:
        return None

    def volumes_de(texto):
        m = re.search(r"(\d+)\s*Volumes?", texto or "", re.I)
        return int(m.group(1)) if m else None

    def situacao_de(texto):
        t = (texto or "").lower()
        for chave, nome in (("complete", "completa"), ("ongoing", "em andamento"), ("hiatus", "em hiato"),
                            ("cancel", "cancelada"), ("discontinued", "cancelada")):
            if chave in t:
                return nome
        return None

    eua = None
    for p in s.get("publishers") or []:
        if p.get("type") == "English" and volumes_de(p.get("notes")):
            v = volumes_de(p["notes"])
            if not eua or v > eua["volumes"]:
                eua = {"volumes": v, "editora": p["publisher_name"], "situacao": situacao_de(p.get("notes"))}
    original = next((p["publisher_name"] for p in s.get("publishers") or [] if p.get("type") == "Original"), None)
    return {
        "link": s.get("url"),
        "japao": {"volumes": volumes_de(s.get("status")), "editora": original, "situacao": situacao_de(s.get("status"))},
        "eua": eua,
        "licenciado": s.get("licensed"),
        "anime": {"inicio": ((s.get("anime") or {}).get("start") or "").strip(),
                  "fim": ((s.get("anime") or {}).get("end") or "").strip()},
    }


# ---------------------------------------------------------------- Anime
ANIME_SITUACAO = {"FINISHED": "terminou", "RELEASING": "em exibição", "NOT_YET_RELEASED": "anunciado",
                  "CANCELLED": "cancelado", "HIATUS": "em pausa"}


def anime_ate_capitulo(fim):
    """'Vol 9, Chap 59 (S1)' / 'Chap 47 (S1) / Chap 120 (S2)' -> o maior capitulo citado."""
    nums = [float(n) for n in re.findall(r"Ch(?:ap(?:ter)?)?\.?\s*(\d+(?:\.\d+)?)", fim or "", re.I)]
    return max(nums) if nums else None


def anime_ate_volume(fim):
    """So quando o MangaUpdates da o volume sem capitulo (ex.: 'Vol 9')."""
    if anime_ate_capitulo(fim) is not None:
        return None
    nums = [int(n) for n in re.findall(r"Vol\s*(\d+)", fim or "", re.I)]
    return max(nums) if nums else None


def anilist(titulo, al_id=None, nomes=()):
    """Animes ligados ao manga no AniList (temporadas, episodios, ano, situacao)."""
    campos = ("id siteUrl title{romaji english native} synonyms relations{edges{relationType "
              "node{id type format episodes status seasonYear siteUrl title{romaji english}}}}")
    if al_id and str(al_id).isdigit():
        q = f"query($id:Int){{Media(id:$id,type:MANGA){{{campos}}}}}"
        d = _post_json("https://graphql.anilist.co", {"query": q, "variables": {"id": int(al_id)}})
        candidatos = [((d or {}).get("data") or {}).get("Media")]
    else:
        q = f"query($s:String){{Page(perPage:6){{media(search:$s,type:MANGA){{{campos}}}}}}}"
        d = _post_json("https://graphql.anilist.co", {"query": q, "variables": {"s": titulo}})
        candidatos = (((d or {}).get("data") or {}).get("Page") or {}).get("media") or []
    melhor = None
    for m in candidatos:
        if not m:
            continue
        nomes_m = [n for n in [*(m["title"] or {}).values(), *(m.get("synonyms") or [])] if n]
        s = 1.0 if al_id else max((parecido(a, b) for a in [titulo, *nomes[:6]] for b in nomes_m), default=0)
        if s >= 0.75 and (melhor is None or s > melhor[0]):
            melhor = (s, m)
    if not melhor:
        return None
    m = melhor[1]
    animes = []
    for e in (m.get("relations") or {}).get("edges") or []:
        n = e["node"]
        if n["type"] != "ANIME" or e["relationType"] not in ("ADAPTATION", "ALTERNATIVE") or n["format"] == "MUSIC":
            continue
        animes.append({"titulo": n["title"].get("english") or n["title"].get("romaji"), "formato": n["format"],
                       "episodios": n.get("episodes"), "ano": n.get("seasonYear"),
                       "situacao": ANIME_SITUACAO.get(n.get("status"), n.get("status")), "link": n.get("siteUrl")})
    animes.sort(key=lambda a: (a["ano"] or 9999, a["titulo"] or ""))
    return {"link": m.get("siteUrl"), "animes": animes}


# ---------------------------------------------------------------- Wikipedia (datas)
def _data(valor):
    if not valor:
        return None
    valor = re.sub(r"<ref[^>]*/>|<ref.*?</ref>", "", valor, flags=re.S)
    m = re.search(r"\{\{\s*(?:Start date|Dts|Date)\s*\|\s*(\d{4})\s*\|\s*(\d{1,2})(?:\s*\|\s*(\d{1,2}))?", valor, re.I)
    if m:
        return f"{int(m.group(3) or 1):02d}/{int(m.group(2)):02d}/{m.group(1)}" if m.group(3) else f"{int(m.group(2)):02d}/{m.group(1)}"
    m = re.search(r"([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})", valor)
    if m and m.group(1).lower() in MESES:
        return f"{int(m.group(2)):02d}/{MESES[m.group(1).lower()]:02d}/{m.group(3)}"
    m = re.search(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", valor)
    if m and m.group(2).lower() in MESES:
        return f"{int(m.group(1)):02d}/{MESES[m.group(2).lower()]:02d}/{m.group(3)}"
    return None


def wikipedia_datas(titulo):
    """Ultimo volume com data no Japao e nos EUA, pela tabela da Wikipedia em ingles."""
    paginas = []
    for termo in (f"List of {titulo} volumes", f"List of {titulo} chapters", titulo):
        q = urllib.parse.urlencode({"action": "query", "list": "search", "format": "json", "srlimit": 3, "srsearch": termo})
        d, _ = http_json(f"https://en.wikipedia.org/w/api.php?{q}")
        time.sleep(0.6)  # a Wikipedia limita pedidos seguidos
        for r in (d or {}).get("query", {}).get("search", []):
            if r["title"] not in paginas and parecido(titulo, re.sub(r"^List of | (chapters|volumes|characters|episodes)$", "", r["title"])) > 0.55:
                paginas.append(r["title"])
    melhor = None
    for pag in paginas[:4]:
        txt = http_texto("https://en.wikipedia.org/w/index.php?action=raw&title=" + urllib.parse.quote(pag.replace(" ", "_")))
        time.sleep(0.6)
        if not txt:
            continue
        grupos, atual, ultimo = [], [], 0
        for m in re.finditer(r"\{\{\s*Graphic novel list\s*\|", txt, re.I):
            campos = {}
            for a in _args_topo(_template(txt, m.start()))[1:]:
                if "=" in a:
                    k, v = a.split("=", 1)
                    campos[k.strip()] = v
            vol = numero(campos.get("VolumeNumber", ""))
            if vol is None:
                continue
            if vol <= ultimo:
                grupos.append(atual)
                atual = []
            ultimo = vol
            atual.append((int(vol), _data(campos.get("OriginalRelDate") or campos.get("RelDate")),
                          _data(campos.get("LicensedRelDate"))))
        grupos.append(atual)
        # Algumas paginas tem uma tabela do Japao e outra dos EUA: junta tudo
        g = [x for grupo in grupos for x in grupo]
        if g and (melhor is None or len(g) > len(melhor[1])):
            melhor = (pag, g)
    if not melhor:
        return None
    pag, g = melhor
    hoje = time.strftime("%Y%m%d")

    def chave(d):  # "dd/mm/aaaa" ou "mm/aaaa" -> "aaaammdd"
        p = d.split("/")
        return p[-1] + p[-2] + (p[0] if len(p) == 3 else "01")

    def ultimo_e_proximo(lista):
        lista = sorted(lista, key=lambda x: x[0])
        saiu = [x for x in lista if chave(x[1]) <= hoje]
        # proximo so se for continuacao (nao um spin-off da mesma pagina com numeracao propria)
        vem = [x for x in lista if chave(x[1]) > hoje and (not saiu or x[0] > saiu[-1][0])]
        r = {"volume": saiu[-1][0], "data": saiu[-1][1]} if saiu else None
        if vem:
            r = r or {}
            r["proximo"] = {"volume": vem[0][0], "data": vem[0][1]}
        return r

    return {
        "pagina": pag,
        "link": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(pag.replace(" ", "_")),
        # pagina so da light novel (sem 'chapters'/'manga' no nome) pode trazer volumes da novel
        "so_manga": bool(re.search(r"chapters|manga", pag, re.I)),
        "japao": ultimo_e_proximo([(v, d) for v, d, _ in g if d]),
        "eua": ultimo_e_proximo([(v, d) for v, _, d in g if d]),
    }


# ---------------------------------------------------------------- Brasil
def brasil(titulo, nomes=()):
    """Editora brasileira pela Wikipedia em portugues (campo 'editoracao lusofona')."""
    vistos = []
    for termo in [titulo, *[n for n in nomes if re.fullmatch(r"[\x00-\x7f]+", n)][:3]]:
        q = urllib.parse.urlencode({"action": "query", "list": "search", "format": "json", "srlimit": 3, "srsearch": termo})
        d, _ = http_json(f"https://pt.wikipedia.org/w/api.php?{q}")
        for r in (d or {}).get("query", {}).get("search", []):
            if r["title"] not in vistos and max(parecido(r["title"], n) for n in [titulo, *nomes[:8]]) >= 0.7:
                vistos.append(r["title"])
        if vistos:
            break
    for pag in vistos[:2]:
        txt = http_texto("https://pt.wikipedia.org/w/index.php?action=raw&title=" + urllib.parse.quote(pag.replace(" ", "_")))
        if not txt:
            continue
        # Cada bloco de manga da infobox: pega a editora BR do primeiro bloco de manga que tiver
        for bloco in re.split(r"\{\{\s*Info/Animang[aá]/", txt)[1:]:
            if not re.match(r"\s*Mang[aá]", bloco, re.I):
                continue
            # so o campo de editora lusofona (o BR de outros campos pode ser do anime)
            m = re.search(r"lus[oó]fona\s*=[^\n]*?BR\s*=\s*([^|}\n]+(?:\]\])?)", bloco)
            if m:
                editora = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]+)\]\]", r"\1", m.group(1))
                editora = re.sub(r"[\[\]{}]", "", editora).split("|")[0].strip()
                if editora:
                    return {"editora": editora, "volumes": None, "pagina": pag,
                            "link": "https://pt.wikipedia.org/wiki/" + urllib.parse.quote(pag.replace(" ", "_"))}
        return {"editora": None, "pagina": pag,
                "link": "https://pt.wikipedia.org/wiki/" + urllib.parse.quote(pag.replace(" ", "_"))}
    return None


# ---------------------------------------------------------------- juntar
def info(titulo):
    import fontes
    md = mangadex(titulo) if fontes.ligada("mangadex") else {}
    nomes = [n for n in md.get("nomes", []) if n]
    r = {"titulo": titulo, "buscado_em": time.strftime("%Y-%m-%d %H:%M"), "fontes": []}
    situacao = SITUACOES.get(md.get("situacao"))
    if md.get("link"):
        r["fontes"].append({"nome": "MangaDex", "link": md["link"]})
        r["mangadex"] = {"escolhido": md.get("escolhido"), "ano": md.get("ano"), "ultimo_volume": md.get("ultimo_volume")}
    mu = wk = br = al = None
    if fontes.ligada("mangaupdates"):
        try:
            mu = mangaupdates(titulo, (md.get("links") or {}).get("mu"), nomes)
        except Exception:
            mu = None
    if fontes.ligada("wikipedia"):
        try:
            wk = wikipedia_datas(titulo)
        except Exception:
            wk = None
        try:
            br = brasil(titulo, nomes)
        except Exception:
            br = None
    if fontes.ligada("anilist"):
        try:
            # parentese no fim do nome da pasta atrapalha a busca
            al = anilist(re.sub(r"\s*\([^)]*\)\s*$", "", titulo), (md.get("links") or {}).get("al"), nomes)
        except Exception:
            al = None
    if mu:
        r["fontes"].append({"nome": "MangaUpdates", "link": mu["link"]})
        situacao = situacao or mu["japao"]["situacao"]
    if wk:
        r["fontes"].append({"nome": "Wikipedia", "link": wk["link"]})
    if br:
        r["fontes"].append({"nome": "Wikipedia PT", "link": br["link"]})
    if al:
        r["fontes"].append({"nome": "AniList", "link": al["link"]})
    mu_anime = (mu or {}).get("anime") or {}
    r["anime"] = {
        "tem": bool((al and al["animes"]) or mu_anime.get("fim") or mu_anime.get("inicio")),
        "animes": (al or {}).get("animes") or [],
        "mu_inicio": mu_anime.get("inicio") or None,
        "mu_fim": mu_anime.get("fim") or None,
        "ate_capitulo": anime_ate_capitulo(mu_anime.get("fim")),
        "ate_volume": anime_ate_volume(mu_anime.get("fim")),
    }

    def pais(mu_p, wk_p):
        p = {}
        if mu_p:
            p.update({k: v for k, v in mu_p.items() if v is not None})
        if wk_p:
            # A Wikipedia traz a data. Mas a pagina pode ser da light novel: so confia
            # se o numero bate com o MangaUpdates (ate 2 volumes a mais) ou, sem
            # MangaUpdates, se a pagina e a lista de capitulos do manga.
            mu_v = p.get("volumes")
            wk_v = wk_p.get("volume")
            confiavel = (mu_v and wk_v and mu_v <= wk_v <= mu_v + 2) or (not mu_v and wk and wk["so_manga"])
            if confiavel:
                if wk_v:
                    p["volumes"], p["data"] = wk_v, wk_p["data"]
                if wk_p.get("proximo"):
                    p["proximo"] = wk_p["proximo"]
        return p or None

    r["situacao"] = situacao
    r["lingua"] = md.get("lingua")  # ja = Japao, ko = Coreia, zh = China
    r["lancamentos"] = {
        "japao": pais(mu and mu["japao"], wk and wk["japao"]),
        "eua": pais(mu and mu["eua"], wk and wk["eua"]),
        "brasil": ({"editora": br["editora"], "volumes": br.get("volumes")} if br and br.get("editora") else None),
    }
    return r


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(info(sys.argv[1]), indent=1, ensure_ascii=False))
