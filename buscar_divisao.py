"""Busca automatica da divisao capitulo -> volume de um titulo.

Pergunta as fontes ligadas (fontes.py) e devolve o que cada uma achou, para voce comparar e aprovar:
  - MangaDex (volumes marcados nos capitulos)
  - Wikipedia (tabelas {{Graphic novel list}})
  - extensoes com a capacidade 'divisao' (ver fontes.py)
Nada e gravado aqui; o painel mostra as sugestoes e voce aprova.

Teste manual: python buscar_divisao.py "Nome da pasta"
"""
import difflib
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter, defaultdict

UA = {"User-Agent": "manga-volume-organizer/1.0 (painel pessoal)"}


# ---------------------------------------------------------------- utilidades
def _abrir(url, tentativas):
    """Abre a URL; espera e tenta de novo se o site pedir calma (429)."""
    erro = None
    for k in range(tentativas):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            erro = e
            time.sleep((6 if e.code == 429 else 1.5) * (k + 1))
        except Exception as e:
            erro = e
            time.sleep(1.5 * (k + 1))
    raise erro


def http_json(url, tentativas=4):
    r = _abrir(url, tentativas)
    if r is None:
        return None, url
    with r:
        return json.load(r), r.geturl()


def http_texto(url):
    try:
        r = _abrir(url, 4)
    except Exception:
        return None
    if r is None:
        return None
    with r:
        return r.read().decode("utf-8", "replace")


def numero(s):
    m = re.search(r"(\d+(?:\.\d+)?)", str(s))
    return float(m.group(1)) if m else None


def limpar(t):
    t = re.sub(r"\(.*?\)|\[.*?\]", " ", t.lower())
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def parecido(a, b):
    """Semelhanca 0-1 entre dois nomes; ignora subtitulos (depois de ':', '~', ' - ')."""
    def versoes(t):
        vs = {limpar(t)}
        for sep in (":", "~", " - ", "!"):
            if sep in t:
                vs.add(limpar(t.split(sep)[0]))
        return {v for v in vs if v}
    melhor = 0.0
    for x in versoes(a):
        for y in versoes(b):
            r = difflib.SequenceMatcher(None, x, y).ratio()
            if len(x) >= 8 and len(y) >= 8 and (x.startswith(y) or y.startswith(x)):
                r = max(r, 0.9)
            melhor = max(melhor, r)
    return melhor


COMUNS = {"the", "and", "with", "that", "from", "into", "this", "volume", "manga", "chapter"}


def ajuste_palavras(titulo, nomes):
    """Penaliza a serie que nao tem uma palavra marcante do nome da pasta
    (ex.: 'STORM!' no Testament: a serie principal nao tem, o spin-off tem)."""
    palavras = [w for w in limpar(titulo).split() if len(w) >= 4 and w not in COMUNS]
    juntos = " " + " ".join(limpar(n) for n in nomes) + " "
    faltam = [w for w in palavras if f" {w} " not in juntos and w not in juntos]
    return -min(0.4, 0.2 * len(faltam))


def faixas(cap_vol):
    """{capitulo: volume} -> {volume: [primeiro, ultimo]} ordenado."""
    por = defaultdict(list)
    for c, v in cap_vol.items():
        por[str(int(v)) if float(v) == int(float(v)) else str(v)].append(c)
    return {v: [min(l), max(l)] for v, l in sorted(por.items(), key=lambda kv: float(kv[0]))}


def sanear(vols):
    """Remove volumes que se sobrepoem ou voltam para tras (dados ruins)."""
    ok, ultimo = {}, -1
    for v, (a, b) in sorted(vols.items(), key=lambda kv: float(kv[0])):
        if a > ultimo and b >= a:
            ok[v] = [a, b]
            ultimo = b
    return ok


# ---------------------------------------------------------------- MangaDex
def serie_fixa(titulo):
    """Serie escolhida por voce no painel ('Serie errada? Escolher a certa')."""
    from caminhos import DADOS
    p = DADOS / "series_fixas.json"
    return (json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}).get(titulo, {})


def mangadex(titulo, extras=()):
    api = "https://api.mangadex.org"
    vistos = {}
    fixa = serie_fixa(titulo).get("mangadex")
    if fixa:
        d, _ = http_json(f"{api}/manga/{fixa}")
        if d and d.get("data"):
            vistos[fixa] = d["data"]
    for termo in ([] if vistos else [titulo, *extras]):
        q = urllib.parse.urlencode({"title": termo, "limit": 10, "order[relevance]": "desc",
                                    "contentRating[]": ["safe", "suggestive", "erotica"]}, doseq=True)
        d, _ = http_json(f"{api}/manga?{q}")
        for m in (d or {}).get("data", []):
            vistos.setdefault(m["id"], m)
        time.sleep(0.3)
    candidatos = []
    for m in vistos.values():
        at = m["attributes"]
        nomes = list(at["title"].values()) + [v for alt in at.get("altTitles", []) for v in alt.values()]
        sim = 1.0 if fixa else max(parecido(titulo, n) for n in nomes)
        candidatos.append((sim, m, nomes))
    # ordena pela semelhanca, descontando quem nao tem uma palavra marcante do nome
    candidatos.sort(key=lambda x: -(x[0] + ajuste_palavras(titulo, x[2])))
    resultado = {"fonte": "MangaDex", "volumes": {}, "candidatos": []}
    for sim, m, nomes in candidatos[:4]:
        resultado["candidatos"].append({"titulo": m["attributes"]["title"].get("en") or nomes[0],
                                        "semelhanca": round(sim, 2), "id": m["id"]})
    if not candidatos or max(c[0] for c in candidatos) < 0.6:
        resultado["aviso"] = "nenhum resultado com nome parecido"
        return resultado

    def cap_vol_de(mid):
        agg, _ = http_json(f"{api}/manga/{mid}/aggregate")
        votos = defaultdict(Counter)
        for vol, vd in ((agg or {}).get("volumes") or {}).items():
            if vol in ("none", "", None) or numero(vol) is None:
                continue
            chs = vd["chapters"]
            chs = chs.keys() if isinstance(chs, dict) else [c.get("chapter", "") for c in chs]
            for ch in chs:
                n = numero(ch)
                if n is not None:
                    votos[n][vol] += 1
        time.sleep(0.3)
        return {n: numero(c.most_common(1)[0][0]) for n, c in votos.items()}

    # Entre os de nome parecido (versoes coloridas, spin-offs...), fica com o que tem mais dados
    nota = lambda c: c[0] + ajuste_palavras(titulo, c[2])
    proximos = [c for c in candidatos[:5] if c[0] >= 0.6 and nota(c) >= nota(candidatos[0]) - 0.15]
    proximos = proximos or [max(candidatos, key=lambda c: c[0])]
    sim, m, nomes, cap_vol = max(((s, mm, nn, cap_vol_de(mm["id"])) for s, mm, nn in proximos),
                                 key=lambda x: (len(x[3]), x[0]))
    resultado.update({
        "escolhido": m["attributes"]["title"].get("en") or nomes[0],
        "link": f"https://mangadex.org/title/{m['id']}",
        "nomes": nomes[:12],
        "nomes_ja": [n for n in nomes if re.search(r"[぀-ヿ一-鿿]", n)][:4],
        "volumes": sanear(faixas(cap_vol)),
        "situacao": m["attributes"].get("status"),
        "lingua": m["attributes"].get("originalLanguage"),
        "ano": m["attributes"].get("year"),
        "ultimo_volume": m["attributes"].get("lastVolume") or None,
        "links": m["attributes"].get("links") or {},
    })
    return resultado


# ---------------------------------------------------------------- Wikipedia
def _template(texto, inicio):
    """Devolve o template {{...}} que comeca em 'inicio' (respeita aninhamento)."""
    nivel, j = 0, inicio
    while j < len(texto):
        if texto.startswith("{{", j):
            nivel += 1; j += 2; continue
        if texto.startswith("}}", j):
            nivel -= 1; j += 2
            if nivel == 0:
                return texto[inicio:j]
            continue
        j += 1
    return texto[inicio:]


def _args_topo(tpl):
    """Separa os argumentos de nivel 1 de um template."""
    corpo, args, nivel, atual = tpl[2:-2], [], 0, ""
    i = 0
    while i < len(corpo):
        if corpo.startswith("{{", i) or corpo.startswith("[[", i):
            nivel += 1; atual += corpo[i:i + 2]; i += 2; continue
        if corpo.startswith("}}", i) or corpo.startswith("]]", i):
            nivel -= 1; atual += corpo[i:i + 2]; i += 2; continue
        if corpo[i] == "|" and nivel == 0:
            args.append(atual); atual = ""
        else:
            atual += corpo[i]
        i += 1
    args.append(atual)
    return args


def _caps_da_lista(valor):
    nums = []
    for m in re.finditer(r"\{\{\s*Numbered list", valor, re.I):
        args = _args_topo(_template(valor, m.start()))
        start = next((int(a.split("=", 1)[1]) for a in args[1:] if re.match(r"\s*start\s*=\s*\d+", a)), 1)
        itens = [a for a in args[1:] if a.strip() and not re.match(r"\s*\w+\s*=", a)]
        nums += [float(start + k) for k in range(len(itens))]
    if nums:
        return nums
    for m in re.finditer(r"Chapters?\s*(\d+)\s*[-–~]\s*(\d+)", valor, re.I):
        nums += [float(k) for k in range(int(m.group(1)), int(m.group(2)) + 1)]
    if nums:
        return nums
    for linha in valor.splitlines():
        m = re.match(r"\s*[*#]\s*(?:[A-Za-z\.\" ]*?)?(\d+(?:\.\d+)?)", linha)
        if m:
            nums.append(float(m.group(1)))
    return nums


def wikipedia(titulo):
    resultado = {"fonte": "Wikipedia", "volumes": {}}
    paginas = []
    for termo in (f"List of {titulo} chapters", f"List of {titulo} volumes", titulo):
        q = urllib.parse.urlencode({"action": "query", "list": "search", "format": "json",
                                    "srlimit": 3, "srsearch": termo})
        d, _ = http_json(f"https://en.wikipedia.org/w/api.php?{q}")
        for r in (d or {}).get("query", {}).get("search", []):
            if r["title"] not in paginas and parecido(titulo, re.sub(r"^List of | (chapters|volumes|characters|episodes)$", "", r["title"])) > 0.55:
                paginas.append(r["title"])
    melhor = None
    for pag in paginas[:4]:
        txt = http_texto("https://en.wikipedia.org/w/index.php?action=raw&title=" + urllib.parse.quote(pag.replace(" ", "_")))
        if not txt:
            continue
        # Paginas listam varias series (principal, spin-offs): separa em grupos e
        # fica com o grupo que tem mais volumes
        grupos, vols, ultimo_vol = [], {}, 0
        for m in re.finditer(r"\{\{\s*Graphic novel list\s*\|", txt, re.I):
            args = _args_topo(_template(txt, m.start()))
            campos = {}
            for a in args[1:]:
                if "=" in a:
                    k, v = a.split("=", 1)
                    campos[k.strip()] = v
            vol = numero(campos.get("VolumeNumber", ""))
            if vol is None:
                continue
            caps = []
            for k, v in campos.items():
                if k.startswith("ChapterList"):
                    caps += _caps_da_lista(v)
            if vol <= ultimo_vol:  # numeracao recomecou: outra serie na mesma pagina
                grupos.append(vols)
                vols = {}
            ultimo_vol = vol
            if caps:
                vols[str(int(vol))] = [min(caps), max(caps)]
        grupos.append(vols)
        vols = max((sanear(g) for g in grupos), key=len)
        if vols and (melhor is None or len(vols) > len(melhor[1])):
            melhor = (pag, vols)
    if melhor:
        resultado.update({"pagina": melhor[0], "link": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(melhor[0].replace(" ", "_")),
                          "volumes": melhor[1]})
    else:
        resultado["aviso"] = "nenhuma tabela de capitulos por volume"
    return resultado


# ---------------------------------------------------------------- juntar
def comparar(fontes):
    """Marca, para cada fonte, quantos volumes batem com as outras."""
    def inteira(fx):  # 7.5 (extra/bonus) conta como parte do 7
        return fx and [int(fx[0]), int(fx[1])]
    for f in fontes:
        bate = 0
        for v, faixa in f["volumes"].items():
            if any(o is not f and inteira(o["volumes"].get(v)) == inteira(faixa) for o in fontes):
                bate += 1
        f["volumes_que_batem"] = bate
    return fontes


def buscar(titulo):
    import fontes as registro
    achados, nomes = [], []
    tarefas = []
    if registro.ligada("mangadex"):
        tarefas.append(("MangaDex", lambda: mangadex(titulo)))
    if registro.ligada("wikipedia"):
        tarefas.append(("Wikipedia", lambda: wikipedia(titulo)))
    exts = registro.com("divisao")
    for i, ext in enumerate(exts, 1):          # extensoes: recebem os outros nomes da serie; nome nunca aparece
        rotulo = registro.OUTRA if len(exts) == 1 else f"{registro.OUTRA} {i}"
        tarefas.append((rotulo, lambda ext=ext: ext.divisao(titulo, list(nomes))))
    for nome, func in tarefas:
        try:
            r = func()
        except Exception as e:
            r = {"fonte": nome, "volumes": {}, "aviso": f"erro: {e}"}
        if nome.startswith(registro.OUTRA):    # extensao: so a divisao; nada que diga de onde veio
            r = {"fonte": nome, "volumes": r.get("volumes") or {},
                 **({"aviso": "não achou a divisão"} if not r.get("volumes") else {})}
        r.setdefault("fonte", nome)
        r.setdefault("volumes", {})
        if nome == "MangaDex":
            nomes = [n for n in r.get("nomes", []) if n]
        achados.append(r)
    fontes = achados
    comparar(fontes)
    com_dados = [f for f in fontes if f["volumes"]]
    sugerida = None
    if com_dados:
        # prefere a fonte que mais concorda com as outras; depois a com mais volumes
        sugerida = max(com_dados, key=lambda f: (f["volumes_que_batem"], f["fonte"] != "MangaDex", len(f["volumes"])))["fonte"]
    return {"titulo": titulo, "buscado_em": time.strftime("%Y-%m-%d %H:%M"), "fontes": fontes, "sugerida": sugerida}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    r = buscar(sys.argv[1])
    for f in r["fontes"]:
        vols = f["volumes"]
        resumo = ", ".join(f"{v}:{a:g}-{b:g}" for v, (a, b) in list(vols.items())[:6])
        print(f"{f['fonte']:9} | {len(vols):2} vols | batem {f.get('volumes_que_batem', 0):2} | {f.get('aviso', '')} {f.get('escolhido', f.get('pagina', f.get('wiki', '')))}")
        if vols:
            print(f"          {resumo}{' ...' if len(vols) > 6 else ''}  ultimo: {list(vols.items())[-1]}")
    print("sugerida:", r["sugerida"])
