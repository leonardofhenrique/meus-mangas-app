"""Gerar .cbz (0.8): um .cbz por volume organizado, em <pasta dos .cbz>/<Titulo>/<Titulo> - Volume XX.cbz.

Regras (docs/DECISOES.md, secao 7):
  - so de volumes organizados ('Titulo - Volume XX'); capitulos soltos nao viram .cbz;
  - volume incompleto so vira .cbz se voce confirmar (segunda tela);
  - as paginas entram na ordem (capitulo por capitulo), com nomes 000.jpg, 001.jpg... sem repetir;
  - sem compressao extra (ZIP_STORED: as imagens ja sao comprimidas);
  - gravado num .tmp e trocado de uma vez: um .cbz antigo so some quando o novo esta completo;
  - o serie.json guarda o que entrou em cada .cbz (para a marca 'cbz desatualizado').
"""
import hashlib
import os
import threading
import time
import zipfile
from pathlib import Path

import importacao as imp
import organizar as org


def caminho_cbz(raiz_cbz, titulo, volume):
    return Path(raiz_cbz) / titulo / f"{org.nome_pasta(titulo, volume)}.cbz"


def paginas_do_volume(pasta_volume):
    """As paginas do volume na ordem de leitura: capitulo por capitulo, pagina por pagina."""
    caps = sorted((c for c in Path(pasta_volume).iterdir() if c.is_dir()),
                  key=lambda c: (imp.numero(c.name) if imp.numero(c.name) is not None else 1e9, imp.ordem_natural(c.name)))
    return [(c.name, f) for c in caps for f in imp.imagens(c)]


def assinatura(paginas):
    """Muda se mudar qualquer pagina do volume (nome, tamanho, data): base do 'cbz desatualizado'."""
    h = hashlib.sha1()
    for cap, f in paginas:
        st = f.stat()
        h.update(f"{cap}/{f.name}|{st.st_size}|{int(st.st_mtime)}\n".encode("utf-8"))
    return h.hexdigest()[:16]


def gerar_volume(tdir, titulo, volume, raiz_cbz, metadados=None):
    """Gera (ou gera de novo) o .cbz de um volume organizado. metadados(volume, paginas) ->
    {'ComicInfo.xml': texto, 'comentario': texto} (item 3); sem ele, so as paginas.
    Devolve {'arquivo', 'paginas', 'bytes', 'assinatura'}."""
    pasta = Path(tdir) / org.nome_pasta(titulo, volume)
    if not pasta.is_dir():
        raise ValueError(f"o vol. {volume} não está organizado")
    paginas = paginas_do_volume(pasta)
    if not paginas:
        raise ValueError(f"o vol. {volume} não tem páginas")
    destino = caminho_cbz(raiz_cbz, titulo, volume)
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name(destino.name + ".tmp")
    largura = max(3, len(str(len(paginas) - 1)))
    extra = metadados(volume, paginas) if metadados else {}
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:
            for k, (_, f) in enumerate(paginas):
                z.write(f, f"{k:0{largura}d}{f.suffix.lower()}")
            if extra.get("ComicInfo.xml"):
                z.writestr("ComicInfo.xml", extra["ComicInfo.xml"])
            if extra.get("comentario"):
                z.comment = extra["comentario"].encode("utf-8")
        with zipfile.ZipFile(tmp) as z:             # confere antes de trocar
            nomes = [n for n in z.namelist() if n != "ComicInfo.xml"]
            if len(nomes) != len(paginas) or z.testzip() is not None:
                raise RuntimeError(f"vol. {volume}: o .cbz gravado não confere")
        os.replace(tmp, destino)
    finally:
        if tmp.exists():
            tmp.unlink()
    return {"arquivo": destino.name, "paginas": len(paginas), "bytes": destino.stat().st_size,
            "assinatura": assinatura(paginas), "metadados": extra.get("campos")}


# ---------------------------------------------------------------- em segundo plano (varios volumes)
TRAVA = threading.Lock()
ESTADO = {"rodando": False}


def estado():
    with TRAVA:
        return dict(ESTADO)


def _mudar(**kw):
    with TRAVA:
        ESTADO.update(kw)


def gerar_varios(tdir, titulo, volumes, raiz_cbz, metadados=None, salvar=None):
    """Gera os .cbz dos volumes (um por vez) e registra no serie.json."""
    _mudar(rodando=True, titulo=titulo, total=len(volumes), feitos=0, volume=None, erros=[], gerados=[],
           inicio=time.strftime("%Y-%m-%d %H:%M"))
    try:
        for i, v in enumerate(volumes):
            _mudar(volume=v, feitos=i)
            try:
                r = gerar_volume(tdir, titulo, v, raiz_cbz, metadados)
            except Exception as e:
                with TRAVA:
                    ESTADO["erros"].append(f"vol. {v}: {e}")
                continue
            serie = imp.ler_serie(tdir)
            serie.setdefault("cbz", {})[str(v)] = {**r, "gerado_em": time.strftime("%Y-%m-%d %H:%M")}
            imp.salvar_serie(tdir, serie)
            with TRAVA:
                ESTADO["gerados"].append(v)
        _mudar(feitos=len(volumes))
    finally:
        _mudar(rodando=False, volume=None, fim=time.strftime("%Y-%m-%d %H:%M"))
        if salvar:
            salvar()
    return estado()


def gerar_em_segundo_plano(*args, **kw):
    if estado().get("rodando"):
        raise ValueError("já tem .cbz sendo gerado; espere terminar")
    _mudar(rodando=True)
    threading.Thread(target=gerar_varios, args=args, kwargs=kw, daemon=True).start()
