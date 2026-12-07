"""Importacao: tratamento das imagens, origens, previa, importar, conflitos e desfazer (imagens de verdade, pasta temporaria)."""
import io
import random
import shutil
import unittest
import zipfile
from pathlib import Path

from PIL import Image

from apoio import TMP, caminhos, gravar
import importacao as imp

BASE = TMP / "importacao"
ORIGEM = BASE / "origem"
BIB = BASE / "biblioteca"


def pagina(caminho, largura=800, altura=1100, cor=False, ruido=True, fmt=None):
    """Pagina de mentira com 'detalhe' (ruido), para a compressao ter o que fazer."""
    rnd = random.Random(f"{caminho}{largura}{altura}")
    modo = "RGB" if cor else "L"
    im = Image.new(modo, (largura, altura), "white")
    if ruido:
        px = im.load()
        for _ in range(largura * altura // 6):
            x, y = rnd.randrange(largura), rnd.randrange(altura)
            px[x, y] = (rnd.randrange(256), rnd.randrange(80), rnd.randrange(256)) if cor else rnd.randrange(256)
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    im.save(caminho, fmt or ("JPEG" if caminho.suffix.lower() in (".jpg", ".jpeg") else caminho.suffix[1:].upper()),
            **({"quality": 80} if caminho.suffix.lower() in (".jpg", ".jpeg") else {}))
    return caminho


def bytes_de(im, fmt, **kw):
    b = io.BytesIO()
    im.save(b, fmt, **kw)
    return b.getvalue()


def montar_origem():
    shutil.rmtree(BASE, ignore_errors=True)
    s = ORIGEM / "Serie A"
    for i in range(3):
        pagina(s / "Chapter 1" / f"page_{i + 1}.png", 900, 2600)          # PNG grande: diminui e vira JPEG
    for i in range(2):
        pagina(s / "Chapter 2" / f"{i + 1:02d}.jpg")                        # JPEG pequeno: fica como veio
    pagina(s / "Chapter 2.5" / "extra.jpg")
    pagina(s / "Volume 01" / "Chapter 3" / "01.jpg")                        # capitulo dentro de "Volume 01"
    (s / "Chapter 2" / "leia-me.txt").write_text("nao e imagem")
    b = ORIGEM / "Serie B"
    b.mkdir(parents=True)
    with zipfile.ZipFile(b / "Serie B v01.cbz", "w") as z:
        z.writestr("p001.jpg", bytes_de(Image.new("L", (100, 150), "white"), "JPEG"))
    BIB.mkdir(parents=True)


class Imagens(unittest.TestCase):
    def test_png_grande_diminui_para_1920_e_vira_jpeg(self):
        dados = bytes_de(Image.effect_noise((1400, 2600), 60), "PNG")
        saida, ext, info = imp.tratar_imagem(dados, ".png")
        im = Image.open(io.BytesIO(saida))
        self.assertEqual((ext, im.height, im.mode), (".jpg", 1920, "L"))
        self.assertLess(len(saida), len(dados))

    def test_jpeg_bom_fica_como_veio(self):
        dados = bytes_de(Image.effect_noise((800, 1100), 40), "JPEG", quality=75)
        saida, ext, info = imp.tratar_imagem(dados, ".jpg")
        self.assertEqual((saida, ext, info["escolha"]), (dados, ".jpg", "original"))

    def test_nunca_aumenta(self):
        dados = bytes_de(Image.effect_noise((600, 900), 40), "PNG")
        saida, _, _ = imp.tratar_imagem(dados, ".png")
        self.assertEqual(Image.open(io.BytesIO(saida)).size, (600, 900))

    def test_pagina_chapada_fica_no_menor_formato(self):
        dados = bytes_de(Image.new("L", (1000, 1400), "white"), "PNG")
        saida, ext, info = imp.tratar_imagem(dados, ".png")
        self.assertLessEqual(len(saida), len(bytes_de(Image.new("L", (1000, 1400), "white"), "JPEG", quality=85)))
        self.assertEqual(info["depois"], len(saida))

    def test_colorida_continua_colorida(self):
        im = Image.merge("RGB", [Image.effect_noise((900, 2400), 50), Image.new("L", (900, 2400), 30), Image.effect_noise((900, 2400), 90)])
        saida, _, info = imp.tratar_imagem(bytes_de(im, "PNG"), ".png")
        self.assertEqual(Image.open(io.BytesIO(saida)).mode, "RGB")
        self.assertFalse(info["cinza"])

    def test_rgb_que_e_cinza_vira_cinza(self):
        cinza = Image.effect_noise((900, 2400), 50).convert("RGB")
        saida, _, info = imp.tratar_imagem(bytes_de(cinza, "PNG"), ".png")
        self.assertTrue(info["cinza"])
        self.assertEqual(Image.open(io.BytesIO(saida)).mode, "L")

    def test_webp_e_transparencia_viram_jpeg_ou_png(self):
        rgba = Image.new("RGBA", (400, 600), (0, 0, 0, 0))
        for dados, ext in ((bytes_de(Image.effect_noise((400, 600), 40), "WEBP"), ".webp"), (bytes_de(rgba, "PNG"), ".png")):
            saida, final, _ = imp.tratar_imagem(dados, ext)
            self.assertIn(final, (".jpg", ".png"))
            self.assertTrue(Image.open(io.BytesIO(saida)).size)

    def test_qualidade_vem_da_configuracao(self):
        gravar("config.json", {"importacao": {"qualidade_jpeg": 90}})
        self.assertEqual(imp.config()["qualidade_jpeg"], 90)
        gravar("config.json", {"importacao": {"qualidade_jpeg": 33}})
        self.assertEqual(imp.config()["qualidade_jpeg"], 85)        # valor estranho volta ao padrao
        gravar("config.json", {})
        self.assertEqual(imp.config(), {"qualidade_jpeg": 85, "altura_max": 1920})


class Origens(unittest.TestCase):
    def setUp(self):
        montar_origem()

    def test_nome_no_padrao(self):
        self.assertEqual(imp.nome_capitulo(1.0, "Chapter 1"), "Chapter 001")
        self.assertEqual(imp.nome_capitulo(17.5, "Chapter 17.5"), "Chapter 017.5")
        self.assertEqual(imp.nome_capitulo(120.0, "x"), "Chapter 120")

    def test_serie_ou_colecao(self):
        self.assertEqual(imp.analisar(ORIGEM / "Serie A")["tipo"], "série")
        r = imp.analisar(ORIGEM)
        self.assertEqual(r["tipo"], "coleção")
        self.assertEqual([s["nome"] for s in r["series"]], ["Serie A", "Serie B"])
        a, b = r["series"]
        self.assertEqual((a["formato"], a["capitulos"], a["de"], a["ate"], a["importavel"]), ("por capítulos", 4, 1, 3, True))
        # .cbz sem o numero do capitulo nas paginas: a previa tenta pelo sumario
        self.assertEqual((b["formato"], b["volumes_arquivo"], b["importavel"], b["volumes_sem_numero"]),
                         ("volumes .cbz", 1, True, ["Serie B v01.cbz"]))
        self.assertEqual(imp.analisar(BIB)["tipo"], "vazia")

    def test_caminho_vazio_e_recusado(self):
        # Path("") vira a pasta atual: nunca pode ser tratado como serie
        for f in (lambda: imp.analisar(""), lambda: imp.previa("", BIB), lambda: imp.previa("  ", BIB)):
            with self.assertRaises(ValueError):
                f()

    def test_esperando_nas_origens(self):
        e = imp.esperando([ORIGEM, BASE / "nao-existe"], BIB)
        self.assertEqual([(x["nome"], x["novos"]) for x in e], [("Serie A", 4), ("Serie B", 0)])


class Importar(unittest.TestCase):
    def setUp(self):
        montar_origem()
        gravar("config.json", {})
        (caminhos.DADOS / imp.HISTORICO).unlink(missing_ok=True)

    def importar(self, decisoes=None, divisao=None):
        reg = imp.importar_serie(ORIGEM / "Serie A", BIB, decisoes, divisao, {"mangadex": "abc"})
        imp.guardar_historico([reg])
        return reg

    def test_importa_trata_confere_e_apaga_a_origem(self):
        jpeg_pequeno = (ORIGEM / "Serie A" / "Chapter 2" / "01.jpg").read_bytes()
        reg = self.importar(divisao={"volumes": {"1": [1, 3]}, "origem_volumes": {"1": "MangaDex"}})
        dest = BIB / "Serie A"
        self.assertEqual(sorted(d.name for d in dest.iterdir() if d.is_dir()),
                         ["Chapter 001", "Chapter 002", "Chapter 002.5", "Chapter 003"])
        self.assertEqual([f.name for f in imp.imagens(dest / "Chapter 001")], ["000.jpg", "001.jpg", "002.jpg"])
        with Image.open(dest / "Chapter 001" / "000.jpg") as im:
            self.assertEqual(im.height, 1920)
        # o JPEG pequeno ficou como veio (mesmos bytes)
        self.assertEqual((dest / "Chapter 002" / "000.jpg").read_bytes(), jpeg_pequeno)
        self.assertFalse(reg["erros"])
        self.assertEqual(reg["paginas"], 7)
        self.assertLess(reg["depois"], reg["antes"])
        # origem: NADA e apagado (decisao de 12/11/2026)
        self.assertEqual(len(imp.imagens(ORIGEM / "Serie A" / "Chapter 1")), 3)
        self.assertEqual(len(imp.imagens(ORIGEM / "Serie A" / "Chapter 2")), 2)
        self.assertTrue((ORIGEM / "Serie A" / "Volume 01" / "Chapter 3").is_dir())
        self.assertTrue(reg["originais_mantidos"])
        # serie.json
        s = imp.ler_serie(dest)
        self.assertEqual(s["divisao"]["volumes"], {"1": [1, 3]})
        self.assertEqual(s["ids"], {"mangadex": "abc"})
        self.assertEqual(s["capitulos"]["Chapter 001"]["nome_original"], "Chapter 1")
        self.assertNotIn("origem", s["capitulos"]["Chapter 001"])       # o nome da pasta de origem nao e guardado
        self.assertFalse((dest / imp.TMP).exists())

    def test_capitulo_que_ja_existe(self):
        self.importar()
        for f in imp.imagens(ORIGEM / "Serie A" / "Chapter 2"):     # baixou de novo: 3 paginas no lugar de 2
            f.unlink()
        for i in range(3):
            pagina(ORIGEM / "Serie A" / "Chapter 2" / f"novo_{i}.jpg", 800, 1300)
        pv = imp.previa(ORIGEM / "Serie A", BIB)
        self.assertEqual(len(pv["conflitos"]), 4)                  # os originais continuam: tudo ja existe
        c = next(x for x in pv["conflitos"] if x["origem"] == "Chapter 2")
        self.assertEqual((c["origem"], c["atual"]["paginas"], c["novo"]["paginas"], c["recomendado"]), ("Chapter 2", 2, 3, "substituir"))
        # sem decisao = manter: fica o da biblioteca e o repetido continua na origem
        reg = self.importar()
        self.assertIn("Chapter 2", reg["mantidos"])
        self.assertNotIn("descartados", reg)
        self.assertEqual(len(imp.imagens(ORIGEM / "Serie A" / "Chapter 2")), 3)
        self.assertEqual(len(imp.imagens(BIB / "Serie A" / "Chapter 002")), 2)
        # substituir: o novo entra, o antigo vai para .substituidos
        reg = self.importar({"Chapter 2": "substituir"})
        self.assertEqual(len(imp.imagens(BIB / "Serie A" / "Chapter 002")), 3)
        self.assertTrue(reg["capitulos"][0]["substituido"])
        # desfazer: volta o antigo; o novo continua na origem (nunca saiu)
        imp.desfazer_ultima()
        self.assertEqual(len(imp.imagens(BIB / "Serie A" / "Chapter 002")), 2)
        self.assertEqual(len(imp.imagens(ORIGEM / "Serie A" / "Chapter 2")), 3)
        self.assertFalse((BIB / "Serie A" / imp.SUBSTITUIDOS).exists())

    def test_desfazer_titulo_novo(self):
        self.importar()
        imp.desfazer_ultima()
        self.assertFalse((BIB / "Serie A").exists())
        self.assertEqual(len(imp.imagens(ORIGEM / "Serie A" / "Chapter 1")), 3)
        self.assertEqual(len(imp.imagens(ORIGEM / "Serie A" / "Volume 01" / "Chapter 3")), 1)
        with self.assertRaises(ValueError):
            imp.desfazer_ultima()

    def test_erro_no_meio_nao_apaga_a_origem(self):
        original = imp.tratar_imagem

        def quebra(dados, ext, *a):
            if ext == ".png":
                raise OSError("disco cheio")
            return original(dados, ext, *a)

        imp.tratar_imagem = quebra
        try:
            reg = self.importar()
        finally:
            imp.tratar_imagem = original
        self.assertEqual(len(reg["erros"]), 1)
        self.assertIn("Chapter 1", reg["erros"][0])
        self.assertEqual(len(imp.imagens(ORIGEM / "Serie A" / "Chapter 1")), 3)     # origem intacta
        self.assertFalse((BIB / "Serie A" / "Chapter 001").exists())
        self.assertFalse((BIB / "Serie A" / imp.TMP).exists())
        self.assertTrue((BIB / "Serie A" / "Chapter 002").exists())                 # os outros entraram

    def test_volume_ainda_nao_importa(self):
        with self.assertRaises(ValueError):
            imp.importar_serie(ORIGEM / "Serie B", BIB)
        self.assertTrue((ORIGEM / "Serie B" / "Serie B v01.cbz").exists())

    def test_importacao_em_segundo_plano(self):
        regs = imp.importar([{"caminho": str(ORIGEM / "Serie A")}, {"caminho": str(ORIGEM / "Serie B")}], BIB)
        e = imp.estado()
        self.assertFalse(e["rodando"])
        self.assertEqual((e["total"], e["feitos"]), (2, 2))
        self.assertEqual(len(regs[0]["capitulos"]), 4)
        self.assertTrue(regs[1]["erros"])                 # Serie B (volume) fica para a 0.7
        self.assertEqual(imp.ultima_importacao()["series"][0]["titulo"], "Serie A")


def jpg(cor=200):
    return bytes_de(Image.effect_noise((300, 420), 40).point(lambda x: min(255, x + cor // 4)), "JPEG", quality=80)


def png_grande():
    return bytes_de(Image.effect_noise((900, 2400), 50), "PNG")


SERIE_C = ORIGEM / "Serie C (Marca) (Grupo)"


def montar_cbz():
    """Serie C: v01 = caps 1, 2 (com sumario sem numero) e extra c002x1; v02 = fim do cap 2? nao:
    cap 3 comeca no v01 e termina no v02 (capitulo em dois volumes); v03 sem numero nas paginas."""
    SERIE_C.mkdir(parents=True, exist_ok=True)
    t = "Serie C - "
    with zipfile.ZipFile(SERIE_C / "Serie C v01 (Marca) (Grupo).cbz", "w") as z:
        z.writestr(f"{t}c001 (v01) - p000 [Cover] [dig].jpg", jpg(10))
        z.writestr(f"{t}c001 (v01) - p001 [dig].png", png_grande())
        z.writestr("sumario p002.jpg", jpg(20))                     # sem numero: fica com o cap. 1
        z.writestr(f"{t}c002 (v01) - p003 [dig].jpg", jpg(30))
        z.writestr(f"{t}c002x1 (v01) - p004 [dig].jpg", jpg(40))    # extra do 2
        z.writestr(f"{t}c002x2 (v01) - p005 [dig].jpg", jpg(50))    # outro extra do 2: vai junto
        z.writestr(f"{t}c003 (v01) - p006 [dig].jpg", jpg(60))
    with zipfile.ZipFile(SERIE_C / "Serie C v02 (Marca) (Grupo).cbz", "w") as z:
        z.writestr(f"{t}c003 (v02) - p000 [dig].jpg", jpg(70))      # o cap. 3 continua no v02
        z.writestr(f"{t}c004 (v02) - p001 [dig].jpg", jpg(80))
    with zipfile.ZipFile(SERIE_C / "Serie C v03 (Marca) (Grupo).cbz", "w") as z:
        z.writestr("page-001.jpg", jpg(90))
        z.writestr("page-002.jpg", jpg(100))


class Volumes(unittest.TestCase):
    """0.7: volumes .cbz separados em capitulos pelo 'c001' de cada pagina."""

    def setUp(self):
        montar_origem()
        montar_cbz()
        gravar("config.json", {})
        (caminhos.DADOS / imp.HISTORICO).unlink(missing_ok=True)

    def importar(self, decisoes=None):
        reg = imp.importar_serie(SERIE_C, BIB, decisoes)
        imp.guardar_historico([reg])
        return reg

    def test_le_os_capitulos_dos_volumes(self):
        caps, sem, ruins = imp.capitulos_dos_volumes(SERIE_C)
        self.assertEqual([(c["destino"], len(c["paginas"]), c["volume"]) for c in caps],
                         [("Chapter 001", 3, "01"), ("Chapter 002", 3, "01"),       # extras do 2 entram no 2
                          ("Chapter 003", 2, "01"), ("Chapter 004", 1, "02")])
        self.assertEqual(sem, ["Serie C v03 (Marca) (Grupo).cbz"])
        self.assertEqual(ruins, [])
        self.assertEqual(len(caps[2]["arquivos"]), 2)                # o cap. 3 esta em dois volumes
        r = imp.resumo_serie(SERIE_C, BIB)
        self.assertEqual((r["formato"], r["capitulos"], r["novos"], r["importavel"]), ("volumes .cbz", 4, 4, True))

    def test_extra_entra_no_capitulo_dele_ou_no_ultimo(self):
        arq = SERIE_C / "Serie C v09.cbz"
        with zipfile.ZipFile(arq, "w") as z:
            z.writestr("Serie C - c040 (v09) - p000.jpg", jpg())
            z.writestr("Serie C - c041 (v09) - p001.jpg", jpg())
            z.writestr("Serie C - c041x1 (v09) - p002.jpg", jpg())   # extra do ultimo
            z.writestr("Serie C - c039x1 (v09) - p003.jpg", jpg())   # extra de cap. que nao esta no volume
        v = imp.ler_volume_zip(arq)
        self.assertEqual([(c["n"], c["paginas"][-1].split(" - ")[1]) for c in v["capitulos"]],
                         [(40.0, "c040 (v09)"), (41.0, "c039x1 (v09)")])
        self.assertEqual(len(v["capitulos"][1]["paginas"]), 3)

    def test_extra_e_chave_diferente_do_capitulo(self):
        self.assertEqual(imp.chave("Chapter 004 - Extra"), (4.0, True))
        self.assertEqual(imp.chave("Chapter 004"), (4.0, False))
        self.assertEqual(imp.nome_destino(17.5, False), "Chapter 017.5")

    def test_importa_os_cbz_e_nao_apaga_nenhum(self):
        reg = self.importar()
        dest = BIB / "Serie C"
        self.assertEqual(sorted(d.name for d in dest.iterdir() if d.is_dir()),
                         ["Chapter 001", "Chapter 002", "Chapter 003", "Chapter 004"])
        self.assertEqual(len(imp.imagens(dest / "Chapter 001")), 3)
        self.assertEqual(len(imp.imagens(dest / "Chapter 002")), 3)
        with Image.open(imp.imagens(dest / "Chapter 001")[1]) as im:
            self.assertEqual(im.height, 1920)                        # o PNG grande foi tratado
        self.assertEqual(len(imp.imagens(dest / "Chapter 003")), 2)
        self.assertFalse(reg["erros"])
        self.assertEqual(sorted(f.name for f in SERIE_C.iterdir()),                   # todos continuam na origem
                         ["Serie C v01 (Marca) (Grupo).cbz", "Serie C v02 (Marca) (Grupo).cbz", "Serie C v03 (Marca) (Grupo).cbz"])
        s = imp.ler_serie(dest)
        self.assertEqual(s["capitulos"]["Chapter 004"]["volume_origem"], "02")
        self.assertNotIn("origem", s["capitulos"]["Chapter 001"])
        self.assertEqual(len(s["capitulos"]["Chapter 003"]["arquivo"]), 2)

    def test_parar_termina_o_capitulo(self):
        original = imp._tratar_capitulo

        def e_para(*a, **kw):                      # 'clica em Parar' enquanto grava o 1o capitulo
            r = original(*a, **kw)
            imp.parar()
            return r

        imp._tratar_capitulo = e_para
        try:
            regs = imp.importar([{"caminho": str(SERIE_C)}, {"caminho": str(ORIGEM / "Serie A")}], BIB)
        finally:
            imp._tratar_capitulo = original
        e = imp.estado()
        self.assertEqual((e["rodando"], e["parado"], e["parando"], len(regs)), (False, True, False, 1))   # a Serie A nem comecou
        self.assertTrue(regs[0]["parado"])
        self.assertEqual([c["destino"] for c in regs[0]["capitulos"]], ["Chapter 001"])     # so o que estava gravando
        self.assertTrue((SERIE_C / "Serie C v01 (Marca) (Grupo).cbz").exists())
        self.assertEqual(len(imp.imagens(ORIGEM / "Serie A" / "Chapter 1")), 3)            # intacta
        self.assertEqual(imp.ultima_importacao()["series"][0]["titulo"], "Serie C")       # no historico: da para desfazer
        imp.desfazer_ultima()
        self.assertFalse((BIB / "Serie C").exists())
        self.assertFalse(imp.PARAR.is_set())

    def test_importar_de_novo_mantem_ou_substitui(self):
        self.importar()
        dest = BIB / "Serie C"
        pv = imp.previa(SERIE_C, BIB)                                # os .cbz continuam la: tudo ja existe
        self.assertEqual(len(pv["conflitos"]), 4)
        self.assertEqual(pv["volumes_sem_numero"], ["Serie C v03 (Marca) (Grupo).cbz"])
        reg = self.importar({"Chapter 004 (v02)": "substituir"})
        self.assertEqual((len(reg["capitulos"]), len(reg["mantidos"])), (1, 3))
        self.assertTrue((dest / imp.SUBSTITUIDOS).exists())
        self.assertEqual(len([f for f in SERIE_C.iterdir() if f.suffix == ".cbz"]), 3)     # nenhum saiu

    def test_volume_fechado_substitui_capitulo_avulso(self):
        # o titulo entrou por capitulos (Origem A); depois saiu o volume: a previa recomenda trocar
        dest = BIB / "Serie C"
        for n in (1, 4):
            pagina(dest / f"Chapter {n:03d}" / "000.jpg", 900, 1300)
            pagina(dest / f"Chapter {n:03d}" / "001.jpg", 900, 1300)
        imp.salvar_serie(dest, imp.nova_serie(SERIE_C.name))
        pv = imp.previa(SERIE_C, BIB)
        recs = {c["numero"]: (c["recomendado"], c["motivo"]) for c in pv["conflitos"]}
        self.assertEqual(recs, {1.0: ("substituir", "o novo é de volume fechado"), 4.0: ("substituir", "o novo é de volume fechado")})
        reg = self.importar({c["origem"]: c["recomendado"] for c in pv["conflitos"]})
        self.assertEqual(len(imp.imagens(dest / "Chapter 001")), 3)       # agora e o do volume
        self.assertTrue(all(c["substituido"] for c in reg["capitulos"] if c["destino"] in ("Chapter 001", "Chapter 004")))
        # de novo, com o que ja veio do volume na biblioteca: capitulo avulso nao troca
        avulso = BASE / "origem" / "Avulso" / SERIE_C.name
        pagina(avulso / "Chapter 1" / "01.jpg", 900, 2000)
        for i in range(5):
            pagina(avulso / "Chapter 1" / f"{i + 2:02d}.jpg", 900, 2000)
        c = imp.previa(avulso, BIB)["conflitos"][0]
        self.assertEqual((c["recomendado"], c["motivo"]), ("manter", "o da biblioteca é de volume fechado"))

    def test_erro_numa_pagina(self):
        original = imp.tratar_imagem

        def quebra(dados, ext, *a):
            if ext == ".png":
                raise OSError("disco cheio")
            return original(dados, ext, *a)

        imp.tratar_imagem = quebra
        try:
            reg = self.importar()
        finally:
            imp.tratar_imagem = original
        self.assertEqual(len(reg["erros"]), 1)
        self.assertIn("Chapter 001", reg["erros"][0])
        self.assertTrue((SERIE_C / "Serie C v01 (Marca) (Grupo).cbz").exists())
        self.assertTrue((SERIE_C / "Serie C v02 (Marca) (Grupo).cbz").exists())

    def test_desfazer_so_tira_da_biblioteca(self):
        self.importar()
        imp.desfazer_ultima()
        self.assertFalse((BIB / "Serie C").exists())
        self.assertEqual([d.name for d in SERIE_C.iterdir() if d.is_dir()], [])      # nada novo na origem
        self.assertEqual(len([f for f in SERIE_C.iterdir() if f.suffix == ".cbz"]), 3)

    def test_miniatura_de_pagina_dentro_do_cbz(self):
        caps, _, _ = imp.capitulos_dos_volumes(SERIE_C)
        arq, membro = caps[0]["paginas"][0]
        dados = imp.miniatura(f"{arq}::{membro}")
        self.assertEqual(Image.open(io.BytesIO(dados)).format, "JPEG")


class Nomes(unittest.TestCase):
    """Item 3 da 0.7: nome limpo, juntar com o titulo que ja existe, .cbz soltos na raiz."""

    def setUp(self):
        montar_origem()
        gravar("config.json", {})
        (caminhos.DADOS / imp.HISTORICO).unlink(missing_ok=True)

    def test_nome_limpo(self):
        casos = {
            "Serie Longa v01 (F) (2020) (Marca) (Grupo)": "Serie Longa",          # depois do volume, tudo sai
            "Serie Longa Vol. 3 [Grupo]": "Serie Longa",
            "Serie Longa - Volume 07": "Serie Longa",
            "Serie Compilada (Compilado) (Loja) (Grupo A + Grupo B)": "Serie Compilada",   # 2+ no fim
            "Serie Copiada (Compilado) (Loja) (Grupo) - Copia": "Serie Copiada",      # o que vem depois tambem
            "Serie Ano (2021)": "Serie Ano",                                     # so o ano
            "Serie Com Parentese (Volume)": "Serie Com Parentese (Volume)",        # sozinho: pode ser do titulo
            "Serie A": "Serie A",
        }
        for antes, depois in casos.items():
            self.assertEqual(imp.nome_limpo(antes), depois, antes)
        self.assertEqual(imp.numero_do_arquivo(Path("Serie 045 (Grupo) [x].cbz")), 45.0)

    def test_junta_com_o_titulo_que_ja_existe(self):
        conhecidos = [{"titulo": "Serie Do Aprendiz Do Sabio", "onde": "biblioteca", "caminho": "x"},
                      {"titulo": "Reencarnacao Nobre: Nascido Com Sorte, Vou Ser O Mais Forte", "onde": "Origem A", "caminho": "y"}]
        self.assertEqual(imp.titulo_destino("Serie Do Aprendiz Do Sabio (Marca)", conhecidos),
                         ("Serie Do Aprendiz Do Sabio", "biblioteca"))
        # so o subtitulo escrito diferente ('~...~' x ': ...'): junta pelo titulo principal
        self.assertEqual(imp.titulo_destino("Reencarnacao Nobre ~Nascido Com Sorte, Vou Ser O Mais Forte~ (Compilado)", conhecidos),
                         ("Reencarnacao Nobre: Nascido Com Sorte, Vou Ser O Mais Forte", "Origem A"))
        # um parentese sozinho no fim fica (pode ser do titulo); da para corrigir na previa
        self.assertEqual(imp.titulo_destino("Outro Titulo (Marca)", conhecidos), ("Outro Titulo (Marca)", None))
        self.assertEqual(imp.titulo_destino("Outro Titulo (Marca) (Grupo)", conhecidos), ("Outro Titulo", None))
        # a propria pasta nao conta como 'titulo que ja existe'
        self.assertEqual(imp.titulo_destino("Serie Do Aprendiz Do Sabio", conhecidos[:1], "x"),
                         ("Serie Do Aprendiz Do Sabio", None))

    def test_previa_e_importacao_com_o_titulo_escolhido(self):
        conhecidos = [{"titulo": "Serie A Definitiva", "onde": "biblioteca", "caminho": None}]
        pv = imp.previa(ORIGEM / "Serie A", BIB, titulo="Serie A Definitiva", conhecidos=conhecidos)
        self.assertEqual((pv["titulo"], pv["sugerido"], pv["nome_origem"]), ("Serie A Definitiva", "Serie A", "Serie A"))
        regs = imp.importar([{"caminho": str(ORIGEM / "Serie A"), "titulo": "Serie A Definitiva"}], BIB)
        self.assertEqual(regs[0]["titulo"], "Serie A Definitiva")
        self.assertTrue((BIB / "Serie A Definitiva" / "Chapter 001").is_dir())
        self.assertEqual(imp.ler_serie(BIB / "Serie A Definitiva")["titulo"], "Serie A Definitiva")

    def test_cbz_soltos_na_raiz_viram_uma_serie(self):
        for v, caps in (("01", (1, 2)), ("02", (3,))):
            with zipfile.ZipFile(ORIGEM / f"Serie D v{v} (2023) (Marca) (Grupo).cbz", "w") as z:
                for k, c in enumerate(caps):
                    z.writestr(f"Serie D - c{c:03d} (v{v}) - p{k:03d}.jpg", jpg(10 * c))
        e = {x["nome"]: x for x in imp.esperando([ORIGEM], BIB)}
        d = e["Serie D"]
        self.assertEqual((d["soltos"], d["capitulos"], d["volumes_arquivo"], d["importavel"]), (True, 3, 2, True))
        self.assertTrue(imp.existe_origem(ORIGEM / "Serie D"))
        pv = imp.previa(ORIGEM / "Serie D", BIB)
        self.assertEqual([c["destino"] for c in pv["capitulos"]], ["Chapter 001", "Chapter 002", "Chapter 003"])
        reg = imp.importar_serie(ORIGEM / "Serie D", BIB)
        self.assertEqual(sum(1 for f in ORIGEM.iterdir() if f.suffix == ".cbz"), 2)     # continuam na origem
        self.assertEqual(imp.ler_serie(BIB / "Serie D")["divisao"]["volumes"], {"1": [1, 2], "2": [3, 3]})


SERIE_E = ORIGEM / "Serie E"


def montar_pastas_de_volume():
    """Serie E: 'Serie E v01' e 'Serie E v02' sao PASTAS com as paginas do volume (c001...)."""
    for v, caps in ((1, (1, 1, 2)), (2, (3, 3))):
        for i, c in enumerate(caps):
            (SERIE_E / f"Serie E v{v:02d}").mkdir(parents=True, exist_ok=True)
            (SERIE_E / f"Serie E v{v:02d}" / f"Serie E - c{c:03d} (v{v:02d}) - p{i:03d}.jpg").write_bytes(jpg(20 * i + 10 * c))


class Classificacao(unittest.TestCase):
    """Antes da 1.0, item A (10/11/2026): volume fechado x capitulo solto. Marcas a mais so com uma
    extensao de marcacao (ver Encaixes)."""

    def setUp(self):
        montar_origem()
        montar_cbz()
        montar_pastas_de_volume()
        gravar("config.json", {})
        (caminhos.DADOS / imp.HISTORICO).unlink(missing_ok=True)

    def test_pasta_de_volume_e_lida_como_o_cbz(self):
        self.assertTrue(imp.eh_pasta_de_volume(SERIE_E / "Serie E v01"))
        self.assertFalse(imp.eh_pasta_de_volume(ORIGEM / "Serie A" / "Chapter 1"))
        us = imp.unidades_da_serie(SERIE_E)
        self.assertEqual([(u["id"], u["formato"]) for u in us], [("Serie E v01", "volume"), ("Serie E v02", "volume")])
        caps, sem, ruins = imp.capitulos_dos_volumes(SERIE_E)
        self.assertEqual([(c["destino"], len(c["paginas"]), c["volume"]) for c in caps],
                         [("Chapter 001", 2, "01"), ("Chapter 002", 1, "01"), ("Chapter 003", 2, "02")])
        r = imp.resumo_serie(SERIE_E, BIB)
        self.assertEqual((r["formato"], r["capitulos"], r["importavel"]), ("volumes em pasta", 3, True))

    def test_importa_pasta_de_volume_com_divisao_e_marcas(self):
        reg = imp.importar_serie(SERIE_E, BIB)
        dest = BIB / "Serie E"
        self.assertEqual(len(imp.imagens(SERIE_E / "Serie E v01")), 3)    # a pasta continua inteira
        s = imp.ler_serie(dest)
        info = s["capitulos"]["Chapter 001"]
        self.assertEqual((info["formato_origem"], info["volume_origem"]), ("volume", "01"))
        self.assertEqual(set(info) - {"nome_original", "importado_em", "paginas", "arquivo", "volume_origem",
                                      "formato_origem", "copia"}, set())          # nenhuma marca a mais
        self.assertEqual(s["divisao"]["volumes"], {"1": [1, 2], "2": [3, 3]})
        self.assertEqual(s["divisao"]["origem_volumes"]["1"], "Volume importado")

    def test_padrao_e_o_formato_sem_marcas(self):
        fontes, _, _ = imp.fontes_da_serie(ORIGEM / "Serie A")
        self.assertTrue(all((f["formato_origem"], f["marcas"]) == ("capitulo", {}) for f in fontes))
        fontes, _, _ = imp.fontes_da_serie(SERIE_C)
        self.assertTrue(all((f["formato_origem"], f["marcas"]) == ("volume", {}) for f in fontes))
        pv = imp.previa(SERIE_C, BIB)
        self.assertEqual([o["valor"] for o in pv["opcoes"]], ["volume", "capitulo"])
        self.assertEqual((pv["campo_faixa"], pv["fora_da_divisao"], pv["resumo"]), (None, [], "3 volumes"))
        self.assertEqual({u["opcao"] for u in pv["unidades"]}, {"volume"})

    def test_cbz_marcado_como_capitulo_pega_o_numero_do_nome(self):
        d = ORIGEM / "Serie F"
        d.mkdir(parents=True)
        with zipfile.ZipFile(d / "Serie F - Chapter 12.cbz", "w") as z:
            z.writestr("01.jpg", jpg(10))
            z.writestr("02.jpg", jpg(20))
        classes = {"Serie F - Chapter 12.cbz": {"formato": "capitulo"}}
        fontes, sem, _ = imp.fontes_da_serie(d, classes=classes)
        self.assertEqual([(f["n"], len(f["paginas"]), f["formato_origem"]) for f in fontes], [(12.0, 2, "capitulo")])
        self.assertEqual(sem, [])
        # sem dizer que e capitulo: e volume, e sem 'c001' nem sumario fica na origem
        fontes, sem, _ = imp.fontes_da_serie(d, sumarios=None)
        self.assertEqual((fontes, sem), ([], ["Serie F - Chapter 12.cbz"]))

    def test_do_volume_ganha_na_recomendacao(self):
        # na biblioteca: capitulo que veio de volume; chega o mesmo capitulo solto maior
        dest = BIB / "Serie A"
        pagina(dest / "Chapter 001" / "000.jpg", 600, 900)
        imp.salvar_serie(dest, {**imp.nova_serie("Serie A"),
                                "capitulos": {"Chapter 001": {"formato_origem": "volume", "arquivo": ["x.cbz"]}}})
        c = next(x for x in imp.previa(ORIGEM / "Serie A", BIB)["conflitos"] if x["numero"] == 1)
        self.assertEqual((c["recomendado"], c["atual_rotulo"], c["novo_rotulo"], c["atual_melhor"]),
                         ("manter", "de volume fechado", "capítulo solto", True))

    def test_capitulo_em_pasta_e_volume_juntos(self):
        pagina(SERIE_C / "Chapter 5" / "01.jpg")                         # cap. 5 em pasta + volumes .cbz
        r = imp.resumo_serie(SERIE_C, BIB)
        self.assertEqual((r["formato"], r["importavel"], r["capitulos"]), ("misto", True, 5))
        pagina(SERIE_C / "Chapter 4" / "01.jpg")                         # o cap. 4 tambem esta no v02
        r = imp.resumo_serie(SERIE_C, BIB)
        self.assertFalse(r["importavel"])
        self.assertEqual(r["repetidos"], ["Chapter 4 = Chapter 004 (v02)"])
        with self.assertRaises(ValueError):
            imp.fontes_da_serie(SERIE_C)

    def test_faixas(self):
        self.assertEqual(imp.ler_faixas("1-175, 180"), [(1, 175), (180, 180)])
        self.assertEqual(imp.ler_faixas("1 - 5; 7.5"), [(1, 5), (7.5, 7.5)])
        self.assertEqual(imp.ler_faixas("nenhum"), [])
        self.assertEqual(imp._texto_faixas([1, 2, 3, 5, 17.5], [1, 2, 3, 4, 5, 17.5, 18]), "1-3, 5-17.5")


class Explorer(unittest.TestCase):
    """Antes da 1.0, item B (10/11/2026): importar o que voce escolheu no Explorer, so isso."""

    def setUp(self):
        montar_origem()
        montar_cbz()
        montar_pastas_de_volume()
        gravar("config.json", {})
        (caminhos.DADOS / imp.HISTORICO).unlink(missing_ok=True)
        self.down = BASE / "Downloads"
        self.down.mkdir(parents=True, exist_ok=True)

    def test_cbz_escolhidos_entram_sozinhos(self):
        # dois volumes da Serie C escolhidos de tres; o terceiro (e o resto da pasta) nao entram
        escolhidos = [SERIE_C / "Serie C v02 (Marca) (Grupo).cbz"]
        a = imp.analisar_arquivos([str(f) for f in escolhidos], BIB)
        (sr,) = a["series"]
        self.assertEqual((sr["so"], sr["capitulos"], sr["titulo"]), (["Serie C v02 (Marca) (Grupo).cbz"], 2, "Serie C"))
        pv = imp.previa(sr["caminho"], BIB, so=sr["so"])
        self.assertEqual([c["destino"] for c in pv["capitulos"]], ["Chapter 003", "Chapter 004"])
        reg = imp.importar_serie(sr["caminho"], BIB, so=sr["so"])
        self.assertEqual(len(reg["capitulos"]), 2)
        self.assertTrue((SERIE_C / "Serie C v02 (Marca) (Grupo).cbz").exists())     # o escolhido continua la

    def test_cbz_soltos_de_series_diferentes(self):
        import shutil as sh
        for f in ("Serie C v01 (Marca) (Grupo).cbz", "Serie C v02 (Marca) (Grupo).cbz"):
            sh.copy(SERIE_C / f, self.down / f)
        sh.copy(ORIGEM / "Serie B" / "Serie B v01.cbz", self.down / "Outra Serie v01.cbz")
        a = imp.analisar_arquivos([str(self.down / "Serie C v01 (Marca) (Grupo).cbz"),
                                   str(self.down / "Outra Serie v01.cbz")], BIB)
        self.assertEqual([(s["titulo"], s["so"]) for s in a["series"]],
                         [("Outra Serie", ["Outra Serie v01.cbz"]), ("Serie C", ["Serie C v01 (Marca) (Grupo).cbz"])])
        with self.assertRaises(ValueError):
            imp.analisar_arquivos([str(self.down)], BIB)                          # pasta nao e .cbz

    def test_pasta_de_um_capitulo_so(self):
        a = imp.analisar(ORIGEM / "Serie A" / "Chapter 2", BIB)
        (sr,) = a["series"]
        self.assertEqual((Path(sr["caminho"]).name, sr["so"], sr["capitulos"], sr["titulo"]), ("Serie A", ["Chapter 2"], 1, "Serie A"))
        a = imp.analisar(ORIGEM / "Serie A" / "Volume 01" / "Chapter 3", BIB)
        self.assertEqual(a["series"][0]["so"], ["Volume 01/Chapter 3"])
        reg = imp.importar_serie(sr["caminho"], BIB, so=sr["so"])
        self.assertEqual([c["destino"] for c in reg["capitulos"]], ["Chapter 002"])
        self.assertTrue((ORIGEM / "Serie A" / "Chapter 1").exists())               # os outros ficam

    def test_pasta_de_volume_solta_em_downloads(self):
        import shutil as sh
        sh.copytree(SERIE_E / "Serie E v01", self.down / "Serie E v01")
        (sr,) = imp.analisar(self.down / "Serie E v01", BIB)["series"]
        self.assertEqual((sr["titulo"], sr["so"], sr["capitulos"]), ("Serie E", ["Serie E v01"], 2))
        # volume pelo 'c001' das paginas numa pasta de nome generico: o nome vem da pasta de cima
        sh.copytree(SERIE_E / "Serie E v02", self.down / "Serie E v02" / "jpeg")
        (x,) = imp.analisar(self.down / "Serie E v02" / "jpeg", BIB)["series"]
        self.assertEqual((x["titulo"], x["so"], x["capitulos"]), ("Serie E", ["jpeg"], 1))
        imp.importar_serie(sr["caminho"], BIB, so=sr["so"])
        self.assertEqual(len(imp.imagens(self.down / "Serie E v01")), 3)          # nada sai de Downloads

    def test_nunca_apaga_os_originais(self):
        escolhidos = ["Serie C v01 (Marca) (Grupo).cbz", "Serie C v02 (Marca) (Grupo).cbz"]
        reg = imp.importar_serie(SERIE_C, BIB, so=escolhidos)
        imp.guardar_historico([reg])
        self.assertEqual(len(reg["capitulos"]), 4)
        self.assertTrue(all((SERIE_C / f).exists() for f in escolhidos))
        # Desfazer: tira da biblioteca e nao devolve nada para a origem (o original nunca saiu)
        imp.desfazer_ultima()
        self.assertFalse((BIB / "Serie C").exists())
        self.assertEqual(sorted(f.name for f in SERIE_C.iterdir()), sorted(escolhidos + ["Serie C v03 (Marca) (Grupo).cbz"]))

    def test_pasta_de_capitulo_sem_apagar(self):
        reg = imp.importar_serie(ORIGEM / "Serie A", BIB, so=["Chapter 1"])
        self.assertEqual(len(reg["capitulos"]), 1)
        self.assertEqual(len(imp.imagens(ORIGEM / "Serie A" / "Chapter 1")), 3)



class Deteccao(unittest.TestCase):
    """4d (12/11/2026): volume ou capitulos lendo os arquivos (capa colorida + sumario)."""

    def setUp(self):
        montar_origem()
        montar_cbz()
        montar_pastas_de_volume()
        gravar("config.json", {})
        self.original = imp.PAGINAS_DE_VOLUME
        self.com_paginas = set()            # quais arquivos 'tem' capa e sumario
        self.lidos = []

        def falso(arq, membros, ler, ler_pagina, ler_ocr=None):
            if not ler:
                return None
            self.lidos.append(Path(arq).name)
            return Path(arq).name in self.com_paginas
        imp.PAGINAS_DE_VOLUME = falso

    def tearDown(self):
        imp.PAGINAS_DE_VOLUME = self.original

    def test_cbz_com_capa_e_sumario_e_volume_sem_e_capitulos(self):
        self.com_paginas = {"Serie C v01 (Marca) (Grupo).cbz"}
        us = {u["id"]: u for u in imp.unidades_da_serie(SERIE_C, detectar="ler")}
        self.assertEqual(us["Serie C v01 (Marca) (Grupo).cbz"]["formato"], "volume")
        self.assertEqual(us["Serie C v02 (Marca) (Grupo).cbz"]["formato"], "capitulo")
        # o .cbz de capitulos e separado pelo 'c001' e conta quantos tem dentro
        fontes, _, _ = imp.fontes_da_serie(SERIE_C, classes={}, detectar="ler")
        do_v02 = [f for f in fontes if f["unidade"] == "Serie C v02 (Marca) (Grupo).cbz"]
        self.assertEqual([f["destino"] for f in do_v02], ["Chapter 004"])
        self.assertTrue(all(f["formato_origem"] == "capitulo" for f in do_v02))
        # so volume vira divisao 'Volume importado'
        pv = imp.previa(SERIE_C, BIB)
        self.assertEqual([d["volume"] for d in pv["divisao"]], [1])

    def test_pasta_de_capitulo_nao_e_lida(self):
        imp.unidades_da_serie(ORIGEM / "Serie A", detectar="ler")
        self.assertEqual(self.lidos, [])                     # capitulo solto: nem le (rapido)

    def test_pasta_de_volume_com_e_sem_capa_e_sumario(self):
        self.com_paginas = {"Serie E v01"}
        us = {u["id"]: u for u in imp.unidades_da_serie(SERIE_E, detectar="ler")}
        self.assertEqual((us["Serie E v01"]["formato"], us["Serie E v02"]["formato"]), ("volume", "capitulo"))
        self.assertTrue(us["Serie E v02"].get("varios"))     # o numero vem do 'c003' das paginas, nao do nome
        self.com_paginas = set()
        us = {u["id"]: u for u in imp.unidades_da_serie(SERIE_E, detectar="ler")}
        self.assertTrue(us["Serie E v01"].get("varios"))     # c001 e c002 na mesma pasta: separa pelo numero
        fontes, _, _ = imp.fontes_da_serie(SERIE_E, detectar="ler")
        self.assertEqual([f["destino"] for f in fontes], ["Chapter 001", "Chapter 002", "Chapter 003"])

    def test_sem_ler_fica_o_palpite(self):
        us = imp.unidades_da_serie(SERIE_C, detectar="cache")
        self.assertTrue(all(u["formato"] == "volume" for u in us))
        self.assertEqual(self.lidos, [])

    def test_selo_de_onde_vieram(self):
        reg = {"Chapter 001": {"arquivo": ["x.cbz"], "formato_origem": "volume", "oficial": True},
               "Chapter 002": {"formato_origem": "capitulo", "oficial": False}}
        r = imp.resumo_formato(reg, [("Chapter 001", 1.0), ("Chapter 002", 2.0), ("Chapter 003", 3.0)])
        self.assertEqual((r["de_volume"], r["soltos"]), (1, 1))      # o cap. 3 nao foi importado: nao conta



class MarcacaoFalsa:
    """Uma extensao de marcacao de mentira, so para conferir os encaixes (com marca 'conferido')."""
    FONTE = {"id": "falsa", "nome": "Falsa"}
    aplicado = []

    def opcoes(self):
        return [{"valor": "v", "rotulo": "Volume", "formato": "volume", "marcas": {"conferido": True}},
                {"valor": "x", "rotulo": "Volume de fora", "formato": "volume", "marcas": {"conferido": False}},
                {"valor": "c", "rotulo": "Capítulos", "formato": "capitulo", "marcas": {"conferido": False}}]

    def marcas_padrao(self, formato, nome):
        return {"conferido": formato == "volume"}

    def campo_faixa(self):
        return {"rotulo": "Conferidos por faixa", "marca": "conferido"}

    def entra_na_divisao(self, marcas):
        return marcas.get("conferido") is not False

    def selo(self, registro, capitulos):
        return {"texto": f"{len(capitulos)} caps", "cls": "b-alta"}

    def menu(self, registro, capitulos):
        return {"texto": "Marcar", "valor": "1"}

    def aplicar(self, pasta, resposta):
        self.aplicado.append((pasta.name, resposta))
        return {"mensagem": "feito"}

    def tag_cbz(self, volume, registros, eua, contexto):
        return "Tag da extensao"


class Encaixes(unittest.TestCase):
    """12/11/2026: uma extensao de marcacao acrescenta marcas e opcoes; sem ela, a base so tem o formato."""

    def setUp(self):
        montar_origem()
        montar_cbz()
        montar_pastas_de_volume()
        gravar("config.json", {"biblioteca": str(BIB), "usar_biblioteca": True, "busca_intervalo": 0})
        (caminhos.DADOS / imp.HISTORICO).unlink(missing_ok=True)
        self.antes = imp.marcacao
        ext = MarcacaoFalsa()
        imp.marcacao = lambda: ext

    def tearDown(self):
        imp.marcacao = self.antes

    @classmethod
    def setUpClass(cls):
        from apoio import ligar_painel
        cls.servidor, cls.url = ligar_painel()

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()

    def titulo(self, nome):
        from apoio import get_json
        return next(x for x in get_json(self.url + "/api/dados")["titulos"] if x["titulo"] == nome)

    def marcar(self, titulo, resposta):
        from apoio import post_json
        return post_json(self.url + "/api/biblioteca/marcacao", {"titulo": titulo, "resposta": resposta})

    def test_opcoes_marcas_e_divisao(self):
        classes = {"Serie E v01": {"marcas": {"conferido": False}}}
        pv = imp.previa(SERIE_E, BIB, classes=classes)
        self.assertEqual([o["valor"] for o in pv["opcoes"]], ["v", "x", "c"])
        self.assertEqual(pv["campo_faixa"]["marca"], "conferido")
        self.assertEqual([d["volume"] for d in pv["divisao"]], [2])          # o de fora nao mexe na divisao
        self.assertEqual(pv["fora_da_divisao"], ["Serie E v01"])
        self.assertEqual({u["id"]: u["opcao"] for u in pv["unidades"]}, {"Serie E v01": "x", "Serie E v02": "v"})
        imp.importar_serie(SERIE_E, BIB, classes=classes)
        s = imp.ler_serie(BIB / "Serie E")
        self.assertEqual(s["divisao"]["volumes"], {"2": [3, 3]})
        self.assertEqual((s["capitulos"]["Chapter 001"]["conferido"], s["capitulos"]["Chapter 003"]["conferido"]), (False, True))

    def test_selo_menu_aplicar_e_tag(self):
        import metadados
        imp.importar_serie(SERIE_E, BIB)
        t = self.titulo("Serie E")
        self.assertEqual((t["selo_extra"]["texto"], t["menu_extra"]["texto"]), ("3 caps", "Marcar"))
        r = self.marcar("Serie E", "1-2")
        self.assertEqual((r["ok"], r["mensagem"]), (True, "feito"))
        self.assertEqual(MarcacaoFalsa.aplicado[-1], ("Serie E", "1-2"))
        self.assertEqual(metadados.tag_extra(1, [{}]), "Tag da extensao")

    def test_sem_extensao_nada_disso(self):
        import metadados
        imp.marcacao = self.antes
        imp.importar_serie(SERIE_E, BIB)
        t = self.titulo("Serie E")
        self.assertNotIn("selo_extra", t)
        self.assertNotIn("menu_extra", t)
        r = self.marcar("Serie E", "1-2")
        self.assertFalse(r["ok"])
        self.assertIsNone(metadados.tag_extra(1, [{"arquivo": ["x (Marca).cbz"]}]))


if __name__ == "__main__":
    unittest.main()
