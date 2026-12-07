"""Leitura das pastas: capitulos, formato, incompletos, duplicados e qualidade da divisao."""
import unittest

from apoio import PASTA1, p, preparar


class Leitura(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        preparar()

    def caps(self, nome):
        return p.capitulos_da_pasta(PASTA1 / nome)

    def test_numero_do_capitulo(self):
        self.assertEqual(p.numero("Chapter 012"), 12)
        self.assertEqual(p.numero("Chapter 12.5"), 12.5)
        self.assertEqual(p.numero("Vol 3 Chapter 20"), 20)   # o numero do fim manda
        self.assertIsNone(p.numero("Extra"))

    def test_conta_paginas_e_ordena(self):
        caps = self.caps("Beta Quest")
        self.assertEqual([c["n"] for c in caps], [1, 2, 3, 3.1, 3.2, 4, 5, 6, 7, 8])
        self.assertEqual(next(c for c in caps if c["n"] == 4)["paginas"], 2)

    def test_capitulos_dentro_de_volume_NN(self):
        pasta = PASTA1 / "Alpha Saga"
        (pasta / "Volume 01").mkdir()
        (pasta / "Chapter 001").rename(pasta / "Volume 01" / "Chapter 001")
        try:
            caps = self.caps("Alpha Saga")
            c1 = next(c for c in caps if c["n"] == 1)
            self.assertEqual(c1["pasta_volume"], "Volume 01")
            self.assertEqual(len(caps), 10)
        finally:
            (pasta / "Volume 01" / "Chapter 001").rename(pasta / "Chapter 001")
            (pasta / "Volume 01").rmdir()

    def test_formato_pelo_nome_primeiro(self):
        # pastas "Chapter N" enormes (manhwa) continuam sendo capitulos
        self.assertEqual(p.formato_do_titulo(PASTA1 / "Delta (Volume)", self.caps("Delta (Volume)")), "por capítulos")
        self.assertEqual(p.formato_do_titulo(PASTA1 / "Gamma", self.caps("Gamma")), "volume completo")
        self.assertEqual(p.formato_do_titulo(PASTA1 / "Epsilon", self.caps("Epsilon")), "misto")
        self.assertEqual(p.formato_do_titulo(PASTA1 / "Alpha Saga", self.caps("Alpha Saga")), "por capítulos")

    def test_capitulos_incompletos(self):
        achados, normal = p.capitulos_incompletos(self.caps("Beta Quest"))
        niveis = {a["nome"]: a["nivel"] for a in achados}
        self.assertEqual(normal, 20)
        self.assertEqual(niveis, {"Chapter 4": "vazio", "Chapter 6": "conferir"})

    def test_incompletos_em_volume_inteiro_so_vazio(self):
        caps = [{"nome": f"v{i}", "n": i, "paginas": 150} for i in range(1, 6)]
        caps.append({"nome": "v6", "n": 6, "paginas": 60})   # curto, mas volume inteiro
        caps.append({"nome": "v7", "n": 7, "paginas": 2})
        achados, _ = p.capitulos_incompletos(caps)
        self.assertEqual([a["nome"] for a in achados], ["v7"])

    def test_extras_nao_contam_como_incompletos(self):
        caps = [{"nome": f"c{i}", "n": i, "paginas": 20} for i in range(1, 6)]
        caps.append({"nome": "c5.5", "n": 5.5, "paginas": 3})
        caps.append({"nome": "Chapter 005 - Extra", "n": 5.0, "paginas": 2})    # extra vindo do .cbz
        self.assertEqual(p.capitulos_incompletos(caps)[0], [])
        self.assertEqual(p.duplicados(caps), [])

    def test_duplicados(self):
        d = p.duplicados(self.caps("Beta Quest"))
        self.assertEqual(len(d), 1)
        self.assertEqual(d[0]["inteiro"], "Chapter 3")
        self.assertEqual(d[0]["partes"], ["Chapter 3.1", "Chapter 3.2"])
        self.assertTrue(d[0]["parecido"])            # 10 + 10 paginas ~ 20
        self.assertEqual(d[0]["chave"], "Chapter 3|Chapter 3.1|Chapter 3.2")

    def test_uma_parte_so_nao_e_duplicado(self):
        caps = [{"nome": "c3", "n": 3, "paginas": 20}, {"nome": "c3.5", "n": 3.5, "paginas": 5}]
        self.assertEqual(p.duplicados(caps), [])


def vol(v, a, b, origem="MangaDex", incompleto=False):
    return {"volume": v, "de": str(a), "ate": str(b), "origem": origem, "marcado_incompleto": incompleto}


class Qualidade(unittest.TestCase):
    caps = [{"nome": f"c{i}", "n": i, "paginas": 20} for i in range(1, 13)]

    def test_perfeita(self):
        self.assertEqual(p.qualidade_divisao([vol(1, 1, 6), vol(2, 7, 12)], self.caps, [], set(), 2)[0], "perfeito")

    def test_completa_estimada_ou_sua(self):
        # etapa 3 (11/11/2026): divisao manual e neutra; conferida por voce conta como oficial
        self.assertEqual(p.qualidade_divisao([vol(1, 1, 6), vol(2, 7, 12, "Manual")], self.caps, [], set(), 2)[0], "completo_sua")
        self.assertEqual(p.qualidade_divisao([vol(1, 1, 6, "Manual"), vol(2, 7, 12, "Estimativa")], self.caps, [], set(), 2)[0], "completo")
        n, m = p.qualidade_divisao([vol(1, 1, 6), vol(2, 7, 12, "Conferida por você")], self.caps, [], set(), 2)
        self.assertEqual((n, m), ("perfeito", ["todos os volumes com a divisão de fonte oficial (1 conferido por você)"]))
        n, motivos = p.qualidade_divisao([vol(1, 1, 6), vol(2, 7, 12, "Estimativa")], self.caps, [], set(), 2)
        self.assertEqual(n, "completo")
        self.assertIn("Estimativa", motivos[0])

    def test_incompleta_por_buraco(self):
        n, motivos = p.qualidade_divisao([vol(1, 1, 4), vol(3, 9, 12)], self.caps, [], set(), 3)
        self.assertEqual(n, "incompleto")
        self.assertIn("falta o vol. 2", motivos)

    def test_incompleta_por_faltam_capitulos(self):
        n, _ = p.qualidade_divisao([vol(1, 1, 6), vol(2, 7, 12, incompleto=True)], self.caps, [], set(), 2)
        self.assertEqual(n, "incompleto")

    def test_incompleta_por_volume_novo_lancado(self):
        n, motivos = p.qualidade_divisao([vol(1, 1, 6)], self.caps, ["c7", "c8"], set(), 2)
        self.assertEqual(n, "incompleto")
        self.assertTrue(any("já saiu o vol. 2" in m for m in motivos))

    def test_soltos_depois_do_ultimo_sem_volume_novo_e_normal(self):
        self.assertEqual(p.qualidade_divisao([vol(1, 1, 6)], self.caps, ["c7", "c8"], set(), 1)[0], "perfeito")

    def test_sem_divisao(self):
        self.assertEqual(p.qualidade_divisao([], self.caps, [], set(), None)[0], "sem divisão")


if __name__ == "__main__":
    unittest.main()
