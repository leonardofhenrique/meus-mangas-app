"""Importacao: traz os mangas das pastas de origem para a biblioteca.

O que este modulo faz (as regras estao em docs/DECISOES.md, secao 6):
  - trata as imagens: no maximo 1920 px de altura, JPEG 85, fica o MENOR entre o JPEG,
    o PNG e o arquivo original (o que ja veio bom fica como veio); cor original;
  - le as origens: a pasta escolhida e uma serie ou uma colecao? o que esta esperando?
  - importa capitulos: grava ja tratado numa pasta temporaria, CONFERE e troca de uma vez;
    os originais NUNCA sao apagados (decisao de 12/11/2026); capitulo que ja existe so muda se voce
    mandar substituir;
  - importa volumes .cbz/.zip (0.7): separa os capitulos pelo 'c001' no nome de cada pagina
    (extras 'c004x1' entram no ultimo capitulo do volume);
  - guarda tudo no serie.json da pasta do titulo e um historico para Desfazer.

Nao importa o painel (para nao criar importacao circular): o painel chama estas funcoes.
"""
import copy
import io
import json
import re
import shutil
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

import sumario
from caminhos import DADOS

IMG = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
ARQUIVOS_VOLUME = {".cbz", ".zip", ".cbr", ".rar"}
ZIP = {".cbz", ".zip"}                   # .cbr/.rar ainda nao (precisaria de programa externo)
# numero do capitulo no nome da pagina: 'Titulo - c004 (v01) - p093 [...]'; 'c004x1' = extra do 4
RE_CAP = re.compile(r"(?<![a-z0-9])c(\d{1,4}(?:\.\d+)?)(x\d*)?(?![a-z0-9])", re.I)
RE_CAP_PASTA = re.compile(r"\b(?:chapter|chap|ch|cap[ií]tulo|cap)\W*(\d+(?:\.\d+)?)", re.I)
RE_PAG = re.compile(r"(?<![a-z0-9])p(\d{1,4})(?![a-z0-9])", re.I)
RE_VOL = re.compile(r"(?<![a-z0-9])v(?:ol(?:ume)?)?\.?\s*(\d{1,3})(?![0-9])", re.I)
PADRAO = {"qualidade_jpeg": 85, "altura_max": 1920}
QUALIDADES = (95, 90, 85, 80, 75)
SERIE_JSON = "serie.json"
TMP, SUBSTITUIDOS = ".importando", ".substituidos"
VOLUME_IMPORTADO = "Volume importado"   # a divisao veio do proprio arquivo do volume (sem o nome da origem)


# ---------------------------------------------------------------- utilidades
def ordem_natural(nome):
    """'p2' antes de 'p10'."""
    return [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", str(nome))]


def numero(nome):
    m = re.search(r"(\d+(?:\.\d+)?)\s*$", nome) or re.search(r"(\d+(?:\.\d+)?)", nome)
    return float(m.group(1)) if m else None


def nome_capitulo(n, original):
    """Nome no padrao da biblioteca: 'Chapter 001', 'Chapter 017.5'."""
    if n is None:
        return re.sub(r'[<>:"/\\|?*]', "", original).strip() or "Sem numero"
    inteiro = int(n)
    return f"Chapter {inteiro:03d}" if n == inteiro else f"Chapter {inteiro:03d}{str(n)[len(str(inteiro)):]}"


# O nome do arquivo traz, depois do titulo, coisas de quem montou o arquivo (entre parenteses ou
# colchetes). A limpeza e so pela POSICAO, sem lista de palavras (12/11/2026):
#   - com o numero do volume ('v01', 'Vol. 1', 'Volume 01'): tudo dali em diante sai;
#   - sem ele: a partir de 2 ou mais parenteses/colchetes seguidos, tudo sai; e o que tiver so um ano.
# Um parentese sozinho no fim fica (pode ser do titulo: 'Titulo (Volume)'); se ja existe um titulo com
# o nome sem ele, junta com esse (titulo_destino); senao, na previa da para corrigir.
RE_VOLUME_NO_NOME = re.compile(r"\s+(?:v|vol\.?|volume)\s*\d+(?:\.\d+)?(?:\s*-\s*v?\d+)?(?=$|[\s(\[])", re.I)
RE_GRUPO_NO_FIM = re.compile(r"\s*[(\[][^()\[\]]*[)\]]\s*$")
RE_GRUPOS_SEGUIDOS = re.compile(r"\s*[(\[][^()\[\]]*[)\]]\s*[(\[][^()\[\]]*[)\]].*$")
RE_ANO_NO_FIM = re.compile(r"\s*[(\[]\d{4}(?:\s*-\s*\d{2,4})?[)\]]\s*$")


def sem_grupos_no_fim(nome):
    """'Titulo (a) [b] (c)' -> ('Titulo', 3): tira todos os parenteses/colchetes do fim."""
    s, n = str(nome), 0
    while RE_GRUPO_NO_FIM.search(s):
        s, n = RE_GRUPO_NO_FIM.sub("", s), n + 1
    return s.strip(), n


def nome_limpo(nome):
    """'Titulo v01 (a) (2020) (b)' -> 'Titulo'; 'Titulo (a) (b) - x' -> 'Titulo'; 'Titulo (Volume)' fica."""
    s = str(nome).strip()
    m = RE_VOLUME_NO_NOME.search(s)
    if m:
        s = s[:m.start()]
    else:
        s = RE_ANO_NO_FIM.sub("", RE_GRUPOS_SEGUIDOS.sub("", s))
    s = s.strip(" -_.")
    s = re.sub(r'[<>:"/\\|?*]', "", re.sub(r"\s{2,}", " ", s)).strip()
    return s or str(nome)


def _normal(t):
    t = str(t).lower().replace("’", "'").replace("&", " and ")
    return re.sub(r"[\W_]+", "", t)


def _base(t):
    """O titulo sem o subtitulo ('Titulo ~Subtitulo...~' -> 'Titulo')."""
    return re.split(r"\s*[~:]\s*|\s+-\s+", str(t))[0]


def titulo_destino(nome_origem, conhecidos=None, caminho=None):
    """Com que nome a serie entra na biblioteca. conhecidos: [{'titulo', 'onde', 'caminho'}] na
    ordem de preferencia (biblioteca, sua divisao, origens). Escolhe UM nome para todas as origens
    do mesmo titulo: o primeiro conhecido igual (sem ligar para pontuacao) ou, se nao houver, com o
    mesmo titulo principal (sem o subtitulo); senao, o nome limpo.
    Devolve (titulo, onde): 'onde' = outro lugar (biblioteca ou outra origem) com esse titulo."""
    limpo = nome_limpo(nome_origem)
    outros = [c for c in conhecidos or [] if not caminho or c.get("caminho") != str(caminho)]
    n = _normal(limpo)
    escolhido = next((c["titulo"] for c in outros if _normal(c["titulo"]) == n), None)
    if not escolhido:                    # 'Titulo (Grupo)' junta com 'Titulo' que ja existe
        n2 = _normal(sem_grupos_no_fim(limpo)[0])
        escolhido = next((c["titulo"] for c in outros if _normal(c["titulo"]) == n2), None)
    b = _normal(_base(limpo))
    if not escolhido and len(b) >= 8:
        escolhido = next((c["titulo"] for c in outros if _normal(_base(c["titulo"])) == b), None)
    titulo = escolhido or limpo
    nt = _normal(titulo)
    onde = next((c["onde"] for c in outros if c["onde"] != "sua divisão" and _normal(c["titulo"]) == nt), None)
    return titulo, onde


RE_PASTA_VOLUME = re.compile(r"(?:^|\s-\s)volume\s*0*(\d+)\s*$", re.I)


def eh_pasta_volume(nome):
    """'Volume 05' ou 'Titulo - Volume 05' (depois de 'Organizar em volumes')."""
    return RE_PASTA_VOLUME.search(str(nome)) is not None


def numero_pasta_volume(nome):
    m = RE_PASTA_VOLUME.search(str(nome))
    return int(m.group(1)) if m else None


def capitulos_na_biblioteca(destino):
    """As pastas de capitulo do titulo na biblioteca: soltas e dentro das pastas de volume."""
    destino = Path(destino)
    if not destino.is_dir():
        return []
    caps = []
    for d in destino.iterdir():
        if not d.is_dir() or d.name.startswith("."):
            continue
        if eh_pasta_volume(d.name):
            caps += [c for c in d.iterdir() if c.is_dir()]
        else:
            caps.append(d)
    return caps


def eh_extra(nome):
    return bool(re.search(r"\bextra\b", nome, re.I))


def chave(nome):
    """O que identifica o capitulo: numero + se e o extra ('Chapter 004' x 'Chapter 004 - Extra')."""
    return numero(nome), eh_extra(nome)


def nome_destino(n, extra, original=""):
    return nome_capitulo(n, original) + (" - Extra" if extra else "")


def imagens(pasta):
    return sorted((f for f in Path(pasta).iterdir() if f.is_file() and f.suffix.lower() in IMG),
                  key=lambda f: ordem_natural(f.name))


def ler_json(arq):
    arq = Path(arq)
    try:
        return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}
    except (OSError, ValueError):
        return {}


def gravar_json(arq, dados):
    """Grava num .tmp e troca de uma vez (se o PC desligar no meio, o antigo fica inteiro)."""
    arq = Path(arq)
    tmp = arq.with_name(arq.name + ".tmp")
    tmp.write_text(json.dumps(dados, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(arq)


def config():
    """Qualidade do JPEG e altura maxima (Configuracoes > Importacao)."""
    c = (ler_json(DADOS / "config.json").get("importacao") or {})
    q = c.get("qualidade_jpeg", PADRAO["qualidade_jpeg"])
    return {"qualidade_jpeg": q if q in QUALIDADES else PADRAO["qualidade_jpeg"],
            "altura_max": int(c.get("altura_max") or PADRAO["altura_max"])}


# ---------------------------------------------------------------- imagens
def tons_de_cinza(im):
    """Imagem RGB que na pratica e cinza: salvar em cinza nao muda nada na imagem."""
    if im.mode in ("L", "1"):
        return True
    p = im.convert("RGB")
    p.thumbnail((240, 240))
    r, g, b = p.split()
    dif = max(ImageStat.Stat(ImageChops.difference(r, g)).extrema[0][1],
              ImageStat.Stat(ImageChops.difference(g, b)).extrema[0][1])
    return dif <= 12


def _sem_transparencia(im):
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        im = im.convert("RGBA")
        fundo = Image.new("RGB", im.size, "white")
        fundo.paste(im, mask=im.split()[-1])
        return fundo
    return im


def tratar_imagem(dados, extensao, qualidade=85, altura_max=1920):
    """Devolve (bytes, extensao_final, info). Fica o MENOR entre: o arquivo original (so se
    nao precisou diminuir e ja e JPEG/PNG), JPEG na qualidade escolhida e PNG (quando a
    origem e PNG ou parecida: pagina chapada costuma ficar menor em PNG)."""
    extensao = extensao.lower()
    im = Image.open(io.BytesIO(dados))
    im.load()
    original_wh = im.size
    im = _sem_transparencia(im)
    cinza = tons_de_cinza(im)
    im = im.convert("L" if cinza else "RGB")
    diminuiu = im.height > altura_max
    if diminuiu:
        im = im.resize((max(1, round(im.width * altura_max / im.height)), altura_max), Image.LANCZOS)
    candidatos = []
    if not diminuiu and extensao in (".jpg", ".jpeg", ".png"):
        candidatos.append((len(dados), dados, ".jpg" if extensao != ".png" else ".png", "original"))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=qualidade, optimize=True, progressive=True)
    candidatos.append((b.tell(), b.getvalue(), ".jpg", f"jpeg {qualidade}"))
    if extensao not in (".jpg", ".jpeg"):
        b = io.BytesIO()
        im.save(b, "PNG", optimize=True)
        candidatos.append((b.tell(), b.getvalue(), ".png", "png"))
    tam, saida, ext, escolha = min(candidatos, key=lambda c: c[0])
    return saida, ext, {"antes": len(dados), "depois": tam, "escolha": escolha,
                        "tamanho": original_wh, "final": im.size, "cinza": cinza}


def imagem_ok(arq):
    try:
        with Image.open(arq) as im:
            im.verify()
        return True
    except Exception:
        return False


def miniatura(arq, largura=180):
    """arq: caminho, ou 'arquivo.cbz::pagina' (pagina dentro do .cbz)."""
    arq = str(arq)
    if "::" in arq:
        zarq, membro = arq.split("::", 1)
        with zipfile.ZipFile(zarq) as z:
            arq = io.BytesIO(z.read(membro))
    im = _sem_transparencia(Image.open(arq))
    im = im.convert("L" if im.mode in ("L", "1") else "RGB")
    im.thumbnail((largura, largura * 3))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=80)
    return b.getvalue()


# ---------------------------------------------------------------- serie.json
def ler_serie(pasta_titulo):
    return ler_json(Path(pasta_titulo) / SERIE_JSON)


def salvar_serie(pasta_titulo, dados):
    dados = {"formato": 1, **dados}
    gravar_json(Path(pasta_titulo) / SERIE_JSON, dados)


def nova_serie(titulo, divisao=None, ids=None):
    s = {"formato": 1, "titulo": titulo, "criado_em": time.strftime("%Y-%m-%d %H:%M"),
         "ids": ids or {}, "capitulos": {}}
    if divisao:
        s["divisao"] = divisao
    return s


# ---------------------------------------------------------------- origens
def _tem_imagens(pasta):
    try:
        return any(f.is_file() and f.suffix.lower() in IMG for f in pasta.iterdir())
    except OSError:
        return False


# ---------------------------------------------------------------- volume fechado: .cbz OU pasta
# (Antes da 1.0, item A, 10/11/2026) Um volume fechado pode vir como .cbz/.zip ou como uma pasta com
# as paginas do volume inteiro. Os dois sao lidos do mesmo jeito: separados pelo 'c001' das paginas
# ou pelo sumario.
def eh_pasta_de_volume(pasta):
    """Pasta com as paginas de um VOLUME inteiro (nao de um capitulo): o nome diz volume
    ('Titulo v01', 'Vol. 3') e nao capitulo, ou as paginas tem o 'c001' de 2+ capitulos."""
    pasta = Path(pasta)
    if not pasta.is_dir() or not _tem_imagens(pasta) or RE_CAP_PASTA.search(pasta.name):
        return False
    if RE_VOL.search(pasta.name):
        return True
    caps = {m.group(1) for m in (RE_CAP.search(f.name) for f in imagens(pasta)) if m}
    return len(caps) >= 2


def membros_do_volume(arq):
    """As paginas do volume (nomes dentro do .cbz, ou nomes dos arquivos da pasta), sem ordenar."""
    arq = Path(arq)
    if arq.is_dir():
        return [f.name for f in imagens(arq)]
    with zipfile.ZipFile(arq) as z:
        return [i.filename for i in z.infolist() if not i.is_dir()
                and Path(i.filename).suffix.lower() in IMG
                and not any(p.startswith((".", "__MACOSX")) for p in Path(i.filename).parts)]


def ler_pagina(arq, membro):
    """Os bytes de uma pagina do volume (.cbz ou pasta)."""
    arq = Path(arq)
    if arq.is_dir():
        return (arq / membro).read_bytes()
    with zipfile.ZipFile(arq) as z:
        return z.read(membro)


def _nome_sem_extensao(arq):
    arq = Path(arq)
    return arq.name if arq.is_dir() else arq.stem


def numero_do_arquivo(arq):
    """Numero do capitulo pelo nome do arquivo/pasta: 'Chapter 45', 'c045', 'Titulo 045 (Grupo)'."""
    nome = _nome_sem_extensao(arq)
    m = RE_CAP_PASTA.search(nome) or RE_CAP.search(nome)
    if m:
        return float(m.group(1))
    m = re.search(r"(\d+(?:\.\d+)?)\s*$", sem_grupos_no_fim(nome)[0])
    return float(m.group(1)) if m else None


def endereco_pagina(arq, membro):
    """Como a miniatura acha a pagina: 'arquivo.cbz::pagina' ou o caminho do arquivo na pasta."""
    return str(Path(arq) / membro) if Path(arq).is_dir() else f"{arq}::{membro}"


def volumes_zip(pasta):
    """Os .cbz da serie. Serie de arquivos soltos na raiz da origem (ex.: 'Titulo v12 (Grupo).cbz'
    direto na pasta de origem): o caminho e <raiz>/<nome limpo>, que nao existe como pasta."""
    pasta = Path(pasta)
    if pasta.is_dir():
        fs = [f for f in pasta.iterdir() if f.is_file() and f.suffix.lower() in ZIP]
    elif pasta.parent.is_dir():
        fs = [f for f in pasta.parent.iterdir() if f.is_file() and f.suffix.lower() in ZIP and nome_limpo(f.stem) == pasta.name]
    else:
        fs = []
    return sorted(fs, key=lambda f: ordem_natural(f.name))


def soltos(raiz):
    """Series formadas por .cbz soltos na raiz: {nome limpo: [arquivos]} (so as que nao tem pasta)."""
    grupos = {}
    for f in Path(raiz).iterdir():
        if f.is_file() and f.suffix.lower() in ZIP:
            grupos.setdefault(nome_limpo(f.stem), []).append(f)
    return {n: fs for n, fs in grupos.items() if not (Path(raiz) / n).is_dir()}


def existe_origem(pasta, so=None):
    pasta = Path(pasta)
    if so:
        return any(_achar_item(pasta, i) for i in so)
    return pasta.is_dir() or bool(volumes_zip(pasta))


def _achar_item(pasta, id_):
    """O arquivo/pasta 'id_' escolhido no Explorer: dentro da serie, ou ao lado (serie de itens
    soltos, cujo caminho e <pasta de cima>/<nome limpo>, que nao existe)."""
    for base in (Path(pasta), Path(pasta).parent):
        c = base / id_
        if c.exists():
            return c
    return None


def volumes_em_pasta(pasta):
    """As pastas de volume fechado da serie (pastas com as paginas do volume inteiro)."""
    pasta = Path(pasta)
    if not pasta.is_dir():
        return []
    return sorted((d for d in pasta.iterdir() if not d.name.startswith(".") and eh_pasta_de_volume(d)),
                  key=lambda f: ordem_natural(f.name))


def ler_volume_zip(arq, sumarios=None, progresso=None, como_capitulo=False):
    """Capitulos dentro de um volume (.cbz ou pasta): [{'n', 'extra', 'paginas': [nome...]}] na ordem
    das paginas. Pagina sem numero de capitulo (sumario, transicao) fica com a pagina anterior.
    Se nenhuma pagina tiver o numero, separa pelo SUMARIO do volume (sumario.py):
    sumarios='cache' so usa o que ja foi lido; 'ler' le agora (lento); None nao tenta.
    Sem sumario: 'sem_numero' (fica na origem).
    como_capitulo: voce disse que o arquivo e UM capitulo solto: sem 'c001' nas paginas, o numero
    vem do nome do arquivo (nao le sumario)."""
    membros = membros_do_volume(arq)

    def pag(m):
        p = RE_PAG.search(Path(m).name)
        return int(p.group(1)) if p else None

    if membros and all(pag(m) is not None for m in membros):
        membros.sort(key=lambda m: (pag(m), ordem_natural(m)))
    else:
        membros.sort(key=ordem_natural)
    caps, atual, antes = [], None, []
    for m in membros:
        c = RE_CAP.search(Path(m).name)
        if c:
            k = (float(c.group(1)), bool(c.group(2)))
        else:
            d = RE_CAP_PASTA.search(str(Path(m).parent)) if Path(m).parent.name else None
            k = (float(d.group(1)), False) if d else None
        if k is None:
            if atual:
                atual["paginas"].append(m)
            else:
                antes.append(m)          # antes do primeiro capitulo: vai para o primeiro
            continue
        if not atual or (atual["n"], atual["extra"]) != k:
            atual = next((x for x in caps if (x["n"], x["extra"]) == k), None)
            if not atual:
                atual = {"n": k[0], "extra": k[1], "paginas": []}
                caps.append(atual)
        atual["paginas"].append(m)
    if caps and antes:
        caps[0]["paginas"][:0] = antes
    # extras ('c004x1') nao viram capitulo: entram no capitulo deles (c004x -> cap. 4), que
    # quase sempre e o ultimo do volume (decisao de 08/11/2026: assim o painel nao acusa
    # capitulo/volume estranho). Sem o capitulo no volume: vao para o ultimo. Volume so de
    # extras fica como esta.
    normais = [c for c in caps if not c["extra"]]
    extras = [c for c in caps if c["extra"]]
    if normais and extras:
        ordem = {m: i for i, m in enumerate(membros)}
        for e in extras:
            dono = next((c for c in normais if c["n"] == e["n"]), normais[-1])
            dono["paginas"] = sorted(dono["paginas"] + e["paginas"], key=lambda m: ordem[m])
            dono.setdefault("extras", []).append(f"c{e['n']:g}x")
        caps = normais
    motivo = None
    if membros and not caps and como_capitulo:
        n = numero_do_arquivo(Path(arq))
        if n is not None:
            caps.append({"n": n, "extra": eh_extra(Path(arq).stem), "paginas": list(membros)})
        else:
            motivo = "sem o número do capítulo no nome do arquivo"
    elif membros and not caps and sumarios:
        d = sumario.do_volume(arq, membros, ler=(sumarios == "ler"), progresso=progresso,
                              ler_pagina=lambda m: ler_pagina(arq, m))
        if d and d.get("capitulos"):
            lista = d["capitulos"]
            for k, c in enumerate(lista):
                ini = 0 if k == 0 else c["inicio"]          # capa e sumario vao no 1o capitulo
                fim = lista[k + 1]["inicio"] if k + 1 < len(lista) else len(membros)   # posfacio: no ultimo
                caps.append({"n": float(c["n"]), "extra": False, "paginas": membros[ini:fim], "como": c["como"],
                             "inicio": c["inicio"], "pulou": c.get("pulou", 0),
                             "mostrar": membros[min(c["inicio"], len(membros) - 1)]})
        elif d:
            motivo = d.get("sem_sumario")
        else:
            motivo = "sumário ainda não lido (a prévia lê)"
    v = RE_VOL.search(_nome_sem_extensao(arq))
    return {"arquivo": Path(arq), "volume": f"{int(v.group(1)):02d}" if v else None,
            "capitulos": caps, "sem_numero": bool(membros) and not caps, "paginas": len(membros),
            "pelo_sumario": bool(caps) and "como" in caps[0], "motivo": motivo}


FORMATOS = ("volume", "capitulo")


def _membros_em_ordem(arq):
    membros = membros_do_volume(arq)

    def pag(m):
        p = RE_PAG.search(Path(m).name)
        return int(p.group(1)) if p else None
    if membros and all(pag(m) is not None for m in membros):
        return sorted(membros, key=lambda m: (pag(m), ordem_natural(m)))
    return sorted(membros, key=ordem_natural)


# quem le capa + sumario (troca nos testes: o OCR do Windows nao e usado la)
PAGINAS_DE_VOLUME = sumario.tem_paginas_de_volume


def detectar_formato(arq, ler=False):
    """'volume' se o arquivo tem as paginas de um volume fechado (capa colorida + sumario), senao
    'capitulo'; None = ainda nao foi lido (ler=False). Regra de 12/11/2026 (item 4d)."""
    try:
        membros = _membros_em_ordem(arq)
        tem = PAGINAS_DE_VOLUME(arq, membros, ler, lambda m: ler_pagina(arq, m))
    except (zipfile.BadZipFile, OSError):
        return None                                  # arquivo com defeito: fica o palpite (e o erro aparece depois)
    return None if tem is None else ("volume" if tem else "capitulo")


def _varios_capitulos(pasta):
    """As paginas trazem o numero do capitulo ('c001')? Entao o numero vem delas, nao do nome da pasta."""
    return any(RE_CAP.search(f.name) for f in imagens(pasta))


def _candidata_a_volume(pasta):
    """Pasta com imagens que pode ser um volume inteiro (as outras sao capitulo, sem ler nada)."""
    return eh_pasta_de_volume(pasta) or len(imagens(pasta)) >= 70


def unidades_da_serie(pasta, classes=None, so=None, detectar=None):
    """Cada coisa que veio na serie: um .cbz ou uma pasta (de volume ou de capitulo).
    [{'id', 'caminho', 'tipo': 'zip'|'pasta', 'detectado', 'formato'}]. 'formato' e o que voce
    escolheu na previa (classes[id]['formato']) ou o detectado lendo o arquivo (12/11/2026):
      - .cbz com capa e sumario = 'volume'; .cbz sem isso = 'capitulo' (separa e conta os de dentro);
      - pasta de capitulo (inclusive os de um volume separado por capitulo) = 'capitulo';
      - pasta com um volume inteiro (capa e sumario) = 'volume'.
    detectar: None/'cache' = so o que ja foi lido (sem leitura: o palpite pelo nome); 'ler' = le agora."""
    pasta = Path(pasta)
    classes = classes or {}
    us = []

    def junta(id_, caminho, tipo, palpite):
        detectado = palpite
        if tipo == "zip" or (palpite == "volume" or _candidata_a_volume(caminho)):
            lido = detectar_formato(caminho, ler=detectar == "ler") if detectar else None
            detectado = lido or palpite
        f = (classes.get(id_) or {}).get("formato")
        u = {"id": id_, "caminho": caminho, "tipo": tipo, "detectado": detectado,
             "formato": f if f in FORMATOS else detectado}
        if tipo == "pasta" and u["formato"] == "capitulo" and _varios_capitulos(caminho):
            u["varios"] = True                        # paginas com 'c001': separa e numera por elas
        us.append(u)

    if so:          # escolhidos no Explorer (item B): so eles, mesmo que a pasta tenha outras coisas
        for id_ in so:
            c = _achar_item(pasta, id_)
            if c is None:
                continue
            if c.is_file() and c.suffix.lower() in ZIP:
                junta(id_, c, "zip", "volume")
            elif c.is_dir() and _tem_imagens(c):
                junta(id_, c, "pasta", "volume" if eh_pasta_de_volume(c) else "capitulo")
        return sorted(us, key=lambda u: ordem_natural(u["id"]))
    for f in volumes_zip(pasta):
        junta(f.name, f, "zip", "volume")
    if pasta.is_dir():
        for d in sorted(pasta.iterdir(), key=lambda f: ordem_natural(f.name)):
            if not d.is_dir() or d.name.startswith("."):
                continue
            if _tem_imagens(d):
                junta(d.name, d, "pasta", "volume" if eh_pasta_de_volume(d) else "capitulo")
            else:           # 'Volume 01/Chapter 003': capitulos agrupados numa pasta de volume
                for c in sorted(d.iterdir(), key=lambda f: ordem_natural(f.name)):
                    if c.is_dir() and _tem_imagens(c):
                        junta(f"{d.name}/{c.name}", c, "pasta", "capitulo")
    return sorted(us, key=lambda u: ordem_natural(u["id"]))


def _pasta_de_capitulo(u):
    return u["tipo"] == "pasta" and u["formato"] == "capitulo" and not u.get("varios")


def formato_das_unidades(us):
    """O rotulo da serie na tela: 'por capítulos', 'volumes .cbz', 'volumes em pasta', 'misto'..."""
    vols = [u for u in us if u["formato"] == "volume"]
    caps = [u for u in us if u["formato"] == "capitulo"]
    if not us:
        return None
    if vols and caps:
        return "misto"
    if vols:
        tipos = {u["tipo"] for u in vols}
        return "volumes .cbz" if tipos == {"zip"} else ("volumes em pasta" if tipos == {"pasta"} else "volumes .cbz e em pasta")
    return "capítulos .cbz" if {u["tipo"] for u in caps} == {"zip"} else "por capítulos"


def capitulos_dos_volumes(pasta, sumarios=None, motivos=None, classes=None):
    """Todos os capitulos dos volumes da serie (.cbz e pastas de volume; um capitulo pode estar em
    dois volumes). pasta: a pasta da serie ou a lista de unidades (unidades_da_serie) a ler.
    Devolve (capitulos, volumes_sem_numero, volumes_com_erro). motivos: dict que recebe
    {arquivo: por que nao deu para separar}."""
    if isinstance(pasta, list):
        us = pasta
    else:
        us = [u for u in unidades_da_serie(pasta, classes) if not _pasta_de_capitulo(u)]
    juntos, sem, ruins = {}, [], []
    faltam = []                     # volumes cujo sumario vai ser lido agora (lento): para a barra
    if sumarios == "ler":
        for u in us:
            if u["formato"] != "volume":
                continue
            try:
                v = ler_volume_zip(u["caminho"], "cache")
            except (zipfile.BadZipFile, OSError):
                continue
            if v["sem_numero"] and (v.get("motivo") or "").startswith("sumário ainda não lido"):
                faltam.append(u["caminho"])
        _previa_mudar(volumes_total=len(faltam), volume_atual=0)
    for u in us:
        arq = u["caminho"]
        prog = None
        if arq in faltam:
            _previa_mudar(volume_atual=faltam.index(arq) + 1, volume=arq.name, fracao=0, etapa="abrindo o volume")
            prog = lambda fr, et: _previa_mudar(fracao=fr, etapa=et)   # noqa: E731
        try:
            v = ler_volume_zip(arq, sumarios if u["formato"] == "volume" else None, prog,
                               como_capitulo=u["formato"] == "capitulo")
        except (zipfile.BadZipFile, OSError) as e:
            ruins.append(f"{arq.name}: {e}")
            continue
        if v["sem_numero"]:
            sem.append(arq.name)
            if motivos is not None:
                motivos[arq.name] = v.get("motivo") or "sem o número do capítulo nas páginas"
            continue
        for c in v["capitulos"]:
            k = (c["n"], c["extra"])
            x = juntos.setdefault(k, {"n": c["n"], "extra": c["extra"], "destino": nome_destino(c["n"], c["extra"]),
                                      "paginas": [], "arquivos": [], "volume": v["volume"],
                                      "unidade": u["id"], "formato_origem": u["formato"]})
            if c.get("como") and "como" not in x:
                x.update({"como": c["como"], "mostrar": (arq, c["mostrar"]), "inicio": c["inicio"], "pulou": c.get("pulou", 0)})
            x["paginas"] += [(arq, m) for m in c["paginas"]]
            if arq not in x["arquivos"]:
                x["arquivos"].append(arq)
    caps = sorted(juntos.values(), key=lambda c: (c["n"], c["extra"]))
    for c in caps:
        c["origem"] = c["destino"] + (f" (v{c['volume']})" if c["volume"] else f" ({c['arquivos'][0].name})")
    return caps, sem, ruins


def capitulos_da_origem(pasta):
    """Pastas com imagens dentro da serie (tambem dentro de 'Volume NN')."""
    caps = []
    if not Path(pasta).is_dir():
        return caps
    for item in sorted(Path(pasta).iterdir(), key=lambda f: ordem_natural(f.name)):
        if not item.is_dir() or item.name.startswith("."):
            continue
        if _tem_imagens(item):
            caps.append(item)
        else:
            caps.extend(c for c in sorted(item.iterdir(), key=lambda f: ordem_natural(f.name))
                        if c.is_dir() and _tem_imagens(c))
    return caps


def formato(pasta, caps=None):
    """'por capítulos', 'volume completo', 'misto' (a mesma regra da Biblioteca: o nome manda)."""
    caps = capitulos_da_origem(pasta) if caps is None else caps
    if not Path(pasta).is_dir():
        return "volume completo" if volumes_zip(pasta) else None
    arquivos = [f for f in Path(pasta).iterdir() if f.is_file() and f.suffix.lower() in ARQUIVOS_VOLUME]
    if not caps:
        return "volume completo" if arquivos else None
    nomes_cap = sum(1 for c in caps if re.search(r"(^|\W)(chapter|ch|cap|capitulo|capítulo|episode|ep)\s*\.?\s*\d+", c.name, re.I))
    nomes_vol = sum(1 for c in caps if re.search(r"(^|\W)(v|vol|volume)\s*\.?\s*\d+", c.name, re.I))
    if nomes_cap > len(caps) / 2:
        em_volume = False
    else:
        tams = sorted(len(imagens(c)) for c in caps)
        em_volume = nomes_vol > len(caps) / 2 or tams[len(tams) // 2] >= 70
    if arquivos and not em_volume:
        return "misto"
    return "volume completo" if em_volume else "por capítulos"


def eh_serie(pasta):
    pasta = Path(pasta)
    if not pasta.is_dir():
        return bool(volumes_zip(pasta))
    try:
        itens = list(pasta.iterdir())
    except OSError:
        return False
    if any(f.is_file() and f.suffix.lower() in ARQUIVOS_VOLUME for f in itens):
        return True
    return any(d.is_dir() and not d.name.startswith(".") and _tem_imagens(d) for d in itens) or \
        any(d.is_dir() and re.match(r"volume", d.name, re.I) and any(_tem_imagens(c) for c in d.iterdir() if c.is_dir())
            for d in itens)


def resumo_serie(pasta, biblioteca=None, conhecidos=None, so=None):
    """O que tem na serie da origem e o que ja esta na biblioteca (com o nome que vai ter la).
    so: so estes itens (escolhidos no Explorer)."""
    pasta = Path(pasta)
    us = unidades_da_serie(pasta, so=so, detectar="cache")
    nao_lidos = [f for f in pasta.iterdir() if f.is_file() and f.suffix.lower() in ARQUIVOS_VOLUME - ZIP] if pasta.is_dir() and not so else []
    titulo, junta = titulo_destino(pasta.name, conhecidos, pasta)
    fmt = formato_das_unidades(us)
    vols = [u for u in us if not _pasta_de_capitulo(u)]
    sem, ruins, zcaps = [], [], []
    if vols:
        zcaps, sem, ruins = capitulos_dos_volumes(vols, "cache")
    chaves = [chave(u["caminho"].name) for u in us if _pasta_de_capitulo(u)] + [(c["n"], c["extra"]) for c in zcaps]
    repetidos = _repetidos_pasta_e_volume(us, zcaps)
    if fmt is None and nao_lidos:
        fmt = "volume completo"
    nums = sorted(n for n, _ in chaves if n is not None)
    ja = set()
    if biblioteca:
        destino = Path(biblioteca) / titulo
        if destino.is_dir():
            ja = {chave(c.name) for c in capitulos_na_biblioteca(destino)}
    return {
        "nome": pasta.name, "caminho": str(pasta), "formato": fmt, "titulo": titulo, "junta_com": junta,
        "soltos": not pasta.is_dir(), "so": list(so) if so else None,
        "capitulos": len(chaves), "volumes_arquivo": len(vols) + len(nao_lidos),
        "volumes_sem_numero": sem, "volumes_com_erro": ruins,
        "volumes_nao_lidos": len(nao_lidos), "repetidos": repetidos,
        "de": nums[0] if nums else None, "ate": nums[-1] if nums else None,
        "ja_na_biblioteca": sum(1 for k in chaves if k in ja),
        "novos": sum(1 for k in chaves if k not in ja),
        "titulo_na_biblioteca": bool(biblioteca and (Path(biblioteca) / titulo).is_dir()),
        # capitulos em pasta, volumes (.cbz ou pasta) ou os dois juntos, se nao tiver capitulo repetido
        "importavel": bool(chaves or sem) and not repetidos,
    }


def _repetidos_pasta_e_volume(us, zcaps):
    """Capitulos que estao numa pasta de capitulo E dentro de um volume da mesma serie."""
    nos_volumes = {(c["n"], c["extra"]): c for c in zcaps}
    rep = []
    for u in us:
        if _pasta_de_capitulo(u):
            k = chave(u["caminho"].name)
            if k in nos_volumes:
                rep.append(f"{u['id']} = {nos_volumes[k]['origem']}")
    return rep


def nome_valido(titulo):
    """Nome de pasta aceitavel para o titulo (sem barras nem caracteres proibidos no Windows)."""
    t = re.sub(r'[<>:"/\\|?*]', "", str(titulo or "")).strip().strip(".")
    return t or None


def pasta_valida(pasta):
    """Caminho vazio viraria a pasta atual (Path("") == "."): recusa."""
    texto = str(pasta or "").strip().strip('"')
    if not texto:
        raise ValueError("nenhuma pasta informada")
    return Path(texto)


def series_da_raiz(raiz):
    """As series de uma pasta com varias: subpastas + grupos de .cbz soltos na raiz."""
    raiz = Path(raiz)
    pastas = [d for d in raiz.iterdir() if d.is_dir() and not d.name.startswith(".") and eh_serie(d)]
    return sorted(pastas + [raiz / n for n in soltos(raiz)], key=lambda f: ordem_natural(f.name))


def analisar(pasta, biblioteca=None, conhecidos=None):
    """A pasta escolhida e uma serie ou uma colecao (varias series)?"""
    pasta = pasta_valida(pasta)
    if not pasta.is_dir():
        raise ValueError("pasta nao encontrada")
    if _tem_imagens(pasta):
        # a pasta escolhida E um capitulo ou um volume (item B): entra so ela, como item da serie
        serie, id_ = item_escolhido(pasta)
        return {"tipo": "série", "series": [resumo_serie(serie, biblioteca, conhecidos, so=[id_])]}
    # .cbz de VARIAS series soltos na mesma pasta: e colecao (cada grupo vira uma serie)
    if eh_serie(pasta) and (len(soltos(pasta)) <= 1 or capitulos_da_origem(pasta)):
        return {"tipo": "série", "series": [resumo_serie(pasta, biblioteca, conhecidos)]}
    series = [resumo_serie(d, biblioteca, conhecidos) for d in series_da_raiz(pasta)]
    return {"tipo": "coleção" if series else "vazia", "series": series}


def item_escolhido(pasta):
    """Pasta de um capitulo/volume escolhida sozinha: (caminho da serie, id do item).
      - 'Serie/Chapter 12' -> ('Serie', 'Chapter 12');
      - 'Serie/Volume 01/Chapter 3' -> ('Serie', 'Volume 01/Chapter 3');
      - 'Downloads/Serie v01' (volume) -> ('Downloads/Serie', 'Serie v01'): o nome vem do volume;
      - 'Serie v06/jpeg' (volume pelo 'c001' das paginas, nome sem a serie) -> ('Serie v06', 'jpeg')."""
    pasta = Path(pasta)
    if eh_pasta_de_volume(pasta) and RE_VOL.search(pasta.name):
        return pasta.parent / nome_limpo(pasta.name), pasta.name
    if re.match(r"vol(ume)?\b", pasta.parent.name, re.I) and pasta.parent.parent != pasta.parent:
        return pasta.parent.parent, f"{pasta.parent.name}/{pasta.name}"
    return pasta.parent, pasta.name


def analisar_arquivos(arquivos, biblioteca=None, conhecidos=None):
    """.cbz/.zip escolhidos no Explorer (item B): cada serie (nome limpo) vira um item, so com eles."""
    grupos = {}
    for a in arquivos or []:
        f = Path(str(a or "").strip().strip('"'))
        if not (f.is_file() and f.suffix.lower() in ZIP):
            raise ValueError(f"não é um .cbz/.zip: {f.name or a}")
        grupos.setdefault((str(f.parent), nome_limpo(f.stem)), []).append(f.name)
    if not grupos:
        raise ValueError("nenhum arquivo escolhido")
    series = [resumo_serie(Path(pai) / nome, biblioteca, conhecidos, so=sorted(ids, key=ordem_natural))
              for (pai, nome), ids in sorted(grupos.items(), key=lambda kv: ordem_natural(kv[0][1]))]
    return {"tipo": "série" if len(series) == 1 else "coleção", "series": series}


def esperando(origens, biblioteca=None, conhecidos=None):
    """O que esta nas origens esperando importacao (so olha, nao mexe)."""
    saida = []
    for raiz in origens:
        raiz = Path(raiz)
        if not raiz.is_dir():
            continue
        for d in series_da_raiz(raiz):
            r = resumo_serie(d, biblioteca, conhecidos)
            if r["capitulos"] or r["volumes_arquivo"]:
                saida.append({**r, "origem": str(raiz)})
    return saida


# ---------------------------------------------------------------- previa
def _info_capitulo(pasta):
    imgs = imagens(pasta)
    larg = alt = 0
    if imgs:
        try:
            with Image.open(imgs[len(imgs) // 2]) as im:
                larg, alt = im.size
        except Exception:
            pass
    return {"caminho": str(pasta), "paginas": len(imgs), "bytes": sum(f.stat().st_size for f in imgs),
            "largura": larg, "altura": alt}


def volumes_da_importacao(fontes):
    """Volumes que vieram fechados: {numero: (primeiro cap., ultimo cap., arquivo)}. Viram divisao
    'Volume importado' (confianca maxima: o volume veio com esses capitulos). Uma extensao de marcacao pode
    deixar algum de fora (entra_na_divisao)."""
    vols = {}
    for c in fontes:
        if c.get("formato_origem", "volume") != "volume" or not entra_na_divisao(c.get("marcas")):
            continue
        if c.get("arquivos") and c.get("volume") and c["n"] is not None:
            x = vols.setdefault(int(c["volume"]), {"ns": [], "arquivo": c["arquivos"][0].name})
            x["ns"].append(c["n"])
    return {v: (min(x["ns"]), max(x["ns"]), x["arquivo"]) for v, x in sorted(vols.items())}


def _faixa(a, b):
    return [int(a) if a == int(a) else a, int(b) if b == int(b) else b]


def faixa_do_volume(a, b, antes=None):
    """Faixa do volume que veio fechado. Se a sua divisao so difere por um capitulo x.5 nas
    pontas (ex.: 14-18.5 x 14-18: o 18.5 do site de capitulos nao vem no volume, mas ja fica no
    volume do 18), mantem a sua: nao e mudanca de verdade."""
    if antes and len(antes) == 2:
        x, y = float(antes[0]), float(antes[1])
        if int(x) == int(a) and int(y) == int(b):
            return _faixa(x, y)
    return _faixa(a, b)


PREVIA = {"rodando": False}      # andamento da previa (a barra da tela le isto)
_TRAVA_PREVIA = threading.Lock()


def _previa_mudar(**kw):
    with _TRAVA_PREVIA:
        PREVIA.update(kw)


def estado_previa():
    with _TRAVA_PREVIA:
        return dict(PREVIA)


def previa(pasta_serie, biblioteca, divisao_atual=None, titulo=None, conhecidos=None, divisao_de=None, classes=None,
           so=None):
    """Capitulos que vao entrar e os que ja existem na biblioteca (com o que comparar).
    titulo: com que nome entra (escolhido por voce); sem ele, o nome limpo / o titulo que ja existe.
    divisao_atual (ou divisao_de(titulo)): a divisao que o titulo ja tem (o que o 'Volume importado' muda)."""
    _previa_mudar(rodando=True, titulo=Path(str(pasta_serie)).name, etapa="lendo os capítulos",
                  volumes_total=0, volume_atual=0, volume=None, fracao=0)
    try:
        return _previa(pasta_serie, biblioteca, divisao_atual, titulo, conhecidos, divisao_de, classes, so)
    finally:
        _previa_mudar(rodando=False)


# ---------------------------------------------------------------- encaixes da marcacao (extensao)
# A base so sabe se cada coisa veio como VOLUME (fechado) ou CAPITULO (solto). Uma extensao com a
# capacidade 'opcoes' (fontes.py) pode acrescentar MARCAS (guardadas junto de cada capitulo no
# serie.json) e dizer como elas aparecem: opcoes() na previa, marcas_padrao(formato, nome),
# campo_faixa(), resumo(unidades), entra_na_divisao(marcas), peso(formato, marcas), rotulo(formato,
# marcas), marcas_do_registro(info), selo(registro, capitulos), menu(registro, capitulos),
# aplicar(pasta_titulo, resposta) e tag_cbz(volume, registros, eua_volumes, contexto).
OPCOES_BASE = [{"valor": "volume", "rotulo": "Volume", "formato": "volume", "marcas": {}},
               {"valor": "capitulo", "rotulo": "Capítulos", "formato": "capitulo", "marcas": {}}]


def marcacao():
    """A extensao de marcacao ligada (a primeira), ou None."""
    import fontes
    m = fontes.com("opcoes")
    return m[0] if m else None


def _ext(nome):
    m = marcacao()
    return getattr(m, nome, None) if m else None


def formato_do_registro(info):
    info = info or {}
    return info.get("formato_origem") or ("volume" if info.get("arquivo") else "capitulo")


def classe_do_registro(info):
    """(formato, marcas) de um capitulo da biblioteca."""
    f = _ext("marcas_do_registro")
    return formato_do_registro(info), (f(info or {}) if f else {})


def entra_na_divisao(marcas):
    f = _ext("entra_na_divisao")
    return f(marcas or {}) if f else True


def peso(formato, marcas):
    """Quem fica quando o capitulo ja existe: o que veio de volume fechado (ou o que a extensao disser)."""
    f = _ext("peso")
    return f(formato, marcas or {}) if f else (formato == "volume",)


def rotulo(formato, marcas):
    f = _ext("rotulo")
    return f(formato, marcas or {}) if f else ("de volume fechado" if formato == "volume" else "capítulo solto")


def opcoes_da_previa():
    f = _ext("opcoes")
    return f() if f else OPCOES_BASE


def _opcao_de(formato, marcas, opcoes):
    for o in opcoes:
        if o["formato"] == formato and all(marcas.get(k) == v for k, v in (o.get("marcas") or {}).items()):
            return o["valor"]
    return None


def resumo_das_unidades(unidades):
    f = _ext("resumo")
    if f:
        return f(unidades)
    vol = sum(1 for u in unidades if u["formato"] == "volume")
    cap = len(unidades) - vol
    partes = ([f"{vol} volume{'s' if vol != 1 else ''}"] if vol else []) + \
        ([f"{cap} {'item' if cap == 1 else 'itens'} de capítulos"] if cap else [])
    return " · ".join(partes)


def _numero_da_unidade(u, fontes):
    if u["formato"] == "volume":
        v = RE_VOL.search(_nome_sem_extensao(u["caminho"]))
        return int(v.group(1)) if v else None
    ns = [f["n"] for f in fontes if f.get("unidade") == u["id"] and f["n"] is not None]
    return ns[0] if ns else numero_do_arquivo(u["caminho"])


def _previa(pasta_serie, biblioteca, divisao_atual=None, titulo=None, conhecidos=None, divisao_de=None, classes=None,
            so=None):
    pasta_serie = pasta_valida(pasta_serie)
    if not existe_origem(pasta_serie, so):
        raise ValueError("pasta nao encontrada")
    sugerido, junta = titulo_destino(pasta_serie.name, conhecidos, pasta_serie)
    titulo = nome_valido(titulo) or sugerido
    if divisao_de and divisao_atual is None:
        divisao_atual = divisao_de(titulo)
    destino = Path(biblioteca) / titulo
    na_bib = {chave(c.name): c for c in capitulos_na_biblioteca(destino)}   # tambem dentro dos volumes
    caps, conflitos, motivos = [], [], {}
    registro = (ler_serie(destino).get("capitulos") or {}) if destino.is_dir() else {}
    fontes, sem, ruins = fontes_da_serie(pasta_serie, "ler", motivos, classes, so, detectar="ler")
    for f in fontes:
        item = {"origem": f["origem"], "numero": f["n"], "destino": f["destino"], "unidade": f["unidade"],
                "formato_origem": f["formato_origem"], "marcas": f["marcas"], **f["info"]()}
        if f.get("como"):
            item.update({"como": f["como"], "arquivo": str(f["arquivos"][0]), "volume": f.get("volume"),
                         "inicio": f.get("inicio"), "pulou": f.get("pulou", 0)})
        caps.append(item)
        k = (f["n"], f["extra"])
        if k in na_bib:
            atual = _info_capitulo(na_bib[k])
            # o que veio de volume ganha (ou o que a extensao de marcacao disser): assim da para
            # atualizar um titulo que entrou por capitulos antes de sair o volume
            classe_atual = classe_do_registro(registro.get(na_bib[k].name))
            classe_nova = (f["formato_origem"], f["marcas"])
            p_novo, p_atual = peso(*classe_nova), peso(*classe_atual)
            if p_novo != p_atual:
                rec = "substituir" if p_novo > p_atual else "manter"
                motivo = (f"o novo é {rotulo(*classe_nova)}" if p_novo > p_atual
                          else f"o da biblioteca é {rotulo(*classe_atual)}")
            else:
                rec = "substituir" if (item["paginas"], item["altura"]) > (atual["paginas"], atual["altura"]) else "manter"
                motivo = "mais páginas / maior resolução"
            conflitos.append({"origem": f["origem"], "numero": f["n"], "novo": item, "atual": {**atual, "nome": na_bib[k].name},
                              "recomendado": rec, "motivo": motivo,
                              "novo_rotulo": rotulo(*classe_nova), "atual_rotulo": rotulo(*classe_atual),
                              "novo_melhor": p_novo > p_atual, "atual_melhor": p_atual > p_novo})
    us = unidades_da_serie(pasta_serie, classes, so, detectar="cache")
    fmt = formato_das_unidades(us)
    unidades = []
    opcoes = opcoes_da_previa()
    for u in us:
        cl = classe_da_unidade(u, classes)
        dela = [f for f in fontes if f.get("unidade") == u["id"]]
        ns = [f["n"] for f in dela if f["n"] is not None]
        unidades.append({"id": u["id"], "tipo": u["tipo"], "detectado": u["detectado"], "formato": u["formato"],
                         "marcas": cl["marcas"], "opcao": _opcao_de(u["formato"], cl["marcas"], opcoes),
                         "numero": _numero_da_unidade(u, fontes), "capitulos": len(dela),
                         "de": min(ns) if ns else None, "ate": max(ns) if ns else None})
    antes = (divisao_atual or {}).get("volumes") or {}
    divisao = []
    for v, (a, b, _) in volumes_da_importacao(fontes).items():
        novo = faixa_do_volume(a, b, antes.get(str(v)))
        divisao.append({"volume": v, "novo": novo, "antes": antes.get(str(v)),
                        "igual": [float(x) for x in antes.get(str(v), [])] == [float(x) for x in novo]})
    return {"titulo": titulo, "nome_origem": pasta_serie.name, "sugerido": sugerido,
            "junta_com": junta if titulo == sugerido else ("biblioteca" if destino.is_dir() else None),
            "caminho": str(pasta_serie), "formato": fmt,
            "capitulos": caps, "conflitos": conflitos, "titulo_existe": destino.is_dir(),
            "divisao": divisao, "motivos": motivos, "unidades": unidades, "so": list(so) if so else None,
            "opcoes": opcoes, "campo_faixa": (_ext("campo_faixa") or (lambda: None))(),
            "resumo": resumo_das_unidades(unidades),
            "fora_da_divisao": sorted({f["unidade"] for f in fontes if f["formato_origem"] == "volume"
                                       and not entra_na_divisao(f["marcas"])}, key=ordem_natural),
            "volumes_sem_numero": sem, "volumes_com_erro": ruins,
            "paginas": sum(c["paginas"] for c in caps), "bytes": sum(c["bytes"] for c in caps)}


def _info_zip(cap):
    """Como _info_capitulo, para um capitulo que esta dentro de um volume (.cbz ou pasta)."""
    larg = alt = 0
    tam = 0
    meio = cap["paginas"][len(cap["paginas"]) // 2] if cap["paginas"] else None
    for arq in cap["arquivos"]:
        if Path(arq).is_dir():
            tam += sum((Path(arq) / m).stat().st_size for a, m in cap["paginas"] if a == arq)
            if meio and meio[0] == arq:
                try:
                    with Image.open(Path(arq) / meio[1]) as im:
                        larg, alt = im.size
                except Exception:
                    pass
            continue
        with zipfile.ZipFile(arq) as z:
            infos = {i.filename: i for i in z.infolist()}
            tam += sum(infos[m].file_size for a, m in cap["paginas"] if a == arq and m in infos)
            if meio and meio[0] == arq:
                try:
                    with z.open(meio[1]) as f, Image.open(f) as im:
                        larg, alt = im.size
                except Exception:
                    pass
    primeira = cap.get("mostrar") or (cap["paginas"][0] if cap["paginas"] else None)   # pelo sumario: a pagina do titulo
    return {"caminho": endereco_pagina(*primeira) if primeira else "", "paginas": len(cap["paginas"]),
            "bytes": tam, "largura": larg, "altura": alt}


def _ler_do_zip(arq, membro):
    def ler():
        return ler_pagina(arq, membro), Path(membro).suffix
    return ler


def _ler_arquivo(f):
    return lambda: (f.read_bytes(), f.suffix)


def classe_da_unidade(u, classes=None):
    """Como a coisa entra: formato_origem ('volume' fechado ou 'capitulo' solto) e as marcas de uma
    extensao de marcacao (se houver): as padrao dela, trocadas pelo que voce escolheu na previa."""
    c = (classes or {}).get(u["id"]) or {}
    ext = marcacao()
    marcas = dict(ext.marcas_padrao(u["formato"], u["caminho"].name)) if ext and hasattr(ext, "marcas_padrao") else {}
    if ext and isinstance(c.get("marcas"), dict):
        marcas.update(c["marcas"])
    return {"unidade": u["id"], "formato_origem": u["formato"], "marcas": marcas}


def fontes_da_serie(pasta_serie, sumarios="cache", motivos=None, classes=None, so=None, detectar="cache"):
    """Os capitulos a importar, do mesmo jeito para pastas e para volumes (.cbz ou pasta):
    {'origem', 'n', 'extra', 'destino', 'paginas': [ler()...], 'pasta' ou 'arquivos', 'info',
     'unidade', 'formato_origem', 'marcas'}.
    classes: {id da unidade: {'formato', 'marcas'}} (o que voce escolheu na previa).
    Devolve (fontes, volumes_sem_numero, volumes_com_erro)."""
    pasta_serie = Path(pasta_serie)
    us = unidades_da_serie(pasta_serie, classes, so, detectar)
    fontes = []
    for u in us:
        if not _pasta_de_capitulo(u):
            continue
        c = u["caminho"]
        fontes.append({"origem": c.name, "n": numero(c.name), "extra": eh_extra(c.name),
                       "destino": nome_destino(numero(c.name), eh_extra(c.name), c.name),
                       "pasta": c, "paginas": [_ler_arquivo(f) for f in imagens(c)],
                       "info": (lambda c=c: _info_capitulo(c)), **classe_da_unidade(u, classes)})
    vols = [u for u in us if not _pasta_de_capitulo(u)]
    zcaps, sem, ruins = capitulos_dos_volumes(vols, sumarios, motivos) if vols else ([], [], [])
    repetidos = _repetidos_pasta_e_volume(us, zcaps)
    if repetidos:
        raise ValueError(f"{pasta_serie.name}: capítulo numa pasta e também dentro de um volume ({'; '.join(repetidos[:3])}"
                         f"{'…' if len(repetidos) > 3 else ''}). Deixe só um dos dois na origem.")
    por_id = {u["id"]: u for u in vols}
    fontes += [{"origem": c["origem"], "n": c["n"], "extra": c["extra"], "destino": c["destino"],
                "arquivos": c["arquivos"], "volume": c["volume"], "como": c.get("como"), "inicio": c.get("inicio"),
                "pulou": c.get("pulou", 0),
                "paginas": [_ler_do_zip(a, m) for a, m in c["paginas"]],
                "info": (lambda c=c: _info_zip(c)), **classe_da_unidade(por_id[c["unidade"]], classes)} for c in zcaps]
    if vols and len(fontes) > len(zcaps):
        fontes.sort(key=lambda f: (f["n"] is None, f["n"] or 0, f["extra"]))
    return fontes, sem, ruins


# ---------------------------------------------------------------- importar
TRAVA = threading.Lock()
ESTADO = {"rodando": False}
HISTORICO = "importacoes.json"   # em dados/: para Desfazer


def estado():
    with TRAVA:
        return json.loads(json.dumps(ESTADO))


def _mudar(**kw):
    with TRAVA:
        ESTADO.update(kw)


def _tratar_capitulo(fonte, tmp, cfg, paralelo):
    """Grava as paginas tratadas em 'tmp' (000.jpg, 001.png...) e confere. Devolve (antes, depois, paginas)."""
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    pags = fonte["paginas"]

    def uma(args):
        i, ler = args
        dados, extensao = ler()
        saida, ext, info = tratar_imagem(dados, extensao, cfg["qualidade_jpeg"], cfg["altura_max"])
        (tmp / f"{i:03d}{ext}").write_bytes(saida)
        return info["antes"], info["depois"]

    resultados = list(paralelo.map(uma, enumerate(pags)))
    gravadas = imagens(tmp)
    if len(gravadas) != len(pags):
        raise RuntimeError(f"{fonte['origem']}: {len(pags)} páginas na origem, {len(gravadas)} gravadas")
    ruins = [f.name for f in gravadas if not imagem_ok(f)]
    if ruins:
        raise RuntimeError(f"{fonte['origem']}: páginas com problema depois de gravar: {', '.join(ruins[:3])}")
    return sum(a for a, _ in resultados), sum(d for _, d in resultados), len(pags)


def importar_serie(pasta_serie, biblioteca, decisoes=None, divisao_antiga=None, ids=None,
                   ao_progredir=None, titulo=None, classes=None, so=None):
    """Importa os capitulos de uma serie (pastas de capitulo ou volumes .cbz) para a biblioteca.
    decisoes = {origem do capitulo: 'substituir'|'manter'} para capitulos que ja existem
    (sem decisao = manter). Os ORIGINAIS NUNCA SAO APAGADOS (decisao de 12/11/2026): nada sai da
    origem e o Desfazer so tira da biblioteca o que entrou. Devolve o registro (para Desfazer)."""
    pasta_serie = Path(pasta_serie)
    decisoes = decisoes or {}
    fontes, sem_numero, com_erro = fontes_da_serie(pasta_serie, classes=classes, so=so)
    if not fontes:
        if sem_numero:
            raise ValueError(f"{pasta_serie.name}: os volumes não têm o número do capítulo nas páginas (ainda não dá para separar)")
        raise ValueError(f"{pasta_serie.name}: não achei capítulos para importar")
    titulo = nome_valido(titulo) or nome_limpo(pasta_serie.name)     # nome limpo, ou o que voce escolheu na previa
    destino = Path(biblioteca) / titulo
    criou_titulo = not destino.exists()
    destino.mkdir(parents=True, exist_ok=True)
    serie = ler_serie(destino) or nova_serie(titulo, divisao_antiga, ids)
    if divisao_antiga and not serie.get("divisao"):
        serie["divisao"] = divisao_antiga
    if ids:
        serie["ids"] = {**ids, **serie.get("ids", {})}
    salvar_serie(destino, serie)
    cfg = config()
    stamp = time.strftime("%Y%m%d-%H%M%S")
    reg = {"titulo": titulo, "biblioteca": str(biblioteca), "origem": str(pasta_serie), "quando": time.strftime("%Y-%m-%d %H:%M"),
           "criou_titulo": criou_titulo, "capitulos": [], "erros": [], "mantidos": [], "antes": 0, "depois": 0, "paginas": 0}
    reg["erros"] += com_erro
    with ThreadPoolExecutor(max_workers=4) as paralelo:
        for k, c in enumerate(fontes, 1):
            if PARAR.is_set():
                # parada pedida: o capitulo anterior terminou inteiro; os que faltam nao entram
                reg["parado"] = True
                break
            n = c["n"]
            nome = c["destino"]
            final = destino / nome
            existente = next((x for x in capitulos_na_biblioteca(destino)
                              if chave(x.name) == (n, c["extra"])), None) if n is not None else (final if final.exists() else None)
            if ao_progredir:
                ao_progredir(titulo, k, len(fontes), c["origem"])
            if existente and decisoes.get(c["origem"]) != "substituir":
                reg["mantidos"].append(c["origem"])          # fica o da biblioteca
                continue
            tmp = destino / TMP / nome
            try:
                antes, depois, npags = _tratar_capitulo(c, tmp, cfg, paralelo)
                guardado = None
                if existente:
                    guardado = destino / SUBSTITUIDOS / stamp / existente.name
                    guardado.parent.mkdir(parents=True, exist_ok=True)
                    existente.rename(guardado)
                tmp.rename(final)
            except Exception as e:
                shutil.rmtree(tmp, ignore_errors=True)
                reg["erros"].append(f"{c['origem']}: {e}")
                continue
            reg["antes"] += antes
            reg["depois"] += depois
            reg["paginas"] += npags
            # o original continua na origem: o Desfazer so tira da biblioteca
            volta = c["pasta"] if c.get("pasta") else pasta_serie / nome
            reg["capitulos"].append({"origem": str(volta), "destino": nome, "substituido": str(guardado) if guardado else None,
                                     "copia": True,
                                     "lugar_do_substituido": str(existente.parent) if existente else None,
                                     "veio_de": [a.name for a in c.get("arquivos") or []],
                                     "registro_anterior": (serie.get("capitulos") or {}).get(existente.name) if existente else None})
            if existente:
                (serie.get("capitulos") or {}).pop(existente.name, None)
            info = {"nome_original": c["origem"],     # o nome da pasta de origem nao e guardado
                    "importado_em": time.strftime("%Y-%m-%d %H:%M"), "paginas": npags,
                    # volume fechado ou capitulo solto (e as marcas da extensao de marcacao, se houver)
                    "formato_origem": c["formato_origem"], **(c.get("marcas") or {})}
            if c.get("arquivos"):
                info["arquivo"] = [a.name for a in c["arquivos"]]
                if c.get("volume"):
                    info["volume_origem"] = c["volume"]     # de qual volume veio (sugestao de divisao, item 4)
            serie.setdefault("capitulos", {})[nome] = info
            salvar_serie(destino, serie)
    # volumes que vieram fechados: divisao 'Volume importado' (confianca maxima) no serie.json
    vols = volumes_da_importacao(fontes)
    if vols:
        reg["divisao_anterior"] = copy.deepcopy(serie.get("divisao"))
        div = serie.setdefault("divisao", {})
        div.setdefault("fonte", VOLUME_IMPORTADO)
        div.setdefault("volumes", {})
        div.setdefault("origem_volumes", {})
        for v, (a, b, arquivo) in vols.items():
            div["volumes"][str(v)] = faixa_do_volume(a, b, div["volumes"].get(str(v)))
            div["origem_volumes"][str(v)] = VOLUME_IMPORTADO
        div["volumes"] = dict(sorted(div["volumes"].items(), key=lambda kv: int(kv[0])))
        reg["volumes_divisao"] = sorted(vols)
        salvar_serie(destino, serie)
    reg["originais_mantidos"] = True                 # nada saiu da origem
    shutil.rmtree(destino / TMP, ignore_errors=True)
    return reg


# ---------------------------------------------------------------- corrigir depois (item A)
def ler_faixas(texto):
    """'1-175, 180' -> [(1, 175), (180, 180)]; 'todos' -> tudo; 'nenhum' ou vazio -> nada."""
    texto = str(texto or "").strip().lower()
    if texto in ("todos", "tudo", "*"):
        return [(float("-inf"), float("inf"))]
    if texto in ("", "nenhum", "nada"):
        return []
    saida = []
    texto = re.sub(r"\s*[-–]\s*", "-", texto)
    for parte in re.split(r"[,;\s]+", texto):
        parte = parte.strip()
        if not parte:
            continue
        m = re.fullmatch(r"(\d+(?:\.\d+)?)(?:-(\d+(?:\.\d+)?))?", parte)
        if not m:
            raise ValueError(f"não entendi \"{parte}\" (use algo como 1-175, 180)")
        a = float(m.group(1))
        b = float(m.group(2)) if m.group(2) else a
        saida.append((min(a, b), max(a, b)))
    return saida


def na_faixa(n, faixas):
    return n is not None and any(a <= n <= b for a, b in faixas)


def _texto_faixas(ns, todos):
    """Os capitulos 'ns' como faixas na ordem da biblioteca ('todos'): '1-175, 180'."""
    marcados, saida, run = set(ns), [], []
    f = lambda n: str(int(n)) if n == int(n) else str(n)   # noqa: E731
    for n in sorted(set(todos)) + [None]:
        if n is not None and n in marcados:
            run.append(n)
            continue
        if run:
            saida.append(f(run[0]) if len(run) == 1 else f"{f(run[0])}-{f(run[-1])}")
            run = []
    return ", ".join(saida)


def resumo_formato(registro, capitulos):
    """Para o selo do titulo: quantos capitulos importados vieram de um volume fechado e quantos soltos.
    capitulos: [(nome da pasta, numero)]."""
    importados = [nome for nome, _ in capitulos if nome in (registro or {})]
    de_volume = sum(1 for nome in importados if formato_do_registro(registro.get(nome)) == "volume")
    return {"de_volume": de_volume, "soltos": len(importados) - de_volume}


def guardar_historico(registros):
    h = ler_json(DADOS / HISTORICO) or {"importacoes": []}
    h["importacoes"].append({"quando": time.strftime("%Y-%m-%d %H:%M"), "series": registros})
    h["importacoes"] = h["importacoes"][-30:]
    gravar_json(DADOS / HISTORICO, h)


def ultima_importacao():
    h = ler_json(DADOS / HISTORICO).get("importacoes") or []
    return h[-1] if h else None


def desfazer_ultima():
    """Tira da biblioteca o que a ultima importacao trouxe (os originais nunca sairam da origem) e
    traz de volta o que tinha sido substituido."""
    h = ler_json(DADOS / HISTORICO) or {"importacoes": []}
    if not h.get("importacoes"):
        raise ValueError("nenhuma importação para desfazer")
    ultima = h["importacoes"].pop()
    for reg in ultima["series"]:
        destino = Path(reg["biblioteca"]) / reg["titulo"]
        serie = ler_serie(destino)
        for c in reversed(reg["capitulos"]):
            atual = destino / c["destino"]
            volta = Path(c["origem"])
            if c.get("copia") and atual.is_dir():
                shutil.rmtree(atual)          # o original nao saiu da origem: so tira da biblioteca
            elif atual.is_dir():
                volta.parent.mkdir(parents=True, exist_ok=True)
                if volta.exists():
                    for f in atual.iterdir():
                        shutil.move(str(f), str(volta / f.name))
                    atual.rmdir()
                else:
                    shutil.move(str(atual), str(volta))
            (serie.get("capitulos") or {}).pop(c["destino"], None)
            if c.get("substituido") and Path(c["substituido"]).is_dir():
                antigo = Path(c["substituido"])
                lugar = Path(c.get("lugar_do_substituido") or destino)
                lugar.mkdir(parents=True, exist_ok=True)
                shutil.move(str(antigo), str(lugar / antigo.name))
                if c.get("registro_anterior"):
                    serie.setdefault("capitulos", {})[antigo.name] = c["registro_anterior"]
        if "divisao_anterior" in reg and serie:
            if reg["divisao_anterior"]:
                serie["divisao"] = reg["divisao_anterior"]
            else:
                serie.pop("divisao", None)
        if destino.is_dir():
            if serie:
                salvar_serie(destino, serie)
            sub = destino / SUBSTITUIDOS
            if sub.is_dir():
                for d in sorted(sub.iterdir(), reverse=True):
                    try:
                        d.rmdir()
                    except OSError:
                        pass
                try:
                    sub.rmdir()
                except OSError:
                    pass
            restos = [x for x in destino.iterdir() if x.name != SERIE_JSON]
            if reg.get("criou_titulo") and not restos:
                shutil.rmtree(destino)
    gravar_json(DADOS / HISTORICO, h)
    return ultima


PARAR = threading.Event()        # botao 'Parar importacao'


def parar():
    """Pede para parar: termina o capitulo que esta sendo gravado e para (nada fica pela metade)."""
    if estado().get("rodando"):
        PARAR.set()
        _mudar(parando=True)


def importar(itens, biblioteca, divisao_de=None, ids_de=None):
    """Roda a importacao das series escolhidas (em segundo plano, pelo painel).
    itens = [{"caminho": ..., "decisoes": {...}}]."""
    PARAR.clear()
    _mudar(rodando=True, inicio=time.strftime("%Y-%m-%d %H:%M"), total=len(itens), feitos=0, parando=False, parado=False,
           titulo=None, capitulo=None, cap_atual=0, cap_total=0, resultado=None, erro=None)
    registros = []
    try:
        for i, it in enumerate(itens):
            if PARAR.is_set():
                _mudar(parado=True)
                break
            pasta = Path(it["caminho"])
            titulo = nome_valido(it.get("titulo")) or nome_limpo(pasta.name)
            _mudar(feitos=i, titulo=titulo)

            def prog(titulo, k, total, nome):
                _mudar(titulo=titulo, cap_atual=k, cap_total=total, capitulo=nome)

            try:
                reg = importar_serie(pasta, biblioteca, it.get("decisoes"),
                                     divisao_de(titulo) if divisao_de else None,
                                     ids_de(titulo) if ids_de else None,
                                     ao_progredir=prog, titulo=titulo, classes=it.get("classes"), so=it.get("so"))
            except Exception as e:
                reg = {"titulo": titulo, "biblioteca": str(biblioteca), "origem": str(pasta), "capitulos": [],
                       "erros": [str(e)], "mantidos": [], "antes": 0, "depois": 0, "paginas": 0, "criou_titulo": False}
            registros.append(reg)
            if reg.get("parado"):
                _mudar(parado=True)
                break
        if any(r["capitulos"] for r in registros):
            guardar_historico(registros)
        _mudar(feitos=len(itens), resultado=registros)
    except Exception as e:
        _mudar(erro=str(e), resultado=registros)
    finally:
        PARAR.clear()
        _mudar(rodando=False, parando=False, fim=time.strftime("%Y-%m-%d %H:%M"))
    return registros


def importar_em_segundo_plano(*args, **kw):
    if estado().get("rodando"):
        raise ValueError("já tem uma importação rodando")
    _mudar(rodando=True)
    threading.Thread(target=importar, args=args, kwargs=kw, daemon=True).start()
