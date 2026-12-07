"""Sumario: separa em capitulos um volume .cbz que nao tem o numero do capitulo nas paginas.

Como (testado nos volumes de uma serie, 08/11/2026):
  1. acha a pagina do sumario ('CONTENTS') nas primeiras paginas e le, com o OCR do Windows,
     cada capitulo e a pagina impressa dele ('Summon 26: [...] .... 41');
  2. o numero impresso nao bate com a pagina do arquivo (o arquivo pode ter paginas a mais ou a menos), entao
     confere perto dela: a pagina de abertura traz o titulo ('Summon 26: [For the Art...]')
     e a ultima do capitulo traz 'Summon 25: END';
  3. o comeco de cada capitulo vem, nesta ordem: do titulo na pagina; da pagina depois do
     'END' do anterior; do numero do sumario corrigido pela diferenca medida nos vizinhos.
O resultado fica guardado em dados/sumarios.json (ler de novo leva ~30 s por volume) e
pode ser ajustado uma pagina para frente/tras na previa.
"""
import io
import json
import re
import subprocess
import tempfile
import threading
import time
import zipfile
from pathlib import Path

from PIL import Image

from caminhos import AQUI, DADOS

CACHE = "sumarios.json"
SCRIPT = AQUI / "ocr_windows.ps1"
PALAVRA_CAP = r"summon|chapter|chap|ch|episode|ep|act|cap[ií]tulo|cap|story|night|stage|round|lesson|quest|part"
RE_SUMARIO = re.compile(r"^(contents|sum[aá]rio|[ií]ndice|index)$", re.I)
RE_CAPITULO_PALAVRA = re.compile(r"^(chapter|cap[ií]tulo|cap\.?|ch\.)$", re.I)   # lista de capitulos (sumario sem titulo)
PAGINAS_DE_UM_VOLUME = 100     # com capa colorida e esse tamanho, e um volume (capitulo solto tem bem menos)
TRAVA = threading.Lock()


# ---------------------------------------------------------------- OCR
def ocr(imagens, escala=1):
    """OCR do Windows em cada imagem (bytes). Devolve [[{'t','x','y','w','h'}...] por imagem]."""
    if not imagens:
        return []
    with tempfile.TemporaryDirectory(prefix="mm-ocr-") as tmp:
        caminhos = []
        for i, dados in enumerate(imagens):
            im = Image.open(io.BytesIO(dados)).convert("L")
            if escala != 1:
                im = im.resize((im.width * escala, im.height * escala), Image.LANCZOS)
            if max(im.size) > 9000:
                im.thumbnail((9000, 9000))
            p = Path(tmp) / f"{i:04d}.png"
            im.save(p)
            caminhos.append(str(p))
        r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT),
                            "-Lista", "|".join(caminhos)], capture_output=True, text=True, encoding="utf-8",
                           errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), timeout=900)
        saida = {}
        for linha in r.stdout.splitlines():
            if linha.startswith("{"):
                d = json.loads(linha, strict=False)
                pal = d.get("palavras") or []
                saida[Path(d["imagem"]).name] = [pal] if isinstance(pal, dict) else pal
        return [saida.get(Path(c).name, []) for c in caminhos]


def texto(palavras):
    return " ".join(w["t"] for w in palavras)


# ---------------------------------------------------------------- sumario
def _numero_pagina(t):
    """Numero de pagina no fim da linha do sumario; o OCR as vezes le 1 como I/l ('Ill' = 111)."""
    t = t.strip(".·…:")
    if not t or len(t) > 3 or not re.fullmatch(r"[\dIlO]+", t) or not re.search(r"\d|^[Il]{2,3}$", t):
        return None
    return int(t.translate(str.maketrans("IlO", "110")))


def ler_sumario(palavras):
    """[{'cap', 'pagina', 'texto'}] na ordem; 'cap' None = posfacio/extra. Junta as palavras
    pela altura (cada linha do sumario) e pega o numero de pagina do fim da linha."""
    linhas = []
    for w in palavras:
        cy = w["y"] + w["h"] / 2
        l = next((l for l in linhas if abs(l["cy"] - cy) < max(w["h"], 12) * 0.6), None)
        if not l:
            l = {"cy": cy, "ws": []}
            linhas.append(l)
        l["ws"].append(w)
    itens = []
    for l in sorted(linhas, key=lambda l: l["cy"]):
        ws = sorted(l["ws"], key=lambda w: w["x"])
        txt = texto(ws)
        m = re.search(rf"\b({PALAVRA_CAP})\.?\s*(\d+(?:\.\d+)?)", txt, re.I)
        # a pagina e o numero DEPOIS do capitulo ('Summon 25:' nao e pagina 25)
        depois = ws[1:]
        if m:
            k = next((i for i, w in enumerate(ws) if re.search(re.escape(m.group(2)) + r"\W*$", w["t"])), 0)
            depois = ws[k + 1:]
        pag = next((p for p in (_numero_pagina(w["t"]) for w in reversed(depois)) if p is not None), None)
        if m:
            itens.append({"cap": float(m.group(2)), "palavra": m.group(1), "pagina": pag, "texto": txt})
        elif re.search(r"afterword|bonus|extra|special|posf[aá]cio", txt, re.I):
            itens.append({"cap": None, "pagina": pag, "texto": txt})
    return itens


def marcas(palavras, palavra):
    """('inicio'|'fim', capitulo) na pagina: 'Summon 26: [titulo]' / 'Summon 25: END'."""
    achou = []
    for m in re.finditer(rf"\b{re.escape(palavra)}\.?\s*(\d+(?:\.\d+)?)\s*:?\s*(END\b|\[)?", texto(palavras), re.I):
        achou.append(("fim" if (m.group(2) or "").upper() == "END" else "inicio", float(m.group(1))))
    return achou


def dividir(paginas, ler_ocr=None, progresso=None):
    """paginas: [bytes] do volume na ordem. Devolve {'capitulos': [{'n','inicio','como'}], ...}
    ou {'sem_sumario': motivo}. progresso(fracao 0-1, etapa) para a barra da previa."""
    n = len(paginas)
    ler_ocr = ler_ocr or ocr          # (procura na hora: os testes trocam o OCR)
    progresso = progresso or (lambda fr, et: None)
    progresso(0.05, "procurando o sumário nas primeiras páginas")
    primeiras = ler_ocr(paginas[:12], 2)
    idx = next((i for i, ws in enumerate(primeiras) if any(RE_SUMARIO.match(w["t"]) for w in ws)), None)
    if idx is None:
        return {"sem_sumario": "não achei a página do sumário"}
    itens = ler_sumario(primeiras[idx])
    caps = []
    for it in itens:
        if it["cap"] is not None and (not caps or it["cap"] > caps[-1]["cap"]):
            caps.append(it)
    if not caps:
        return {"sem_sumario": "o sumário não tem capítulos que eu reconheça"}
    palavra = caps[0]["palavra"]
    # paginas para conferir: perto do numero impresso de cada capitulo
    cand = set()
    for k, c in enumerate(caps):
        if c["pagina"] is not None:
            cand.update(range(c["pagina"] - 4, c["pagina"] + 5))
        else:
            ant = max([x["pagina"] for x in caps[:k] if x["pagina"]] + [idx])
            prox = next((x["pagina"] for x in caps[k + 1:] if x["pagina"]), n)
            cand.update(range(ant, prox + 5))
    cand = sorted(i for i in cand if idx < i < n)
    titulo, fim = {}, {}
    lidas = []
    for k in range(0, len(cand), 15):              # aos poucos, para a barra andar
        progresso(0.2 + 0.8 * k / max(1, len(cand)), f"sumário com {len(caps)} capítulos; conferindo as páginas ({k} de {len(cand)})")
        lidas += ler_ocr([paginas[i] for i in cand[k:k + 15]], 1)
    for i, ws in zip(cand, lidas):
        for tipo, cap in marcas(ws, palavra):
            (titulo if tipo == "inicio" else fim).setdefault(cap, []).append(i)
    # 1o: titulo na pagina
    inicio, como = {}, {}
    for c in caps:
        achados = titulo.get(c["cap"]) or []
        if achados:
            alvo = c["pagina"] if c["pagina"] is not None else achados[0]
            inicio[c["cap"]] = min(achados, key=lambda i: abs(i - alvo))
            como[c["cap"]] = "título"
    # 2o: depois do 'END' do anterior; 3o: sumario + diferenca dos vizinhos
    medidas = [(c["pagina"], inicio[c["cap"]] - c["pagina"]) for c in caps if c["cap"] in inicio and c["pagina"] is not None]
    for k, c in enumerate(caps):
        if c["cap"] in inicio:
            continue
        ant = caps[k - 1]["cap"] if k else None
        if ant is not None and fim.get(ant):
            inicio[c["cap"]] = max(fim[ant]) + 1
            como[c["cap"]] = "fim do anterior"
        elif c["pagina"] is not None:
            dif = min(medidas, key=lambda m: abs(m[0] - c["pagina"]))[1] if medidas else 1
            inicio[c["cap"]] = c["pagina"] + dif
            como[c["cap"]] = "sumário"
        elif k == 0:
            inicio[c["cap"]] = idx + 1
            como[c["cap"]] = "sumário"
        else:
            return {"sem_sumario": f"não consegui achar onde começa o cap. {c['cap']:g}"}
    ordem = [inicio[c["cap"]] for c in caps]
    if any(b <= a for a, b in zip(ordem, ordem[1:])) or ordem[-1] >= n:
        return {"sem_sumario": "os começos dos capítulos ficaram fora de ordem (sumário mal lido)"}
    lista = [{"n": c["cap"], "inicio": inicio[c["cap"]], "como": como[c["cap"]]} for c in caps]
    pular_transicoes(lista, lambda i: paginas[i], n)
    return {"pagina_sumario": idx, "palavra": palavra, "paginas": n, "transicoes": True, "capitulos": lista}


# ---------------------------------------------------------------- transicoes
LIMIAR_TRANSICAO = 0.8   # medido 08/11/2026: transicao 0,85-0,94 da pagina num tom so; capitulo <= 0,66


def eh_transicao(dados):
    """Pagina de transicao (cartao cinza com o titulo da serie, pagina quase vazia): quase tudo
    num tom so. Pagina de capitulo tem retícula/desenho e fica bem abaixo do limiar."""
    im = Image.open(io.BytesIO(dados)).convert("L")
    im.thumbnail((300, 300))
    h = im.histogram()
    moda = max(range(256), key=lambda i: h[i])
    return sum(h[max(0, moda - 12):moda + 13]) / max(1, sum(h)) >= LIMIAR_TRANSICAO


def pular_transicoes(caps, ler_pagina, n):
    """Comeco achado pelo 'END' do anterior ou pelo sumario: as paginas de transicao logo depois
    (ate 3) ficam com o capitulo anterior e o capitulo comeca na primeira pagina de verdade.
    Achado pelo titulo (exato) ou ajustado por voce: nao mexe."""
    for k, c in enumerate(caps):
        if c["como"] not in ("fim do anterior", "sumário") or k == 0:
            continue
        limite = caps[k + 1]["inicio"] - 1 if k + 1 < len(caps) else n - 1
        pulou = 0
        while pulou < 3 and c["inicio"] < limite and eh_transicao(ler_pagina(c["inicio"])):
            c["inicio"] += 1
            pulou += 1
        if pulou:
            c["pulou"] = pulou
    return caps


# ---------------------------------------------------------------- guardado
def _chave(arq):
    arq = Path(arq)
    if arq.is_dir():      # volume em pasta (item A, 10/11/2026): nome + quantas paginas + tamanho total
        fs = [f for f in arq.iterdir() if f.is_file()]
        return f"{arq.name}/|{len(fs)}|{sum(f.stat().st_size for f in fs)}"
    st = arq.stat()
    return f"{arq.name}|{st.st_size}|{int(st.st_mtime)}"


def _ler_cache():
    p = DADOS / CACHE
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except (OSError, ValueError):
        return {}


def _gravar_cache(c):
    p = DADOS / CACHE
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(c, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def _colorida(dados):
    """A pagina tem cor de verdade? (paginas de miolo sao preto e branco)"""
    import io
    from PIL import ImageChops, ImageStat
    with Image.open(io.BytesIO(dados)) as im:
        if im.mode in ("L", "1"):
            return False
        p = im.convert("RGB")
        p.thumbnail((240, 240))
        r, g, b = p.split()
        dif = max(ImageStat.Stat(ImageChops.difference(r, g)).extrema[0][1],
                  ImageStat.Stat(ImageChops.difference(g, b)).extrema[0][1])
        return dif > 12


def tem_paginas_de_volume(arq, membros, ler=False, ler_pagina=None, ler_ocr=None):
    """O arquivo tem as paginas de um volume fechado? Capa colorida na 1a pagina E um destes: 100 paginas
    ou mais (tamanho de volume), o sumario escrito ('Contents'...) ou uma pagina com a lista dos capitulos
    (3+ vezes 'Chapter' / 'Capitulo') nas primeiras paginas, pelo OCR do Windows. Muitos volumes nao tem
    a palavra 'Contents' (12/11/2026: 10 de 26 volumes de uma serie ficaram de fora so com ela).
    Guardado (cache); ler=False so devolve o que ja foi visto (None = nao sabe).
    membros: as paginas na ordem; ler_pagina(membro) -> bytes."""
    chave = "volume2?|" + _chave(arq)
    with TRAVA:
        g = _ler_cache().get(chave)
    if g is not None and g.get("paginas") == len(membros):
        return g["tem"]
    if not ler or not membros:
        return None
    tem = False
    try:
        if _colorida(ler_pagina(membros[0])):            # sem capa colorida: nem roda o OCR
            if len(membros) >= PAGINAS_DE_UM_VOLUME:
                tem = True
            else:
                lidas = (ler_ocr or ocr)([ler_pagina(m) for m in membros[1:9]], 2)
                tem = any(RE_SUMARIO.match(w["t"]) for ws in lidas for w in ws) or \
                    any(sum(1 for w in ws if RE_CAPITULO_PALAVRA.match(w["t"])) >= 3 for ws in lidas)
    except Exception:
        return None
    with TRAVA:
        c = _ler_cache()
        c[chave] = {"tem": tem, "paginas": len(membros), "arquivo": Path(arq).name}
        _gravar_cache(c)
    return tem


def do_volume(arq, membros, ler=False, ler_ocr=None, progresso=None, ler_pagina=None):
    """Divisao do volume pelo sumario: a guardada; se nao tiver e ler=True, le agora (lento).
    membros: as paginas do .cbz na ordem. Devolve o dicionario de dividir() ou None.
    ler_pagina(membro) -> bytes: para volume em pasta (sem ela, le do .cbz)."""
    chave = _chave(arq)
    if ler_pagina is None:
        def ler_pagina(m):
            with zipfile.ZipFile(arq) as z:
                return z.read(m)
    with TRAVA:
        guardado = _ler_cache().get(chave)
    if guardado is not None and guardado.get("paginas", len(membros)) == len(membros):
        if guardado.get("capitulos") and not guardado.get("transicoes"):
            # lido antes da regra das transicoes: aplica agora (so le as poucas paginas necessarias)
            pular_transicoes(guardado["capitulos"], lambda i: ler_pagina(membros[i]), len(membros))
            guardado["transicoes"] = True
            with TRAVA:
                c = _ler_cache()
                c[chave] = guardado
                _gravar_cache(c)
        return guardado
    if not ler:
        return None
    if progresso:
        progresso(0, "abrindo o volume")
    paginas = [ler_pagina(m) for m in membros]
    r = dividir(paginas, ler_ocr, progresso)
    r.update({"arquivo": Path(arq).name, "lido_em": time.strftime("%Y-%m-%d %H:%M")})
    r.setdefault("paginas", len(membros))
    with TRAVA:
        c = _ler_cache()
        c[chave] = r
        _gravar_cache(c)
    return r


def ajustar(arq, capitulo, delta):
    """Move o comeco de um capitulo uma pagina para frente (+1) ou para tras (-1)."""
    chave = _chave(arq)
    with TRAVA:
        c = _ler_cache()
        d = c.get(chave)
        if not d or not d.get("capitulos"):
            raise ValueError("esse volume ainda não foi lido pelo sumário")
        caps = d["capitulos"]
        k = next((i for i, x in enumerate(caps) if x["n"] == float(capitulo)), None)
        if k is None:
            raise ValueError("capítulo não encontrado no sumário")
        novo = caps[k]["inicio"] + int(delta)
        menor = caps[k - 1]["inicio"] + 1 if k else 0
        maior = caps[k + 1]["inicio"] - 1 if k + 1 < len(caps) else d["paginas"] - 1
        if not menor <= novo <= maior:
            raise ValueError("não dá para mover mais para esse lado")
        caps[k]["inicio"] = novo
        caps[k]["como"] = "ajustado por você"
        _gravar_cache(c)
        return d
