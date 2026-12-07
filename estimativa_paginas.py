"""Estimativa da divisao por paginas (opcional, so quando voce pede no painel).

1. Pergunta as paginas de cada volume a uma fonte com a capacidade 'paginas' (extensao: fontes.py),
   com o nome japones da serie (vem do MangaDex, se ligado).
2. Aplica a sua regra: vai somando os capitulos enquanto a soma nao passa das
   paginas do volume. Capitulos "x.5" (extras) ficam junto do capitulo x.
   Se o titulo ja tem volumes no mapa, estima so dali para frente.

Devolve uma sugestao no mesmo formato das outras fontes, para voce aprovar
(ou ignorar e dividir manualmente). Sem fonte de paginas ligada, so devolve o aviso.

Teste manual: python estimativa_paginas.py "Nome da pasta"
"""
import json
import sys

import fontes
from buscar_divisao import mangadex


def ajustar_fora_do_padrao(pags, limite=1.3, janela=3):
    """Volume com muito mais paginas que os vizinhos (ex.: Heavy Knight 6 = 253 contra ~167)
    provavelmente tem o numero errado ou e edicao especial: troca pela mediana dos vizinhos.
    Devolve (paginas_corrigidas, {vol: paginas_originais})."""
    lista = sorted(pags)
    ajustes, saida = {}, []
    for k, (v, p) in enumerate(lista):
        viz = sorted(q for j, (_, q) in enumerate(lista) if j != k and abs(j - k) <= janela)
        if len(viz) >= 2:
            med = viz[len(viz) // 2]
            if p > limite * med:
                ajustes[v] = p
                p = med
        saida.append([v, p])
    return saida, ajustes


PADRAO = 0.90          # proporcao tipica capitulos soltos / volume (observado: 0.86-0.97)
AVISO_ALTO, AVISO_BAIXO = 0.95, 0.80   # fora disso o volume fica marcado para conferir
def origens_oficiais():
    """Origens de divisao que contam como oficiais: as fontes oficiais (fontes.py), o volume que veio
    fechado e o que voce conferiu no sumario."""
    return fontes.oficiais() + ("Volume importado", "Conferida por você")


def blocos_de(capitulos, depois_de=-1):
    """Junta os extras (x.5) ao capitulo inteiro anterior: [[primeiro, ultimo, paginas], ...]."""
    blocos = []
    for c in capitulos:
        if c["n"] is None or c["n"] <= depois_de:
            continue
        if blocos and int(c["n"]) == int(blocos[-1][0]):   # x.5 e 'x - Extra' vao junto do x
            blocos[-1][1] = c["n"]
            blocos[-1][2] += c["paginas"]
        else:
            blocos.append([c["n"], c["n"], c["paginas"]])
    return blocos


def aprender_proporcao(capitulos, referencia, paginas):
    """Quanto os SEUS capitulos ocupam do volume publicado, neste titulo.
    Usa os volumes do mapa que voce tem completos: primeiro os de site oficial;
    se nao houver ao menos 2, todos. Devolve (proporcao, explicacao)."""
    vols = sorted(((int(v), float(a), float(b)) for v, (a, b) in (referencia or {}).get("volumes", {}).items()), key=lambda x: x[1])
    origens = (referencia or {}).get("origem_volumes", {})
    pg = dict(paginas)
    medidas = []
    for i, (v, a, b) in enumerate(vols):
        if v not in pg:
            continue
        prox = vols[i + 1][1] if i + 1 < len(vols) else int(b) + 1
        dentro = [c for c in capitulos if c["n"] is not None and a <= c["n"] < prox]
        tem = {int(c["n"]) for c in dentro}
        if dentro and all(k in tem for k in range(int(a), int(b) + 1)):
            r = sum(c["paginas"] for c in dentro) / pg[v]
            if 0.5 < r <= 1.05:
                medidas.append((sum(c["paginas"] for c in dentro), pg[v], str(origens.get(str(v), "")).startswith(origens_oficiais())))
    oficiais = [(s, t) for s, t, of in medidas if of]
    # poucos volumes confirmados medem mal: com menos de 4, junta com os outros do mapa
    usar, de_onde = (oficiais, "volumes de site oficial") if len(oficiais) >= 4 else ([(s, t) for s, t, _ in medidas], "volumes do mapa")
    if len(usar) < 2:
        return PADRAO, f"padrão de {int(PADRAO * 100)}% (o título não tem volumes para medir)"
    # proporcao total (soma/soma): numa serie completa a conta fecha no ultimo capitulo
    r = sum(s for s, _ in usar) / sum(t for _, t in usar)
    r = min(1.0, max(0.75, r))
    return r, f"{round(r * 100)}%, medido em {len(usar)} {de_onde}"


def fixos_oficiais(referencia):
    """Volumes do mapa com divisao de site oficial: ficam como estao mesmo no 'refazer do zero'."""
    origens = (referencia or {}).get("origem_volumes", {})
    return {int(v): (float(a), float(b)) for v, (a, b) in (referencia or {}).get("volumes", {}).items()
            if str(origens.get(v, "")).startswith(origens_oficiais())}


def dividir(blocos, pags, inicio_vol, proporcao, fixos=None, completa=False):
    """Corta cada volume onde a soma ACUMULADA dos capitulos fica mais perto de
    proporcao x paginas acumuladas dos volumes (o erro nao se acumula), sem nunca
    passar de 100% de um volume. 'fixos' = {vol: (a, b)} confirmados por site: ficam
    como estao, e a conta recomeca depois deles."""
    fixos = fixos or {}
    novos, ocupacao, i = {}, {}, 0
    feito, alvo = 0, 0.0
    for vol, total in pags:
        if vol < inicio_vol or i >= len(blocos):
            continue
        if vol in fixos:
            a, b = fixos[vol]
            dentro = [k for k in range(len(blocos)) if a <= blocos[k][0] <= b]
            if dentro:
                soma = sum(blocos[k][2] for k in dentro)
                novos[str(vol)] = [blocos[dentro[0]][0], blocos[dentro[-1]][1]]
                ocupacao[str(vol)] = round(soma / total, 2)
                i = dentro[-1] + 1
            feito = alvo = 0.0  # recomeca a conta depois do volume confirmado
            continue
        # nao invade o proximo volume confirmado
        limite = min((fixos[v][0] for v in fixos if v > vol), default=None)
        alvo += proporcao * total
        ini, soma = i, 0
        melhor = None
        while i < len(blocos) and soma + blocos[i][2] <= total and (limite is None or blocos[i][0] < limite):
            soma += blocos[i][2]
            i += 1
            dist = abs(feito + soma - alvo)
            if melhor is None or dist <= melhor[0]:
                melhor = (dist, i, soma)
            elif feito + soma > alvo:
                break
        if melhor is None:  # um capitulo sozinho maior que o volume
            melhor = (0, ini + 1, blocos[ini][2])
        i, soma = melhor[1], melhor[2]
        feito += soma
        novos[str(vol)] = [blocos[ini][0], blocos[i - 1][1]]
        ocupacao[str(vol)] = round(soma / total, 2)
    # serie completa: o que sobrou depois do ultimo volume entra nele, se couber (ate 100%)
    if completa and novos and i < len(blocos):
        vol, total = pags[-1]
        if str(vol) in novos and int(vol) not in fixos:
            soma = ocupacao[str(vol)] * total + sum(b[2] for b in blocos[i:])
            if soma <= total:
                novos[str(vol)][1] = blocos[-1][1]
                ocupacao[str(vol)] = round(soma / total, 2)
                i = len(blocos)
    return novos, ocupacao, i


def dividir_enchendo(blocos, pags, inicio_vol):
    """Regra antiga: enche cada volume ate 100% (so para serie completa que nao fecha de outro jeito)."""
    novos, ocupacao, i = {}, {}, 0
    for vol, total in pags:
        if vol < inicio_vol or i >= len(blocos):
            continue
        ini, soma = i, 0
        while i < len(blocos) and soma + blocos[i][2] <= total:
            soma += blocos[i][2]
            i += 1
        if i == ini:
            soma, i = blocos[i][2], i + 1
        novos[str(vol)] = [blocos[ini][0], blocos[i - 1][1]]
        ocupacao[str(vol)] = round(soma / total, 2)
    return novos, ocupacao, i


def estimar(titulo, capitulos, volumes_atuais, referencia=None):
    """capitulos: [{'n', 'paginas'}] em ordem; volumes_atuais: {'7': [a, b]} a manter
    (a estimativa continua depois deles); referencia: o titulo no mapa (volumes +
    origem_volumes), usado para aprender a proporcao."""
    res = {"fonte": "Estimativa por páginas", "volumes": {}}
    provedores = fontes.com("paginas")
    if not provedores:
        res["aviso"] = "nenhuma fonte de páginas por volume ligada (Configurações › Fontes da internet)"
        return res
    md = mangadex(titulo) if fontes.ligada("mangadex") else {}
    from capas import nomes_japoneses
    nomes = md.get("nomes_ja") or nomes_japoneses(titulo)
    achou = {}
    for prov in provedores:
        try:
            achou = prov.paginas(titulo, nomes) or {}
        except Exception:
            achou = {}
        if achou.get("paginas_volumes"):
            break
    nome_fonte = "fonte de páginas"            # o nome da extensao nao aparece
    pags, ajustes = ajustar_fora_do_padrao([tuple(x) for x in achou.get("paginas_volumes") or []])
    res.update({"pagina": "páginas por volume de outra fonte", "paginas_volumes": pags,
                "paginas_ajustadas": {str(v): p for v, p in ajustes.items()}})
    if not pags:
        res["aviso"] = "a fonte de páginas não achou a série ou as páginas dos volumes"
        return res
    # Comeca depois do ultimo volume que ja esta no mapa
    inicio_vol, depois_de = 1, -1
    if volumes_atuais:
        ult = max(volumes_atuais, key=lambda v: int(v))
        inicio_vol, depois_de = int(ult) + 1, float(volumes_atuais[ult][1])
    blocos = blocos_de(capitulos, depois_de)
    if not blocos:
        res["aviso"] = "nao ha capitulos depois do ultimo volume do mapa"
        return res
    proporcao, explicacao = aprender_proporcao(capitulos, referencia or {"volumes": volumes_atuais}, pags)
    fixos = {v: f for v, f in fixos_oficiais(referencia).items() if v >= inicio_vol}
    completa = (md.get("situacao") == "completed")
    novos, ocupacao, i = dividir(blocos, pags, inicio_vol, proporcao, fixos, completa)
    if completa and i < len(blocos) and not fixos:
        # serie acabou e a proporcao deixou capitulo sobrando: tenta encher ate 100%,
        # que fecha exatamente no ultimo capitulo
        n2, o2, i2 = dividir_enchendo(blocos, pags, inicio_vol)
        if i2 == len(blocos) and len(n2) == len([v for v, _ in pags if v >= inicio_vol]):
            novos, ocupacao, i = n2, o2, i2
            explicacao += "; série completa: ajustada para fechar no último capítulo"
    for v in fixos:  # confirmados nao contam como estimados
        ocupacao.pop(str(v), None)
    res["volumes"] = {**{k: list(v) for k, v in (volumes_atuais or {}).items()}, **novos}
    res["estimados"] = [v for v in novos if int(v) not in fixos]
    res["ocupacao"] = ocupacao
    res["proporcao"] = round(proporcao, 3)
    res["pagina"] = f"{res['pagina']} · proporção usada: {explicacao}"
    conferir = [v for v, o in ocupacao.items() if o > AVISO_ALTO or o < AVISO_BAIXO]
    ult = list(novos)[-1] if novos else None
    if conferir:
        res["conferir"] = conferir
    # volume oficial (fixo) nao tem ocupacao estimada: nao gera esse aviso
    if ult in ocupacao and ocupacao[ult] < 0.75:
        res["aviso"] = f"o vol. {ult} ficou so com {int(ocupacao[ult] * 100)}% das paginas: provavelmente ainda faltam capitulos dele"
    if i < len(blocos):
        res["sobrando"] = f"caps. {blocos[i][0]:g} em diante passam do ultimo volume lancado"
    if not novos:  # nada novo: so o aviso, sem botao "Usar esta"
        res["volumes"] = {}
        extra = res.pop("sobrando", None)
        res["aviso"] = (f"Nada novo para estimar: o mapa já vai até o vol. {inicio_vol - 1} e a fonte ({nome_fonte}) ainda não tem o "
                        f"vol. {inicio_vol}{' (' + extra + ')' if extra else ''}. Para recalcular todos os volumes, use "
                        f"⋯ Mais ações › Refazer estimativa do zero." if volumes_atuais else
                        "Nada para estimar: " + (extra or "não há capítulos"))
    if not volumes_atuais and novos:
        res["fonte"] = "Estimativa por páginas"
    return res


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    import painel_mangas as p
    t = sys.argv[1]
    caps = p.capitulos_da_pasta(p.dir_titulo(t))
    atual = p.ler_mapa().get(t, {}).get("volumes", {})
    print(json.dumps(estimar(t, caps, atual if "--do-zero" not in sys.argv else {}), ensure_ascii=False, indent=1))
