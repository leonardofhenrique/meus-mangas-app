"""Estimativa da divisao pelas paginas dos volumes (sem internet: a fonte de paginas e simulada)."""
import unittest

import apoio  # noqa: F401  (aponta os dados para a pasta de teste)
import estimativa_paginas as e


def caps(*paginas, inicio=1):
    return [{"n": float(i), "paginas": pg} for i, pg in enumerate(paginas, inicio)]


class EdicaoEspecial(unittest.TestCase):
    def test_volume_fora_do_padrao_usa_a_mediana(self):
        # Heavy Knight: vol. 6 com 253 paginas contra ~167 dos vizinhos
        pags = [[1, 170], [2, 165], [3, 168], [4, 167], [5, 166], [6, 253], [7, 169], [8, 171]]
        saida, ajustes = e.ajustar_fora_do_padrao(pags)
        self.assertEqual(ajustes, {6: 253})
        self.assertEqual(dict(saida)[6], 168)
        self.assertEqual(dict(saida)[5], 166)       # os outros nao mudam

    def test_ate_30_por_cento_acima_fica(self):
        pags = [[1, 170], [2, 170], [3, 215], [4, 170], [5, 170]]   # 215 < 1,3 x 170
        self.assertEqual(e.ajustar_fora_do_padrao(pags)[1], {})



class Regras(unittest.TestCase):
    def test_extras_ficam_com_o_capitulo_inteiro(self):
        c = [{"n": 1.0, "paginas": 20}, {"n": 2.0, "paginas": 20}, {"n": 2.5, "paginas": 5}, {"n": 3.0, "paginas": 20}]
        self.assertEqual(e.blocos_de(c), [[1.0, 1.0, 20], [2.0, 2.5, 25], [3.0, 3.0, 20]])

    def test_proporcao_aprendida_dos_volumes_oficiais(self):
        capitulos = caps(*[18] * 50)                       # 5 volumes de 10 caps = 180 pag.
        ref = {"volumes": {str(v): [v * 10 - 9, v * 10] for v in range(1, 6)},
               "origem_volumes": {str(v): "MangaDex" for v in range(1, 6)}}
        r, explica = e.aprender_proporcao(capitulos, ref, [[v, 200] for v in range(1, 6)])
        self.assertAlmostEqual(r, 0.9)
        self.assertIn("site oficial", explica)

    def test_menos_de_4_oficiais_usa_todos_do_mapa(self):
        capitulos = caps(*[18] * 30)
        ref = {"volumes": {"1": [1, 10], "2": [11, 20], "3": [21, 30]},
               "origem_volumes": {"1": "MangaDex", "2": "Manual", "3": "Manual"}}
        r, explica = e.aprender_proporcao(capitulos, ref, [[1, 200], [2, 200], [3, 200]])
        self.assertAlmostEqual(r, 0.9)
        self.assertIn("volumes do mapa", explica)

    def test_sem_volumes_para_medir_usa_o_padrao(self):
        r, explica = e.aprender_proporcao(caps(20, 20), {"volumes": {}}, [[1, 200]])
        self.assertEqual(r, e.PADRAO)
        self.assertIn("padrão", explica)

    def test_nunca_passa_de_100_por_cento(self):
        blocos = e.blocos_de(caps(*[30] * 40))
        pags = [[v, 200] for v in range(1, 6)]
        novos, ocupacao, _ = e.dividir(blocos, pags, 1, 1.0)
        self.assertTrue(novos)
        self.assertTrue(all(o <= 1.0 for o in ocupacao.values()), ocupacao)

    def test_corte_pela_soma_acumulada(self):
        blocos = e.blocos_de(caps(*[20] * 40))
        novos, ocupacao, _ = e.dividir(blocos, [[1, 200], [2, 200], [3, 200]], 1, 0.9)
        self.assertEqual(novos["1"], [1.0, 9.0])           # 180 de 200 = 90%
        self.assertEqual(novos["2"], [10.0, 18.0])
        self.assertEqual(ocupacao["1"], 0.9)

    def test_volumes_oficiais_ficam_fixos(self):
        blocos = e.blocos_de(caps(*[20] * 30))
        novos, _, _ = e.dividir(blocos, [[1, 200], [2, 200], [3, 200]], 1, 0.9, fixos={2: (8.0, 17.0)})
        self.assertEqual(novos["2"], [8.0, 17.0])
        self.assertEqual(novos["1"][1], 7.0)                # nao invade o volume confirmado
        self.assertEqual(novos["3"][0], 18.0)               # a conta recomeca depois dele

    def test_serie_completa_fecha_no_ultimo_capitulo(self):
        blocos = e.blocos_de(caps(*[20] * 19))              # sobra 1 capitulo depois de 2 x 9
        novos, ocupacao, i = e.dividir(blocos, [[1, 200], [2, 200]], 1, 0.9, completa=True)
        self.assertEqual(novos["2"][1], 19.0)
        self.assertEqual(i, len(blocos))
        self.assertLessEqual(ocupacao["2"], 1.0)


class Estimar(unittest.TestCase):
    """estimar() inteiro, com o MangaDex e uma fonte de paginas (extensao) simulados."""

    def setUp(self):
        import types
        self.orig = (e.mangadex, e.fontes.com)
        self.situacao = "ongoing"
        self.pags = [[1, 200], [2, 200], [3, 200]]
        e.mangadex = lambda t: {"nomes_ja": ["テスト"], "situacao": self.situacao}
        fonte = types.SimpleNamespace(FONTE={"id": "teste", "nome": "Fonte de teste"},
                                      paginas=lambda titulo, nomes: {"link": "x", "pagina": "Fonte de teste: テスト",
                                                                     "paginas_volumes": [list(x) for x in self.pags]})
        e.fontes.com = lambda cap: [fonte] if cap == "paginas" else []

    def tearDown(self):
        e.mangadex, e.fontes.com = self.orig

    def test_sem_fonte_de_paginas_so_avisa(self):
        e.fontes.com = lambda cap: []
        r = e.estimar("Teste", caps(*[50] * 12), {})
        self.assertEqual(r["volumes"], {})
        self.assertIn("nenhuma fonte de páginas", r["aviso"])

    def test_avisa_fora_de_80_a_95(self):
        r = e.estimar("Teste", caps(*[50] * 12), {})
        self.assertEqual(r["fonte"], "Estimativa por páginas")
        self.assertTrue(r["conferir"])                       # 4 x 50 = 100% do volume
        self.assertTrue(all(o <= 1.0 for o in r["ocupacao"].values()))

    def test_guarda_a_pagina_original_da_edicao_especial(self):
        self.pags = [[1, 200], [2, 200], [3, 200], [4, 400]]
        r = e.estimar("Teste", caps(*[20] * 30), {})
        self.assertEqual(r["paginas_ajustadas"], {"4": 400})

    def test_continua_depois_do_ultimo_volume_do_mapa(self):
        r = e.estimar("Teste", caps(*[20] * 27), {"1": [1, 9]})
        self.assertEqual(r["volumes"]["1"], [1, 9])
        self.assertEqual(r["volumes"]["2"][0], 10.0)
        self.assertNotIn("1", r["estimados"])

    def test_nada_novo_sem_botao_usar(self):
        self.pags = [[1, 200]]
        r = e.estimar("Teste", caps(*[20] * 12), {"1": [1, 9]})
        self.assertEqual(r["volumes"], {})
        self.assertIn("Nada novo", r["aviso"])

    def test_serie_completa_termina_no_ultimo_capitulo(self):
        self.situacao = "completed"
        r = e.estimar("Teste", caps(*[20] * 29), {})
        ultimo = max(r["volumes"], key=int)
        self.assertEqual(r["volumes"][ultimo][1], 29.0)
        self.assertNotIn("sobrando", r)

    def test_extra_vai_junto_do_capitulo(self):
        cs = [{"n": 4.0, "paginas": 40, "nome": "Chapter 004"}, {"n": 4.0, "paginas": 9, "nome": "Chapter 004 - Extra"},
              {"n": 5.0, "paginas": 30, "nome": "Chapter 005"}]
        self.assertEqual(e.blocos_de(cs), [[4.0, 4.0, 49], [5.0, 5.0, 30]])

    def test_refazer_do_zero_com_ultimo_volume_oficial(self):
        # erro '7': o ultimo volume era oficial e nao tem ocupacao
        ref = {"volumes": {"1": [1, 9], "2": [10, 18], "3": [19, 27]},
               "origem_volumes": {"1": "MangaDex", "2": "MangaDex", "3": "MangaDex"}}
        r = e.estimar("Teste", caps(*[20] * 27), {}, referencia=ref)
        self.assertEqual(r["volumes"]["3"], [19, 27])
        self.assertNotIn("3", r["ocupacao"])


if __name__ == "__main__":
    unittest.main()
