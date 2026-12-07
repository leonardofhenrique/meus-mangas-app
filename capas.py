"""Capas dos titulos e dos volumes, para a grade do painel.

Regra (sua): se o proprio volume tem capa (volume inteiro numa pasta), o painel usa a
primeira pagina dele; se nao, usa a capa do MangaDex, que fica salva em capas/. Extensoes com a
capacidade 'capas' (fontes.py) completam o que faltar.

Do MangaDex:
  - a serie certa e a que tem MAIS capas entre as de nome parecido (evita pegar
    versoes coloridas por fas, spin-offs etc.);
  - por volume, prefere a capa em ingles (edicao americana); se nao houver, a japonesa;
  - baixa a miniatura de 512 px (leve) uma vez so.

Grava capas/indice.json: {titulo: {"id", "serie", "capa", "volumes": {"1": "arquivo"}, "buscado_em"}}
Teste manual: python capas.py "Nome da pasta"
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from buscar_divisao import UA, ajuste_palavras, http_json, parecido, serie_fixa

API = "https://api.mangadex.org"
from caminhos import DADOS

PASTA = DADOS / "capas"


def _slug(titulo):
    return re.sub(r"[^A-Za-z0-9]+", "_", titulo).strip("_")[:80] or "titulo"


def _baixar(url, destino):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        dados = r.read()
    destino.write_bytes(dados)


def _candidatos(titulo):
    """Series do MangaDex com nome parecido: (nota, semelhanca, manga, nomes), melhor primeiro.
    A nota desconta quem nao tem uma palavra marcante do nome da pasta (ex.: 'STORM!')."""
    q = urllib.parse.urlencode({"title": titulo, "limit": 10, "order[relevance]": "desc",
                                "contentRating[]": ["safe", "suggestive", "erotica"]}, doseq=True)
    d, _ = http_json(f"{API}/manga?{q}")
    cands = []
    for m in (d or {}).get("data", []):
        at = m["attributes"]
        nomes = list(at["title"].values()) + [v for alt in at.get("altTitles", []) for v in alt.values()]
        sim = max(parecido(titulo, n) for n in nomes)
        if sim >= 0.6:
            cands.append((sim + ajuste_palavras(titulo, nomes), sim, m, nomes))
    cands.sort(key=lambda x: -x[0])
    return cands


def escolher_serie(titulo):
    fixa = serie_fixa(titulo).get("mangadex")
    if fixa:
        d, _ = http_json(f"{API}/manga/{fixa}")
        return (d or {}).get("data")
    cands = _candidatos(titulo)
    if not cands:
        return None
    proximos = [(c[1], c[2]) for c in cands[:5] if c[0] >= cands[0][0] - 0.15]
    melhor = None
    for sim, m in proximos:
        c, _ = http_json(f"{API}/cover?manga[]={m['id']}&limit=1")
        total = (c or {}).get("total", 0)
        if melhor is None or (total, sim) > (melhor[0], melhor[1]):
            melhor = (total, sim, m)
        time.sleep(0.3)
    return melhor[2]


def buscar(titulo, volumes_esperados=0):
    """MangaDex primeiro (se ligado); se ele tiver poucas capas (serie licenciada costuma sumir de
    la), as extensoes de capas completam."""
    import shutil
    import fontes
    shutil.rmtree(PASTA / _slug(titulo), ignore_errors=True)  # comeca do zero: a serie pode ter mudado
    res = _mangadex(titulo) if fontes.ligada("mangadex") else {"volumes": {}}
    do_mangadex = len(res.get("volumes", {}))
    faltam = volumes_esperados and do_mangadex < volumes_esperados
    if faltam or not res.get("volumes"):
        for ext in fontes.com("capas"):
            try:
                ext.capas(titulo, res)
            except Exception as e:
                res.setdefault("avisos", []).append(f"outra fonte: {e}")
    # se o MangaDex tinha bem menos capas que o esperado, provavelmente pegou outra serie
    # (spin-off): a capa principal passa a ser a do vol. 1
    if volumes_esperados and do_mangadex < volumes_esperados / 2:
        res.pop("capa", None)
    if "capa" not in res and res.get("volumes"):
        res["capa"] = res["volumes"][min(res["volumes"], key=float)]
    res["buscado_em"] = time.strftime("%Y-%m-%d %H:%M")
    return res


def nomes_japoneses(titulo):
    """Nomes em japones de todas as versoes parecidas no MangaDex; o mais curto primeiro
    (costuma ser a serie principal, sem o subtitulo de spin-off). MangaDex desligado: nenhum."""
    import fontes
    if not fontes.ligada("mangadex"):
        return []
    cands = _candidatos(titulo)
    nomes = set()
    for nota, _, m, _ in cands:
        if nota < cands[0][0] - 0.15:  # so as series que passaram no filtro de palavras
            continue
        at = m["attributes"]
        for alt in at.get("altTitles", []):
            for lang, v in alt.items():
                if lang == "ja" and re.search(r"[぀-ヿ一-鿿]", v):
                    nomes.add(v.strip())
    return sorted(nomes, key=len)


def _mangadex(titulo):
    m = escolher_serie(titulo)
    if not m:
        return {"aviso": "serie nao encontrada no MangaDex", "volumes": {}}
    mid = m["id"]
    destino = PASTA / _slug(titulo)
    import shutil
    shutil.rmtree(destino, ignore_errors=True)  # comeca do zero: a serie pode ter mudado
    destino.mkdir(parents=True, exist_ok=True)
    capas, offset = [], 0
    while True:
        c, _ = http_json(f"{API}/cover?manga[]={mid}&limit=100&offset={offset}&order[volume]=asc")
        dados = (c or {}).get("data", [])
        capas += dados
        offset += len(dados)
        if not dados or offset >= (c or {}).get("total", 0):
            break
        time.sleep(0.3)
    # por volume: ingles > japones > qualquer
    prioridade = {"en": 0, "ja": 1}
    por_vol = {}
    for cv in capas:
        at = cv["attributes"]
        vol = at.get("volume")
        if not vol or not re.fullmatch(r"\d+(\.\d+)?", vol):
            continue
        v = str(int(float(vol)))
        p = prioridade.get(at.get("locale"), 2)
        if v not in por_vol or p < por_vol[v][0]:
            por_vol[v] = (p, at["fileName"], at.get("locale"))
    res = {"id": mid, "serie": m["attributes"]["title"].get("en") or next(iter(m["attributes"]["title"].values()), ""),
           "volumes": {}, "idiomas": {}}
    for v, (_, arq, loc) in sorted(por_vol.items(), key=lambda kv: float(kv[0])):
        nome = f"vol_{int(v):03d}.jpg"
        try:
            _baixar(f"https://uploads.mangadex.org/covers/{mid}/{arq}.512.jpg", destino / nome)
            time.sleep(0.25)
        except Exception:
            continue
        res["volumes"][v] = f"{destino.name}/{nome}"
        res["idiomas"][v] = loc
    # capa principal da serie
    d, _ = http_json(f"{API}/manga/{mid}?includes[]=cover_art")
    arq = next((r["attributes"]["fileName"] for r in (d or {}).get("data", {}).get("relationships", [])
                if r["type"] == "cover_art" and r.get("attributes")), None)
    if arq:
        try:
            _baixar(f"https://uploads.mangadex.org/covers/{mid}/{arq}.512.jpg", destino / "serie.jpg")
            res["capa"] = f"{destino.name}/serie.jpg"
        except Exception:
            pass
    return res


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    r = buscar(sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 0)
    print(json.dumps({k: (v if k != "volumes" else f"{len(v)} volumes: {sorted(v, key=float)}") for k, v in r.items()},
                     ensure_ascii=False, indent=1))
