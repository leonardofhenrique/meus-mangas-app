"""0.8: Organizar em volumes (pastas 'Titulo - Volume XX', paginas seguidas, capa, incompletos, reorganizar)."""
import shutil
import unittest
from pathlib import Path

from PIL import Image

from apoio import TMP, p
import importacao as imp
import organizar as org

BASE = TMP / "organizar"
T = "Serie O"


def pagina(caminho, tom=128):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    Image.new("L", (40, 60), tom).save(caminho, "JPEG")


class Organizar(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(BASE, ignore_errors=True)
        self.tdir = BASE / T
        paginas = {1: 3, 2: 2, 3: 2, 4: 2, 5: 3, 6: 2}
        for n, q in paginas.items():
            for i in range(q):
                pagina(self.tdir / f"Chapter {n:03d}" / f"{i:03d}.jpg", 10 * n + i)
        self.capa = BASE / "capa_vol2.jpg"
        Image.new("L", (40, 60), 250).save(self.capa, "JPEG")
        serie = imp.nova_serie(T, {"volumes": {"1": [1, 3], "2": [4, 5], "3": [6, 7]},
                                   "origem_volumes": {"1": "Volume importado", "2": "MangaDex", "3": "MangaDex"}})
        for n in range(1, 7):
            serie["capitulos"][f"Chapter {n:03d}"] = {"origem": "x", "paginas": paginas[n],
                                                      **({"arquivo": ["Serie O v01.cbz"]} if n <= 3 else {})}
        imp.salvar_serie(self.tdir, serie)

    def plano(self):
        return org.planejar(self.tdir, T, imp.ler_serie(self.tdir)["divisao"],
                            lambda v: self.capa if v in (2, 3) else None)

    def test_plano(self):
        pl = self.plano()
        v1, v2, v3 = pl["volumes"]
        self.assertEqual((v1["completo"], v1["capa"], v1["capitulos"]), (True, "do volume", ["Chapter 001", "Chapter 002", "Chapter 003"]))
        self.assertEqual((v2["completo"], v2["capa"]), (True, "capa oficial"))
        self.assertEqual((v3["completo"], v3["faltando"], v3["motivos"]), (False, [7], ["faltam os caps. 7"]))
        self.assertEqual((pl["soltos"], pl["fora_do_lugar"]), ([], []))

    def test_organiza_numera_e_poe_a_capa(self):
        r = org.organizar(self.tdir, T, self.plano())
        self.assertEqual((r["volumes"], r["capitulos"], r["capas"]), ([1, 2], 5, [2]))
        v1, v2 = self.tdir / f"{T} - Volume 01", self.tdir / f"{T} - Volume 02"
        self.assertEqual(sorted(d.name for d in v1.iterdir()), ["Chapter 001", "Chapter 002", "Chapter 003"])
        # paginas seguidas no volume: cap. 1 = 000-002, cap. 2 = 003-004, cap. 3 = 005-006
        self.assertEqual([f.name for f in imp.imagens(v1 / "Chapter 002")], ["003.jpg", "004.jpg"])
        self.assertEqual([f.name for f in imp.imagens(v1 / "Chapter 003")], ["005.jpg", "006.jpg"])
        # vol. 2 (capitulos avulsos): a capa oficial vira a 000 do 1o capitulo; a ordem das paginas se mantem
        self.assertEqual((v2 / "Chapter 004" / "000.jpg").read_bytes(), self.capa.read_bytes())
        self.assertEqual([f.name for f in imp.imagens(v2 / "Chapter 004")], ["000.jpg", "001.jpg", "002.jpg"])
        with Image.open(v2 / "Chapter 004" / "001.jpg") as im:
            self.assertAlmostEqual(im.getpixel((5, 5)), 40, delta=3)          # era a 000 do cap. 4
        self.assertEqual(imp.ler_serie(self.tdir)["capitulos"]["Chapter 004"]["paginas"], 3)
        # vol. 3 incompleto (falta o 7): fica solto
        self.assertTrue((self.tdir / "Chapter 006").is_dir())
        # a importacao enxerga os capitulos dentro das pastas de volume (para achar repetidos)
        self.assertEqual(len(imp.capitulos_na_biblioteca(self.tdir)), 6)
        # o painel le as pastas 'Titulo - Volume XX'
        caps = p.capitulos_da_pasta(self.tdir)
        self.assertEqual({c["pasta_volume"] for c in caps}, {f"{T} - Volume 01", f"{T} - Volume 02", None})

    def test_incompleto_so_com_a_segunda_confirmacao(self):
        r = org.organizar(self.tdir, T, self.plano(), incluir_incompletos=True)
        self.assertEqual(r["volumes"], [1, 2, 3])
        self.assertTrue((self.tdir / f"{T} - Volume 03" / "Chapter 006" / "000.jpg").is_file())

    def test_reorganizar_quando_a_divisao_muda(self):
        org.organizar(self.tdir, T, self.plano())
        s = imp.ler_serie(self.tdir)
        s["divisao"]["volumes"].update({"1": [1, 2], "2": [3, 5]})        # o cap. 3 passou para o vol. 2
        imp.salvar_serie(self.tdir, s)
        pl = self.plano()
        self.assertEqual(pl["fora_do_lugar"], ["Chapter 003"])
        org.organizar(self.tdir, T, pl)
        v2 = self.tdir / f"{T} - Volume 02"
        self.assertEqual(sorted(d.name for d in v2.iterdir()), ["Chapter 003", "Chapter 004", "Chapter 005"])
        self.assertFalse((self.tdir / f"{T} - Volume 01" / "Chapter 003").exists())
        # o vol. 2 agora tem cap. 3 vindo de volume: nao recebe capa oficial; a capa posta antes saiu
        total = sum(len(imp.imagens(c)) for c in v2.iterdir())
        self.assertEqual(total, 2 + 2 + 3)
        self.assertNotIn("2", imp.ler_serie(self.tdir)["organizacao"]["capas_inseridas"])

    def test_pasta_de_volume(self):
        for nome, v in (("Volume 05", 5), ("Serie O - Volume 12", 12), ("Chapter 005", None), ("Volumes extras", None)):
            self.assertEqual(imp.numero_pasta_volume(nome), v, nome)


class GerarCbz(unittest.TestCase):
    def setUp(self):
        Organizar.setUp(self)
        org.organizar(self.tdir, T, org.planejar(self.tdir, T, imp.ler_serie(self.tdir)["divisao"],
                                                 lambda v: self.capa if v == 2 else None), incluir_incompletos=True)
        self.raiz = BASE / "CBZ"

    def test_gera_um_volume(self):
        import zipfile
        import gerar_cbz as g
        r = g.gerar_volume(self.tdir, T, 1, self.raiz)
        arq = self.raiz / T / f"{T} - Volume 01.cbz"
        self.assertEqual(r["arquivo"], arq.name)
        with zipfile.ZipFile(arq) as z:
            self.assertEqual(z.namelist(), [f"{k:03d}.jpg" for k in range(7)])      # 3 + 2 + 2 paginas, sem repetir
            self.assertTrue(all(i.compress_type == zipfile.ZIP_STORED for i in z.infolist()))
            self.assertEqual(z.read("000.jpg"), (self.tdir / f"{T} - Volume 01" / "Chapter 001" / "000.jpg").read_bytes())
        self.assertFalse(arq.with_name(arq.name + ".tmp").exists())

    def test_metadados_entram_no_cbz(self):
        import zipfile
        import gerar_cbz as g
        g.gerar_volume(self.tdir, T, 2, self.raiz, lambda v, pags: {"ComicInfo.xml": "<ComicInfo/>", "comentario": "{}"})
        with zipfile.ZipFile(self.raiz / T / f"{T} - Volume 02.cbz") as z:
            self.assertEqual((z.read("ComicInfo.xml"), z.comment), (b"<ComicInfo/>", b"{}"))
            self.assertEqual(z.read("000.jpg"), self.capa.read_bytes())               # a capa oficial e a 1a pagina

    def test_varios_em_segundo_plano_registra_no_serie_json(self):
        import gerar_cbz as g
        e = g.gerar_varios(self.tdir, T, [1, 2, 9], self.raiz)
        self.assertEqual((e["gerados"], e["rodando"]), ([1, 2], False))
        self.assertEqual(len(e["erros"]), 1)                                          # o vol. 9 nao existe
        cbz = imp.ler_serie(self.tdir)["cbz"]
        self.assertEqual(sorted(cbz), ["1", "2"])
        self.assertEqual(cbz["1"]["paginas"], 7)
        # a assinatura muda se uma pagina mudar (base da marca 'cbz desatualizado')
        antes = g.assinatura(g.paginas_do_volume(self.tdir / f"{T} - Volume 01"))
        (self.tdir / f"{T} - Volume 01" / "Chapter 002" / "003.jpg").write_bytes(b"outra")
        self.assertNotEqual(antes, g.assinatura(g.paginas_do_volume(self.tdir / f"{T} - Volume 01")))

    def test_cbz_antigo_so_some_quando_o_novo_fica_pronto(self):
        import gerar_cbz as g
        arq = g.caminho_cbz(self.raiz, T, 1)
        arq.parent.mkdir(parents=True)
        arq.write_bytes(b"antigo")
        original = g.paginas_do_volume
        g.paginas_do_volume = lambda pasta: original(pasta) + [("x", Path(pasta) / "nao-existe.jpg")]
        try:
            with self.assertRaises(Exception):
                g.gerar_volume(self.tdir, T, 1, self.raiz)
        finally:
            g.paginas_do_volume = original
        self.assertEqual(arq.read_bytes(), b"antigo")
        self.assertFalse(arq.with_name(arq.name + ".tmp").exists())


class Metadados(unittest.TestCase):
    def test_do_mangadex(self):
        import metadados as m
        d = {"attributes": {"originalLanguage": "ja", "title": {"en": "Serie Exemplo"},
                            "altTitles": [{"ja-ro": "Shirizu Reibun"}, {"ja": "シリーズ"}],
                            "tags": [{"attributes": {"group": "genre", "name": {"en": "Fantasy"}}},
                                     {"attributes": {"group": "theme", "name": {"en": "Isekai"}}},
                                     {"attributes": {"group": "genre", "name": {"en": "Action"}}}]},
             "relationships": [{"type": "artist", "attributes": {"name": "Desenhista A"}},
                               {"type": "author", "attributes": {"name": "Autor B"}}]}
        r = m.do_mangadex(d)
        self.assertEqual((r["titulo_en"], r["romaji"], r["desenhistas"], r["generos"]),
                         ("Serie Exemplo", "Shirizu Reibun", ["Desenhista A"], ["Action", "Fantasy"]))

    def test_sem_tag_extra_na_base(self):
        import metadados as m
        # tag a mais no .cbz so com uma extensao de marcacao (12/11/2026); a base nao poe nenhuma
        self.assertIsNone(m.tag_extra(5, [{"arquivo": ["Serie v05 (Marca).cbz"]}], 14, {"titulo": "x"}))

    def test_comicinfo_e_comicbookinfo(self):
        import json
        import xml.etree.ElementTree as ET
        import metadados as m
        info = {"situacao": "completa", "lancamentos": {"eua": {"editora": "J-Novel Club", "volumes": 24},
                                                         "japao": {"editora": "Overlap", "volumes": 26}}}
        md = {"mangadex": "abc", "titulo_en": "Serie Exemplo", "desenhistas": ["Desenhista A"], "generos": ["Action", "Fantasy"]}
        r = m.montar("Serie Exemplo", 25, [74.0, 75.0, 76.5], [{}] * 3, 160, info, md)
        x = ET.fromstring(r["ComicInfo.xml"].split("\n", 1)[1])
        self.assertEqual({e.tag: e.text for e in x}["Title"], "Serie Exemplo - Volume 25")
        campos = {e.tag: e.text for e in x}
        self.assertEqual((campos["Series"], campos["Number"], campos["Publisher"], campos["Penciller"], campos["Summary"]),
                         ("Serie Exemplo", "25", "Overlap", "Desenhista A", "Capítulos 74–76.5"))   # vol. 25 nao saiu nos EUA
        self.assertEqual(campos["Tags"], "Action, Fantasy, Completa, Mangas")
        cbi = json.loads(r["comentario"])["ComicBookInfo/1.0"]
        self.assertEqual((cbi["publisher"], cbi["volume"], cbi["credits"][0]["person"], cbi["language"]), ("Overlap", 25, "Desenhista A", "en"))
        r = m.montar("Serie Exemplo", 3, [8.0], [{}], 30, info, md)
        self.assertIn("<Publisher>J-Novel Club</Publisher>", r["ComicInfo.xml"])          # saiu nos EUA: a americana


class Desatualizado(unittest.TestCase):
    def setUp(self):
        GerarCbz.setUp(self)

    def test_paginas_e_metadados(self):
        import gerar_cbz as g
        import metadados as m
        md = {"mangadex": "x", "titulo_en": "Serie O", "desenhistas": ["Fulano"], "generos": ["Action"]}
        info = p.ler_json("info_series.json").get(T) or {}
        r = g.gerar_volume(self.tdir, T, 1, self.raiz, p.metadados_do_volume(self.tdir, T, md))   # o mesmo que o painel usa
        self.assertEqual(p.cbz_desatualizado(self.tdir, T, 1, r, info, md), [])
        self.assertEqual(p.cbz_desatualizado(self.tdir, T, 1, r, info, {**md, "desenhistas": ["Outro"]}),
                         ["os metadados mudaram (desenhista)"])
        (self.tdir / f"{T} - Volume 01" / "Chapter 002" / "003.jpg").write_bytes(b"outra")
        self.assertEqual(p.cbz_desatualizado(self.tdir, T, 1, r, info, md)[0], "as páginas do volume mudaram")


if __name__ == "__main__":
    unittest.main()
