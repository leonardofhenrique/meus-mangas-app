"""Fontes da internet: liga/desliga e extensoes (item 4b; sem internet)."""
import json
import os
import shutil
import unittest

from apoio import TMP, gravar, ler

import buscar_divisao as bd
import fontes

EXT = TMP / "extensoes_teste"

EXTENSAO = """
FONTE = {"id": "minha", "nome": "Minha Fonte", "descricao": "teste", "termos": "livre", "oficial": True,
         "exemplo_link": "minha.example/serie/..."}

def divisao(titulo, nomes):
    return {"fonte": "Minha Fonte", "volumes": {"1": [1, 5], "2": [6, 10]}, "nomes_recebidos": list(nomes)}

def paginas(titulo, nomes_ja):
    return {"pagina": "Minha Fonte", "paginas_volumes": [[1, 180], [2, 180]]}

def link_serie(link):
    return {"minha": link} if "minha.example" in link else None
"""


class Fontes(unittest.TestCase):
    def setUp(self):
        shutil.rmtree(EXT, ignore_errors=True)
        EXT.mkdir(parents=True)
        os.environ["MEUS_MANGAS_EXTENSOES"] = str(EXT)
        self.cfg = ler("config.json")
        # sem internet: as fontes embutidas ficam desligadas
        gravar("config.json", {**self.cfg, "fontes_desligadas": ["mangadex", "wikipedia", "mangaupdates", "anilist"]})

    def tearDown(self):
        os.environ.pop("MEUS_MANGAS_EXTENSOES", None)
        gravar("config.json", self.cfg)
        shutil.rmtree(EXT, ignore_errors=True)

    def test_sem_extensoes_so_as_embutidas(self):
        os.environ.pop("MEUS_MANGAS_EXTENSOES", None)
        ids = [f["id"] for f in fontes.todas()]
        self.assertEqual(ids, ["mangadex", "wikipedia", "mangaupdates", "anilist"])
        self.assertEqual(fontes.com("divisao"), [])
        self.assertEqual(fontes.oficiais(), ("MangaDex", "Wikipedia"))

    def test_extensao_entra_e_e_usada(self):
        (EXT / "minha.py").write_text(EXTENSAO, encoding="utf-8")
        f = next(x for x in fontes.todas() if x["id"] == "minha")
        self.assertEqual((f["extensao"], f["ligada"], f["capacidades"]), (True, True, ["divisao", "paginas", "link_serie"]))
        self.assertNotIn("Minha Fonte", fontes.oficiais())       # extensao nunca conta como oficial
        r = bd.buscar("Qualquer")                      # so a extensao responde (as embutidas estao desligadas)
        self.assertEqual([x["fonte"] for x in r["fontes"]], ["Outra fonte"])     # o nome nunca aparece
        self.assertEqual(r["sugerida"], "Outra fonte")
        self.assertNotIn("Minha Fonte", str(r))
        self.assertEqual(fontes.com("link_serie")[0].link_serie("https://minha.example/serie/1"), {"minha": "https://minha.example/serie/1"})

    def test_desligar_e_ligar(self):
        (EXT / "minha.py").write_text(EXTENSAO, encoding="utf-8")
        fontes.mudar("minha", False)
        self.assertEqual(fontes.com("divisao"), [])
        self.assertEqual(bd.buscar("Qualquer")["fontes"], [])
        self.assertIn("minha", ler("config.json")["fontes_desligadas"])
        fontes.mudar("minha", True)
        self.assertEqual(len(fontes.com("divisao")), 1)
        with self.assertRaises(ValueError):
            fontes.mudar("nao-existe", False)

    def test_extensao_quebrada_nao_derruba_o_app(self):
        (EXT / "quebrada.py").write_text("isto nao e python (", encoding="utf-8")
        (EXT / "sem_fonte.py").write_text("x = 1", encoding="utf-8")
        (EXT / "teste_algo.py").write_text("raise SystemExit", encoding="utf-8")     # testes nao sao carregados
        self.assertEqual([f["id"] for f in fontes.todas() if f["extensao"]], [])
        erros = fontes.erros_extensoes()
        self.assertEqual(len(erros), 2)
        self.assertTrue(any("sem_fonte.py" in e and "FONTE" in e for e in erros))

    def test_pasta_das_extensoes_na_configuracao(self):
        os.environ.pop("MEUS_MANGAS_EXTENSOES", None)
        fontes.mudar_pasta(str(EXT))
        self.assertEqual(fontes.pasta_extensoes(), EXT)
        fontes.mudar_pasta("")
        self.assertIsNone(fontes.pasta_extensoes())
        with self.assertRaises(ValueError):
            fontes.mudar_pasta(str(EXT / "nao-existe"))

    def test_estimativa_usa_a_fonte_de_paginas(self):
        import estimativa_paginas as e
        (EXT / "minha.py").write_text(EXTENSAO, encoding="utf-8")
        caps = [{"n": float(i), "paginas": 40} for i in range(1, 11)]
        r = e.estimar("Qualquer", caps, {})
        self.assertEqual([list(x) for x in r["paginas_volumes"]], [[1, 180], [2, 180]])
        self.assertTrue(r["volumes"])

    def test_extensao_de_exemplo_da_documentacao(self):
        from apoio import RAIZ
        shutil.copy(RAIZ / "docs" / "extensao_exemplo.py", EXT / "planilha.py")
        linhas = ["titulo;volume;de;ate", "Minha Serie;1;1;5", "Minha Serie;2;6;11"]
        (EXT / "divisoes.csv").write_text("\n".join(linhas) + "\n", encoding="utf-8")
        (ext,) = fontes.com("divisao")
        self.assertEqual(ext.divisao("minha serie", [])["volumes"], {"1": [1.0, 5.0], "2": [6.0, 11.0]})
        self.assertIn("aviso", ext.divisao("Outra", []))



class Etiquetas(unittest.TestCase):
    """Etiquetas de origem (12/11/2026): importacao sem nome de pasta; extensoes nunca pelo nome."""

    def test_origem_visivel(self):
        v = fontes.origem_visivel
        self.assertEqual(v("Volume importado"), "Volume importado")
        self.assertEqual(v("MangaDex"), "MangaDex")
        self.assertEqual(v("Wikipedia + MangaDex"), "Wikipedia + MangaDex")
        self.assertEqual(v("Fonte Qualquer"), "Manual")                   # extensao (ou fonte que saiu)
        self.assertEqual(v("Fonte Qualquer + Wikipedia"), "Wikipedia")
        for g in ("Manual", "Conferida por você", "Estimativa", "Média dos volumes", "Suas pastas"):
            self.assertEqual(v(g), g)
        # rotulo que uma extensao grava na divisao (ORIGENS): aparece como esta so com ela ligada
        self.assertEqual(v("Rotulo da extensao (x)"), "Manual")
        antes = fontes.origens_de_extensoes
        fontes.origens_de_extensoes = lambda: ("Rotulo da extensao",)
        try:
            self.assertEqual(v("Rotulo da extensao (x)"), "Rotulo da extensao (x)")
        finally:
            fontes.origens_de_extensoes = antes
        self.assertEqual(v(None), "")

    def test_nomes_das_sugestoes_e_aprovar(self):
        from apoio import p, gravar, ler
        lista = [{"fonte": "MangaDex", "volumes": {"1": [1, 5]}}, {"fonte": "Fonte X", "volumes": {"1": [1, 5]}},
                 {"fonte": "Fonte Y", "volumes": {}}, {"fonte": "Estimativa por páginas", "volumes": {}}]
        self.assertEqual(p.nomes_das_sugestoes(lista), ["MangaDex", "Outra fonte 1", "Outra fonte 2", "Estimativa por páginas"])
        sug = ler("sugestoes_volumes.json")
        try:
            gravar("sugestoes_volumes.json", {**sug, "Beta Quest": {"fontes": lista, "sugerida": "Fonte X"}})
            p.aprovar("Beta Quest", "Outra fonte 1")
            m = ler("mapa_volumes.json")["Beta Quest"]
            self.assertEqual(m["origem_volumes"], {"1": "Manual"})
            self.assertNotIn("Fonte X", str(m))
            self.assertIn("MangaDex", m["confianca"])                          # confere com a oficial, pelo nome
        finally:
            gravar("sugestoes_volumes.json", sug)


if __name__ == "__main__":
    unittest.main()
