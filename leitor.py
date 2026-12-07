"""Leitor (0.9): achar o aparelho com KOReader (leitor de livros ou celular) ligado pelo cabo ou pelo
Wi-Fi, a pasta de mangas dele e o que ja esta la.

O aparelho e reconhecido pela pasta do KOReader. Pelo Wi-Fi, o app entra pelo Servidor SSH do KOReader
(porta 2222, so com a chave de dados/leitor_ssh); a pasta onde fica o KOReader e procurada no aparelho
na primeira vez e guardada (config.json > leitor > wifi > raiz). Ligado pelo cabo ele aparece de um
destes jeitos:
  - DISPOSITIVO (MTP), sem letra de unidade: o Python nao enxerga MTP; quem le e o Shell do Windows
    (leitor_windows.ps1);
  - UNIDADE com letra: pasta comum.
A pasta de mangas (ex.: documents/Mangas) e escolhida na primeira vez e fica em config.json > leitor.
O app NUNCA apaga nada no leitor.
"""
import ctypes
import json
import os
import re
import shutil
import string
import subprocess
from pathlib import Path

from caminhos import AQUI

SCRIPT = AQUI / "leitor_windows.ps1"
SSH_EXE = next((p for p in (Path(r"C:\Windows\System32\OpenSSH\ssh.exe"),) if p.exists()), Path("ssh"))
SFTP_EXE = SSH_EXE.with_name("sftp.exe") if SSH_EXE.parent.name else Path("sftp")
# onde o KOReader costuma ficar na memoria do aparelho (a pasta 'koreader' na raiz ou numa destas)
PASTAS_KOREADER = ("koreader", ".adds/koreader", "applications/koreader")
SUGESTOES = ("documents/Mangas", "documents/Manga", "documents/mangas", "Mangas", "Manga", "documents")
RE_VOLUME = re.compile(r"^(?P<t>.*?)\s*(?:-\s*)?(?:volume|vol\.?|v)\s*0*(?P<v>\d{1,3})\b", re.I)


# ---------------------------------------------------------------- acesso ao leitor
def _ps(acao, caminho="", rodar=None, arquivo=""):
    """Roda o leitor_windows.ps1 (Leitor como dispositivo MTP). rodar: troca nos testes."""
    if rodar:
        return rodar(acao, caminho) if not arquivo else rodar(acao, caminho, arquivo)
    r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT),
                        "-Acao", acao, "-Caminho", caminho, "-Arquivo", arquivo], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=300, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    linha = next((l for l in r.stdout.splitlines() if l.startswith("{")), "")
    return json.loads(linha, strict=False) if linha else {"erro": (r.stderr or "sem resposta").strip()[:300]}


def _rotulo(letra):
    buf = ctypes.create_unicode_buffer(261)
    try:
        ok = ctypes.windll.kernel32.GetVolumeInformationW(f"{letra}:\\", buf, 261, None, None, None, None, 0)
    except Exception:
        return ""
    return buf.value if ok else ""


def _removiveis():
    """Letras das unidades removiveis (o leitor com letra aparece assim). Sem a janela 'nao ha disco
    na unidade' do Windows ao olhar um leitor de cartao vazio."""
    try:
        k = ctypes.windll.kernel32
        k.SetErrorMode(0x0001 | 0x8000)            # SEM_FAILCRITICALERRORS | SEM_NOOPENFILEERRORBOX
        mascara = k.GetLogicalDrives()
        return [l for i, l in enumerate(string.ascii_uppercase)
                if mascara >> i & 1 and k.GetDriveTypeW(f"{l}:\\") == 2]
    except Exception:
        return []


def unidade_leitor(letras=None):
    """Aparelho com letra de unidade: unidade removivel com a pasta do KOReader."""
    for letra in letras if letras is not None else _removiveis():
        raiz = Path(f"{letra}:/") if len(str(letra)) == 1 else Path(letra)
        try:
            if any((raiz / p).is_dir() for p in PASTAS_KOREADER):
                return raiz
        except OSError:
            continue
    return None


# ---------------------------------------------------------------- Wi-Fi (SSH do KOReader)
def _aspas(s):
    """Texto entre aspas simples para o shell do leitor (nomes com espaco, acento, apostrofo)."""
    return "'" + str(s).replace("'", "'\\''") + "'"


def _ssh(k, comando, timeout=120):
    """Roda um comando no leitor pelo SSH. Devolve (codigo, saida, erro). k['_ssh']: troca nos testes."""
    if k.get("_ssh"):
        return k["_ssh"](comando)
    args = [str(SSH_EXE), "-i", str(k["chave"]), "-p", str(k["porta"]), "-o", "BatchMode=yes",
            "-o", f"ConnectTimeout={k.get('espera', 5)}", "-o", "StrictHostKeyChecking=accept-new",
            "-o", f"UserKnownHostsFile={k['known_hosts']}", "-o", "LogLevel=ERROR", f"root@{k['host']}", comando]
    try:
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        return 124, "", "o leitor demorou demais para responder"
    return r.returncode, r.stdout, r.stderr


def _sftp(k, comandos, timeout):
    """Roda comandos do sftp (modo lote) no leitor. Devolve (codigo, erro). k['_sftp']: troca nos testes."""
    if k.get("_sftp"):
        return k["_sftp"](comandos)
    args = [str(SFTP_EXE), "-i", str(k["chave"]), "-P", str(k["porta"]), "-o", "BatchMode=yes",
            "-o", f"ConnectTimeout={k.get('espera', 5)}", "-o", "StrictHostKeyChecking=accept-new",
            "-o", f"UserKnownHostsFile={k['known_hosts']}", "-o", "LogLevel=ERROR", "-b", "-", f"root@{k['host']}"]
    try:
        r = subprocess.run(args, input="\n".join(comandos) + "\n", capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        return 124, "o envio pelo Wi-Fi demorou demais (o leitor dormiu?)"
    return r.returncode, (r.stderr or r.stdout).strip()


def _copiar_wifi(k, pasta_rel, arquivo):
    """Envia pelo SFTP como '.parcial', confere o tamanho no leitor e so entao renomeia (um envio cortado
    nunca fica com o nome certo; o .parcial e trocado no proximo envio)."""
    destino = _caminho_wifi(k, pasta_rel)
    final = f"{destino}/{arquivo.name}"
    parcial = final + ".parcial"
    codigo, _, erro = _ssh(k, f"mkdir -p {_aspas(destino)}")
    if codigo != 0:
        raise RuntimeError(erro.strip() or "não consegui criar a pasta no leitor")
    if '"' in str(arquivo) or '"' in parcial:
        raise RuntimeError(f"{arquivo.name}: nome com aspas não é aceito pelo envio sem fio")
    tamanho = arquivo.stat().st_size
    espera = max(600, tamanho // (100 * 1024))          # no minimo 10 min; ~100 KB/s no pior Wi-Fi
    codigo, erro = _sftp(k, [f'put "{arquivo.as_posix()}" "{parcial}"'], espera)
    if codigo != 0:
        raise RuntimeError(f"{arquivo.name}: o envio pelo Wi-Fi falhou ({erro or codigo})")
    codigo, saida, erro = _ssh(k, f"stat -c %s {_aspas(parcial)}")
    la = int(saida.strip() or -1) if codigo == 0 and saida.strip().isdigit() else -1
    if la != tamanho:
        raise RuntimeError(f"{arquivo.name}: o tamanho no leitor não confere ({la} de {tamanho} bytes)")
    codigo, _, erro = _ssh(k, f"mv -f {_aspas(parcial)} {_aspas(final)}")
    if codigo != 0:
        raise RuntimeError(erro.strip() or "não consegui dar o nome certo ao arquivo no leitor")
    return tamanho


def leitor_wifi(host, porta, pasta_chave, raiz=None):
    """O 'Leitor pelo Wi-Fi' (ainda sem saber se responde). raiz: a pasta da memoria do aparelho onde
    fica o KOReader (None = procurar ao achar o aparelho)."""
    pasta_chave = Path(pasta_chave)
    return {"tipo": "wifi", "nome": "Leitor (Wi-Fi)", "host": host, "porta": int(porta or 2222), "raiz": raiz,
            "chave": str(pasta_chave / "chave"), "known_hosts": str(pasta_chave / "known_hosts")}


# Procura so com o shell (sem 'find': nem todo aparelho tem o find completo): a pasta do KOReader ate 3
# niveis abaixo da raiz, sem entrar em /proc, /sys e /dev.
PROCURA_KOREADER = (
    'for q in ' + " ".join(PASTAS_KOREADER) + '; do [ -d "/$q" ] && echo "/$q"; done; '
    'for a in /*; do case "$a" in /proc|/sys|/dev) continue;; esac; '
    'for d in "$a" "$a"/* "$a"/*/*; do for q in ' + " ".join(PASTAS_KOREADER) + '; do '
    '[ -d "$d/$q" ] && echo "$d/$q"; done; done; done; true')


def descobrir_raiz(k):
    """Procura a pasta 'koreader' no aparelho (pelo SSH) e devolve a pasta onde ela esta, ou None."""
    codigo, saida, _ = _ssh(k, PROCURA_KOREADER, timeout=60)
    achados = sorted({l.strip() for l in saida.splitlines() if l.strip().endswith("/koreader")}, key=len)
    if not achados:
        return None
    raiz = achados[0].rsplit("/koreader", 1)[0]
    for p in PASTAS_KOREADER[1:]:                 # '.adds/koreader': a raiz e a de cima de '.adds'
        if achados[0].endswith("/" + p):
            raiz = achados[0][: -len("/" + p)]
    return raiz or "/"


def responde_wifi(k):
    codigo, saida, _ = _ssh(k, "echo ok", timeout=20)
    return codigo == 0 and "ok" in saida


def _caminho_wifi(k, rel):
    raiz = (k.get("raiz") or "").rstrip("/")
    return f"{raiz}/{rel}".rstrip("/") if rel else (raiz or "/")


def encontrar(rodar=None, letras=None, wifi=None):
    """{'tipo': 'unidade'|'dispositivo'|'wifi', 'nome', ...} ou None. O cabo tem preferencia; sem cabo,
    tenta o Wi-Fi (wifi = leitor_wifi(...), so se a chave existir)."""
    u = unidade_leitor(letras)
    if u:
        return {"tipo": "unidade", "nome": f"Leitor ({str(u).rstrip(chr(92)).rstrip('/')})", "raiz": str(u)}
    r = _ps("encontrar", rodar=rodar)
    if r.get("achou"):
        return {"tipo": "dispositivo", "nome": r.get("nome") or "Leitor", "armazenamento": r.get("armazenamento")}
    if wifi and (wifi.get("_ssh") or Path(wifi["chave"]).is_file()) and responde_wifi(wifi):
        if not wifi.get("raiz"):
            wifi["raiz"] = descobrir_raiz(wifi)
            wifi["raiz_nova"] = bool(wifi["raiz"])      # o painel guarda em config.json
            if not wifi["raiz"]:
                return None
        return wifi
    return None


def _listar_wifi(k, rel):
    cmd = (f"cd {_aspas(_caminho_wifi(k, rel))} 2>/dev/null || exit 3; for f in *; do [ -e \"$f\" ] || continue; "
           "if [ -d \"$f\" ]; then echo \"D|0|$f\"; else echo \"F|$(stat -c %s \"$f\")|$f\"; fi; done")
    codigo, saida, erro = _ssh(k, cmd)
    if codigo == 3:
        return None
    if codigo != 0:
        raise RuntimeError(erro.strip() or f"o leitor respondeu {codigo}")
    itens = []
    for linha in saida.splitlines():
        partes = linha.split("|", 2)
        if len(partes) == 3:
            itens.append({"nome": partes[2], "pasta": partes[0] == "D", "tamanho": int(partes[1] or 0)})
    return sorted(itens, key=lambda i: i["nome"].lower())


def listar(k, rel=""):
    """Pastas e arquivos de uma pasta do leitor. None = a pasta nao existe."""
    if k["tipo"] == "wifi":
        return _listar_wifi(k, rel)
    if k["tipo"] == "unidade":
        p = Path(k["raiz"]) / rel
        if not p.is_dir():
            return None
        return [{"nome": f.name, "pasta": f.is_dir(), "tamanho": f.stat().st_size if f.is_file() else 0}
                for f in sorted(p.iterdir(), key=lambda f: f.name.lower())]
    r = _ps("listar", rel, k.get("_rodar"))
    if r.get("erro"):
        raise RuntimeError(r["erro"])
    return sorted(r.get("itens") or [], key=lambda i: i["nome"].lower()) if r.get("existe") else None


def cbz_na_pasta(k, rel):
    """Todos os .cbz dentro da pasta de mangas (subpastas tambem): [{'caminho', 'tamanho'}]."""
    if k["tipo"] == "wifi":
        cmd = (f"cd {_aspas(_caminho_wifi(k, rel))} 2>/dev/null || exit 3; "
               "find . -type f -iname '*.cbz' -exec stat -c '%s|%n' {} \\;")
        codigo, saida, erro = _ssh(k, cmd)
        if codigo == 3:
            return None
        if codigo != 0:
            raise RuntimeError(erro.strip() or f"o leitor respondeu {codigo}")
        lista = []
        for linha in saida.splitlines():
            tam, _, cam = linha.partition("|")
            if cam:
                lista.append({"caminho": cam[2:] if cam.startswith("./") else cam, "tamanho": int(tam or 0)})
        return sorted(lista, key=lambda x: x["caminho"])
    if k["tipo"] == "unidade":
        p = Path(k["raiz"]) / rel
        if not p.is_dir():
            return None
        return [{"caminho": f.relative_to(p).as_posix(), "tamanho": f.stat().st_size} for f in sorted(p.rglob("*.cbz"))]
    r = _ps("cbz", rel, k.get("_rodar"))
    if r.get("erro"):
        raise RuntimeError(r["erro"])
    return (r.get("cbz") or []) if r.get("existe") else None


def sugerir_pasta(k):
    """A pasta 'de mangas' do leitor (para a primeira vez): primeiro uma com 'mang' no nome, na raiz ou
    dentro de uma pasta da raiz (ex.: 'Mangas e Livros/Mangas'); senao as de sempre (documents/Mangas...)."""
    raiz = listar(k, "") or []
    for i in raiz:
        if i["pasta"] and not i["nome"].startswith(".") and re.search(r"mang|livro|comic|book", i["nome"], re.I):
            dentro = listar(k, i["nome"]) or []
            sub = next((j["nome"] for j in dentro if j["pasta"] and re.search(r"mang", j["nome"], re.I)), None)
            if sub:
                return f"{i['nome']}/{sub}"
            if re.search(r"mang", i["nome"], re.I):
                return i["nome"]
    for s in SUGESTOES:
        pai, _, nome = s.rpartition("/")
        itens = listar(k, pai)
        if itens and any(i["pasta"] and i["nome"] == nome for i in itens):
            return s
    return None


# ---------------------------------------------------------------- enviar
def copiar(k, pasta_rel, arquivo):
    """Copia um .cbz para <pasta_rel> no leitor (cria as pastas; substitui o de mesmo nome).
    Unidade: grava como '.parcial', confere o tamanho e so entao troca (um .cbz cortado nunca fica
    com o nome certo). Dispositivo: a copia do proprio Windows, esperando terminar."""
    arquivo = Path(arquivo)
    if k["tipo"] == "unidade":
        destino = Path(k["raiz"]) / pasta_rel
        destino.mkdir(parents=True, exist_ok=True)
        final = destino / arquivo.name
        parcial = final.with_name(final.name + ".parcial")
        try:
            shutil.copyfile(arquivo, parcial)
            if parcial.stat().st_size != arquivo.stat().st_size:
                raise RuntimeError(f"{arquivo.name}: o tamanho no leitor não confere")
            os.replace(parcial, final)
        finally:
            if parcial.exists():
                parcial.unlink()
        return final.stat().st_size
    if k["tipo"] == "wifi":
        return _copiar_wifi(k, pasta_rel, arquivo)
    r = _ps("copiar", pasta_rel, k.get("_rodar"), str(arquivo))
    if r.get("erro"):
        raise RuntimeError(r["erro"])
    if not r.get("copiado"):
        raise RuntimeError(f"{arquivo.name}: a cópia para o leitor não terminou")
    return r.get("tamanho")


# ---------------------------------------------------------------- o que ja esta no leitor
def _normal(t):
    return re.sub(r"[\W_]+", "", str(t).lower().replace("’", "'").replace("&", "and"))


def volumes_no_leitor(cbz, titulos):
    """Quais volumes da biblioteca ja estao no leitor, pelo nome do .cbz ('Titulo - Volume 05.cbz',
    'Titulo v05.cbz') ou pela pasta da serie + numero ('Serie/... v05.cbz').
    Devolve {titulo: {volumes}}."""
    por_nome = {_normal(t): t for t in titulos}
    achados = {}
    for item in cbz or []:
        partes = item["caminho"].split("/")
        stem = re.sub(r"\.cbz$", "", partes[-1], flags=re.I)
        stem_limpo = re.sub(r"\s*[(\[].*?[)\]]", "", stem)
        m = RE_VOLUME.search(stem_limpo)
        if not m:
            continue
        v = int(m.group("v"))
        titulo = por_nome.get(_normal(m.group("t")))
        if not titulo and len(partes) > 1:
            titulo = por_nome.get(_normal(partes[-2]))
        if titulo:
            achados.setdefault(titulo, set()).add(v)
    return achados


def tamanhos_no_leitor(cbz, titulos):
    """Como volumes_no_leitor, com o tamanho do arquivo que esta no leitor: {titulo: {volume: bytes}}."""
    saida = {}
    for item in cbz or []:
        for titulo, vols in volumes_no_leitor([item], titulos).items():
            for v in vols:
                saida.setdefault(titulo, {})[v] = item.get("tamanho")
    return saida
