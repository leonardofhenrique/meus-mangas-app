"""Volumes sem o numero do capitulo: separar pelo sumario (OCR simulado) e a divisao 'Volume importado'."""
import shutil
import subprocess
import unittest
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from apoio import TMP, caminhos, gravar
import importacao as imp
import sumario
from test_6_importacao import bytes_de

BASE = TMP / "sumario"
ORIGEM = BASE / "origem" / "Serie S (Marca) (Grupo)"
BIB = BASE / "biblioteca"


def w(t, x, y, h=20):
    return {"t": t, "x": x, "y": y, "w": 10 * len(t), "h": h}


def linha(y, *ts):
    return [w(t, 100 + 120 * i, y) for i, t in enumerate(ts)]


def paginas_falsas(n):
    """Paginas JPEG diferentes umas das outras (o OCR simulado reconhece pelos bytes), com
    'desenho' (ruido): pagina lisa seria tomada por transicao."""
    return [bytes_de(Image.effect_noise((60, 90), 80).point(lambda x, i=i: (x + i * 7) % 256), "JPEG", quality=95)
            for i in range(n)]


class OCRFalso:
    """OCR de mentira: devolve as palavras combinadas para cada pagina."""

    def __init__(self, paginas, palavras):
        self.por_bytes = {p: palavras.get(i, []) for i, p in enumerate(paginas)}
        self.chamadas = 0

    def __call__(self, imagens, escala=1):
        self.chamadas += 1
        return [self.por_bytes.get(b, []) for b in imagens]


def cenario():
    """60 paginas; sumario na 3; cap. 25 sem numero de pagina (titulo na 4); cap. 26 impresso 41
    mas no arquivo esta na 39 (o arquivo tem 2 paginas a menos); cap. 27 impresso 50, sem titulo, com
    'END' do 26 na 47; cap. 28 impresso 55, sem nada: sumario + a diferenca medida (-2) = 53."""
    pags = paginas_falsas(60)
    palavras = {
        3: [w("CONTENTS", 300, 20, 40)] + linha(100, "Summon", "25:", "[Match]") + linha(200, "Summon", "26:", "[Art]", "41")
        + linha(300, "Summon", "27:", "[Use]", ".50") + linha(400, "Summon", "28:", "[Dragon]", "55") + linha(500, "Afterword", "58"),
        4: linha(900, "Summon", "25:", "[Match]"),
        39: linha(900, "Summon", "26:", "[Art]"),
        47: linha(900, "Summon", "26:", "END"),
    }
    return pags, palavras


class LerSumario(unittest.TestCase):
    def test_le_capitulos_e_paginas(self):
        _, palavras = cenario()
        itens = sumario.ler_sumario(palavras[3])
        self.assertEqual([(i["cap"], i["pagina"]) for i in itens],
                         [(25.0, None), (26.0, 41), (27.0, 50), (28.0, 55), (None, 58)])

    def test_numero_do_capitulo_nao_e_pagina(self):
        # 'Summon 25:' sem pagina no fim da linha: nao pode virar pagina 25
        self.assertIsNone(sumario.ler_sumario(linha(10, "Summon", "25:", "[Match]"))[0]["pagina"])

    def test_ocr_le_1_como_I(self):
        self.assertEqual(sumario.ler_sumario(linha(10, "Summon", "34:", "[Malice]", "Ill"))[0]["pagina"], 111)

    def test_divide_pelo_titulo_fim_e_sumario(self):
        pags, palavras = cenario()
        r = sumario.dividir(pags, OCRFalso(pags, palavras))
        self.assertEqual([(c["n"], c["inicio"], c["como"]) for c in r["capitulos"]],
                         [(25.0, 4, "título"), (26.0, 39, "título"), (27.0, 48, "fim do anterior"), (28.0, 53, "sumário")])
        self.assertEqual(r["pagina_sumario"], 3)

    def test_sem_sumario(self):
        pags = paginas_falsas(20)
        r = sumario.dividir(pags, OCRFalso(pags, {}))
        self.assertIn("sem_sumario", r)


class ImportarPeloSumario(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(BASE, ignore_errors=True)
        ORIGEM.mkdir(parents=True)
        BIB.mkdir(parents=True)
        gravar("config.json", {})
        for f in (imp.HISTORICO, sumario.CACHE):
            (caminhos.DADOS / f).unlink(missing_ok=True)
        self.pags, palavras = cenario()
        self.arq = ORIGEM / "Serie S v05 (Marca).cbz"
        with zipfile.ZipFile(self.arq, "w") as z:
            for i, p in enumerate(self.pags):
                z.writestr(f"page-{i:03d}.jpg", p)
        self.ocr = OCRFalso(self.pags, palavras)
        self.original = sumario.ocr
        sumario.ocr = self.ocr


    def tearDown(self):
        sumario.ocr = self.original


    def test_lista_avisa_que_a_previa_le_o_sumario(self):
        r = imp.resumo_serie(ORIGEM, BIB)
        self.assertEqual((r["capitulos"], r["volumes_sem_numero"], r["importavel"]), (0, [self.arq.name], True))
        self.assertEqual(self.ocr.chamadas, 0)               # a lista nao roda o OCR (lento)

    def test_previa_le_uma_vez_e_guarda(self):
        pv = imp.previa(ORIGEM, BIB, {"volumes": {"5": [25, 27]}})
        self.assertEqual([(c["destino"], c["paginas"], c["como"]) for c in pv["capitulos"]],
                         [("Chapter 025", 39, "título"), ("Chapter 026", 9, "título"),
                          ("Chapter 027", 5, "fim do anterior"), ("Chapter 028", 7, "sumário")])
        self.assertEqual(pv["divisao"], [{"volume": 5, "novo": [25, 28], "antes": [25, 27], "igual": False}])
        chamadas = self.ocr.chamadas
        imp.previa(ORIGEM, BIB)
        self.assertEqual(self.ocr.chamadas, chamadas)        # segunda vez: do dados/sumarios.json

    def test_ajustar_uma_pagina(self):
        imp.previa(ORIGEM, BIB)
        sumario.ajustar(self.arq, 28, -1)
        pv = imp.previa(ORIGEM, BIB)
        c = pv["capitulos"][3]
        self.assertEqual((c["inicio"], c["como"], c["paginas"]), (52, "ajustado por você", 8))
        with self.assertRaises(ValueError):
            sumario.ajustar(self.arq, 26, -100)

    def test_importa_com_divisao_volume_importado_e_desfaz(self):
        imp.previa(ORIGEM, BIB)
        reg = imp.importar_serie(ORIGEM, BIB, None, {"volumes": {"4": [20, 24], "5": [25, 27]},
                                                     "origem_volumes": {"4": "MangaDex", "5": "Estimativa"}})
        imp.guardar_historico([reg])
        dest = BIB / "Serie S"
        self.assertEqual(sorted(d.name for d in dest.iterdir() if d.is_dir()),
                         ["Chapter 025", "Chapter 026", "Chapter 027", "Chapter 028"])
        self.assertEqual(sum(len(imp.imagens(d)) for d in dest.iterdir() if d.is_dir()), 60)
        self.assertTrue(self.arq.exists())                   # o .cbz original continua (nunca e apagado)
        div = imp.ler_serie(dest)["divisao"]
        self.assertEqual(div["volumes"], {"4": [20, 24], "5": [25, 28]})
        self.assertEqual(div["origem_volumes"]["5"], "Volume importado")
        self.assertEqual(div["origem_volumes"]["4"], "MangaDex")
        imp.desfazer_ultima()
        self.assertFalse(dest.exists())                      # titulo criado pela importacao some


class DivisaoDosVolumesComNumero(unittest.TestCase):
    """Volumes com 'c001' nas paginas tambem viram 'Volume importado'."""

    def test_cap_em_dois_volumes_fica_no_primeiro(self):
        from test_6_importacao import SERIE_C, montar_cbz, montar_origem, BIB as BIB6
        montar_origem()
        montar_cbz()
        gravar("config.json", {})
        reg = imp.importar_serie(SERIE_C, BIB6)
        div = imp.ler_serie(BIB6 / "Serie C")["divisao"]
        self.assertEqual(div["volumes"], {"1": [1, 3], "2": [4, 4]})
        self.assertTrue(all(o == "Volume importado" for o in div["origem_volumes"].values()))
        self.assertEqual(reg["volumes_divisao"], [1, 2])


class FaixaDoVolume(unittest.TestCase):
    def test_x5_nas_pontas_mantem_a_sua(self):
        self.assertEqual(imp.faixa_do_volume(14.0, 18.0, [14, 18.5]), [14, 18.5])
        self.assertEqual(imp.faixa_do_volume(36.0, 40.0, [36, 41]), [36, 40])      # mudanca de verdade
        self.assertEqual(imp.faixa_do_volume(25.0, 29.0, None), [25, 29])


class Transicoes(unittest.TestCase):
    def test_cartao_cinza_e_pagina_vazia_sao_transicao(self):
        self.assertTrue(sumario.eh_transicao(bytes_de(Image.new("L", (600, 900), 133), "JPEG")))
        quase_vazia = Image.new("L", (600, 900), 255)
        quase_vazia.paste(Image.effect_noise((150, 150), 80), (200, 300))
        self.assertTrue(sumario.eh_transicao(bytes_de(quase_vazia, "JPEG")))
        self.assertFalse(sumario.eh_transicao(bytes_de(Image.effect_noise((600, 900), 80), "JPEG")))

    def test_pula_transicao_depois_do_end(self):
        cinza = bytes_de(Image.new("L", (60, 90), 133), "JPEG")
        desenho = bytes_de(Image.effect_noise((60, 90), 80), "JPEG")
        pags = [desenho] * 10 + [cinza, cinza] + [desenho] * 10
        caps = [{"n": 1, "inicio": 0, "como": "título"}, {"n": 2, "inicio": 10, "como": "fim do anterior"},
                {"n": 3, "inicio": 18, "como": "título"}]
        sumario.pular_transicoes(caps, lambda i: pags[i], len(pags))
        self.assertEqual([(c["inicio"], c.get("pulou", 0)) for c in caps], [(0, 0), (12, 2), (18, 0)])


class ConfiancaMaxima(unittest.TestCase):
    def test_volume_importado_conta_como_oficial(self):
        import estimativa_paginas as e
        from apoio import p
        self.assertTrue("Volume importado".startswith(p.origens_oficiais()))
        ref = {"volumes": {"1": [1, 5]}, "origem_volumes": {"1": "Volume importado"}}
        self.assertEqual(e.fixos_oficiais(ref), {1: (1.0, 5.0)})


def _tem_ocr_do_windows():
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-Command",
                            "$null=[Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType=WindowsRuntime];"
                            "[Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages.Count"],
                           capture_output=True, text=True, timeout=60)
        return any(t.isdigit() and int(t) > 0 for t in r.stdout.split())
    except Exception:
        return False


@unittest.skipUnless(_tem_ocr_do_windows(), "OCR do Windows nao disponivel")
class OCRDeVerdade(unittest.TestCase):
    def test_le_um_sumario_desenhado(self):
        im = Image.new("L", (900, 700), "white")
        d = ImageDraw.Draw(im)
        try:
            fonte = ImageFont.truetype("arial.ttf", 34)
        except OSError:
            self.skipTest("sem a fonte Arial")
        d.text((330, 40), "CONTENTS", fill="black", font=fonte)
        for i, (cap, pag) in enumerate([("Summon 25: [Symposium Match]", "3"), ("Summon 26: [For the Art]", "41"),
                                        ("Summon 27: [Practical Use]", "67")]):
            d.text((60, 160 + 90 * i), cap, fill="black", font=fonte)
            d.text((760, 160 + 90 * i), pag, fill="black", font=fonte)
        res = sumario.ocr([bytes_de(im, "PNG")], 2)[0]
        itens = sumario.ler_sumario(res)
        self.assertEqual([(i["cap"], i["pagina"]) for i in itens], [(25.0, 3), (26.0, 41), (27.0, 67)])



class PaginasDeVolume(unittest.TestCase):
    """4d: o arquivo e um volume? capa colorida + (100+ paginas, sumario escrito ou lista de capitulos)."""

    def setUp(self):
        import io as _io
        from PIL import Image as _Im
        self.cor = _io.BytesIO()
        _Im.new("RGB", (60, 90), (200, 40, 40)).save(self.cor, "PNG")
        self.pb = _io.BytesIO()
        _Im.new("L", (60, 90), 200).save(self.pb, "PNG")

    def checar(self, nome, n, capa, palavras):
        from apoio import TMP
        arq = TMP / nome
        arq.write_bytes(b"x" * n)                      # so para a chave do cache (nome/tamanho/data)
        membros = [f"p{i:03d}.png" for i in range(n)]
        paginas = {m: (self.cor if (i == 0 and capa) else self.pb).getvalue() for i, m in enumerate(membros)}
        ocr_falso = lambda imgs, escala=1: [[{"t": w} for w in palavras]] + [[] for _ in imgs[1:]]  # noqa: E731
        return sumario.tem_paginas_de_volume(arq, membros, True, paginas.get, ocr_falso)

    def test_regras(self):
        self.assertTrue(self.checar("a.cbz", 160, True, []))                    # capa + tamanho de volume
        self.assertTrue(self.checar("b.cbz", 40, True, ["Contents"]))          # sumario escrito
        self.assertTrue(self.checar("c.cbz", 40, True, ["CHAPTER", "97", "CHAPTER", "98", "Chapter"]))
        self.assertFalse(self.checar("d.cbz", 40, True, ["CHAPTER", "5"]))     # 1a pagina do capitulo
        self.assertFalse(self.checar("e.cbz", 160, False, ["Contents"]))       # sem capa colorida


if __name__ == "__main__":
    unittest.main()
