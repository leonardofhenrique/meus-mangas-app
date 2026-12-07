"""Organizar em volumes (0.8): leva os capitulos soltos de um titulo da biblioteca para as pastas
'Titulo - Volume XX', seguindo a divisao do serie.json.

Regras (docs/DECISOES.md, secao 7):
  - estrutura: Titulo / Titulo - Volume 01 / Chapter 001 / 000.jpg; capitulos sem volume ficam soltos;
  - paginas numeradas sem recomecar a cada capitulo (o cap. 2 continua de onde o cap. 1 parou);
  - capa (000.jpg) no 1o capitulo do volume: volume que veio de .cbz ja tem; volume montado com
    capitulos avulsos (de um site de capitulos) recebe a capa oficial (EUA, senao japonesa), se houver;
  - volume incompleto (falta capitulo, marcado 'faltam capitulos', parece incompleto) so entra se
    voce confirmar (segunda tela);
  - divisao mudou depois: capitulo que esta na pasta de outro volume volta para o lugar certo.
Tudo e renomear dentro da mesma pasta do titulo (instantaneo; nada e copiado, nada se perde).
"""
import shutil
import time
from pathlib import Path

import importacao as imp


def nome_pasta(titulo, volume):
    return f"{titulo} - Volume {int(volume):02d}"


def capitulos(tdir):
    """Capitulos do titulo: soltos e dentro de pastas de volume. [{'nome', 'n', 'caminho', 'pasta_volume'}]."""
    caps = []
    for item in sorted(Path(tdir).iterdir(), key=lambda f: imp.ordem_natural(f.name)):
        if not item.is_dir() or item.name.startswith("."):
            continue
        if imp.eh_pasta_volume(item.name):
            caps += [{"nome": c.name, "n": imp.numero(c.name), "caminho": c, "pasta_volume": item.name}
                     for c in sorted(item.iterdir(), key=lambda f: imp.ordem_natural(f.name)) if c.is_dir()]
        else:
            caps.append({"nome": item.name, "n": imp.numero(item.name), "caminho": item, "pasta_volume": None})
    return caps


def planejar(tdir, titulo, divisao, capa_de=None):
    """O que 'Organizar em volumes' vai fazer. capa_de(volume) -> Path da capa oficial ou None.
    Devolve {'volumes': [...], 'soltos': [...], 'fora_do_lugar': [...]}."""
    tdir = Path(tdir)
    divisao = divisao or {}
    ignorar = set(divisao.get("ignorar") or [])
    marcados = {str(v) for v in divisao.get("volumes_incompletos") or []}
    registro = imp.ler_serie(tdir).get("capitulos") or {}
    caps = [c for c in capitulos(tdir) if c["n"] is not None and c["nome"] not in ignorar]
    vols = sorted(((int(v), float(a), float(b)) for v, (a, b) in (divisao.get("volumes") or {}).items()), key=lambda x: x[1])
    saida, usados = [], set()
    for i, (v, a, b) in enumerate(vols):
        prox = vols[i + 1][1] if i + 1 < len(vols) else int(b) + 1
        dentro = sorted((c for c in caps if a <= c["n"] < prox), key=lambda c: (c["n"], c["nome"]))
        usados.update(c["nome"] for c in dentro)
        tem = {int(c["n"]) for c in dentro}
        faltando = [k for k in range(int(a), int(b) + 1) if k not in tem]
        pasta = nome_pasta(titulo, v)
        paginas = sum(len(imp.imagens(c["caminho"])) for c in dentro)
        # capa: a do proprio volume, se algum capitulo veio de volume fechado (.cbz ou pasta; o
        # capitulo .cbz que voce marcou como 'capitulo solto' nao conta)
        do_volume = any(imp.classe_do_registro(registro.get(c["nome"]))[0] == "volume"
                        and (registro.get(c["nome"]) or {}).get("arquivo") for c in dentro)
        capa = capa_de(v) if capa_de and not do_volume else None
        saida.append({
            "volume": v, "de": a, "ate": b, "pasta": pasta,
            "capitulos": [c["nome"] for c in dentro], "paginas": paginas,
            "faltando": faltando, "marcado_incompleto": str(v) in marcados,
            "organizado": bool(dentro) and all(c["pasta_volume"] == pasta for c in dentro),
            "capa": "do volume" if do_volume else ("capa oficial" if capa else "sem capa"),
            "capa_arquivo": str(capa) if capa else None,
        })
    # ultimo volume bem menor que a media dos anteriores: parece incompleto (a mesma regra do painel)
    com = [x for x in saida if x["capitulos"]]
    if len(com) >= 3 and not com[-1]["marcado_incompleto"] and not com[-1]["faltando"]:
        ant = [x["paginas"] for x in com[-4:-1] if not x["faltando"]]
        if ant and com[-1]["paginas"] < 0.75 * (sum(ant) / len(ant)):
            com[-1]["parece_incompleto"] = True
    for x in saida:
        motivos = []
        if x["faltando"]:
            motivos.append("faltam os caps. " + ", ".join(str(k) for k in x["faltando"][:6]) + ("…" if len(x["faltando"]) > 6 else ""))
        if x["marcado_incompleto"]:
            motivos.append('marcado "faltam capítulos"')
        if x.get("parece_incompleto"):
            motivos.append("parece incompleto (bem menor que os anteriores)")
        x["motivos"] = motivos
        x["completo"] = bool(x["capitulos"]) and not motivos
    lugar = {n: x["pasta"] for x in saida for n in x["capitulos"]}
    fora = [c["nome"] for c in caps if c["pasta_volume"] and lugar.get(c["nome"]) != c["pasta_volume"]]
    return {"volumes": saida, "soltos": [c["nome"] for c in caps if c["nome"] not in usados], "fora_do_lugar": fora}


def _renumerar(capitulos_do_volume, capa=None):
    """Paginas 000, 001... sem recomecar a cada capitulo; capa (se houver) vira a 000 do 1o capitulo."""
    listas = [list(imp.imagens(c)) for c in capitulos_do_volume]
    total = sum(len(l) for l in listas) + (1 if capa else 0)
    largura = max(3, len(str(max(0, total - 1))))
    k = 0
    for i, (cap, fs) in enumerate(zip(capitulos_do_volume, listas)):
        temporarios = []
        if i == 0 and capa:
            t = cap / f"~org-capa{Path(capa).suffix.lower()}"
            shutil.copy2(capa, t)
            temporarios.append(t)
        for j, f in enumerate(fs):        # duas etapas: nome temporario e depois o final (sem colisao)
            t = cap / f"~org-{j:05d}{f.suffix.lower()}"
            f.rename(t)
            temporarios.append(t)
        for t in temporarios:
            t.rename(cap / f"{k:0{largura}d}{t.suffix}")
            k += 1


def organizar(tdir, titulo, plano, incluir_incompletos=False):
    """Faz o que o plano diz. Devolve {'volumes': [numeros], 'capitulos': n, 'capas': [volumes com capa oficial]}."""
    tdir = Path(tdir)
    serie = imp.ler_serie(tdir)
    org = serie.setdefault("organizacao", {})
    inseridas = org.setdefault("capas_inseridas", {})        # {volume: [capitulo, arquivo]}
    escolhidos = [x for x in plano["volumes"] if x["capitulos"] and (x["completo"] or incluir_incompletos)]
    alvo = {n: x["pasta"] for x in escolhidos for n in x["capitulos"]}
    pastas_alvo = {x["pasta"] for x in escolhidos}
    caps = {c["nome"]: c for c in capitulos(tdir)}
    # 1) tira as capas que o app pos antes nos volumes que vao ser refeitos
    for v in [v for v in inseridas if nome_pasta(titulo, v) in pastas_alvo or inseridas[v][0] in alvo]:
        cap, arquivo = inseridas.pop(v)
        if cap in caps and (caps[cap]["caminho"] / arquivo).is_file():
            (caps[cap]["caminho"] / arquivo).unlink()
    # 2) capitulo na pasta errada (divisao mudou) ou numa pasta que vai ser refeita: volta para a raiz
    for c in caps.values():
        pv = c["pasta_volume"]
        if pv and (alvo.get(c["nome"], pv) != pv or (pv in pastas_alvo and c["nome"] not in alvo)):
            novo = tdir / c["nome"]
            c["caminho"].rename(novo)
            c["caminho"], c["pasta_volume"] = novo, None
    # 3) cada volume: pasta, capitulos dentro, paginas renumeradas, capa oficial se precisar
    feitos, com_capa, n_caps = [], [], 0
    registro = serie.setdefault("capitulos", {})
    for x in escolhidos:
        pasta = tdir / x["pasta"]
        pasta.mkdir(exist_ok=True)
        dentro = []
        for nome in x["capitulos"]:
            c = caps[nome]
            if c["caminho"].parent != pasta:
                novo = pasta / nome
                c["caminho"].rename(novo)
                c["caminho"], c["pasta_volume"] = novo, x["pasta"]
            dentro.append(c["caminho"])
        capa = Path(x["capa_arquivo"]) if x.get("capa_arquivo") and Path(x["capa_arquivo"]).is_file() else None
        _renumerar(dentro, capa)
        if capa:
            primeira = imp.imagens(dentro[0])[0]
            inseridas[str(x["volume"])] = [dentro[0].name, primeira.name]
            com_capa.append(x["volume"])
        for c in dentro:                  # o numero de paginas pode ter mudado (capa)
            if c.name in registro:
                registro[c.name]["paginas"] = len(imp.imagens(c))
        feitos.append(x["volume"])
        n_caps += len(dentro)
    # 4) pastas de volume que ficaram vazias saem
    for d in tdir.iterdir():
        if d.is_dir() and imp.eh_pasta_volume(d.name) and not any(d.iterdir()):
            d.rmdir()
    org["em"] = time.strftime("%Y-%m-%d %H:%M")
    org["volumes"] = sorted(set(org.get("volumes", [])) | set(feitos))
    imp.salvar_serie(tdir, serie)
    return {"volumes": feitos, "capitulos": n_caps, "capas": com_capa}
