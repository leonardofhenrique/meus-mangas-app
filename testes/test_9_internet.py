"""Sites de verdade (so com 'rodar.py internet'): os sites ainda respondem como o painel espera?

Se um destes falhar e os outros testes passarem, provavelmente o site mudou (ou caiu),
nao o painel. Os exemplos sao series conhecidas (nao as da sua biblioteca), conferidas em 12/11/2026.
"""
import os
import unittest

import apoio  # noqa: F401
import buscar_divisao as bd
import info_serie as info

LIGADO = os.environ.get("MEUS_MANGAS_TESTE_INTERNET") == "1"


@unittest.skipUnless(LIGADO, "só com: python testes/rodar.py internet")
class Sites(unittest.TestCase):
    def test_mangadex_divisao(self):
        r = bd.mangadex("Dandadan")
        self.assertGreaterEqual(len(r["volumes"]), 10)
        self.assertTrue(r.get("nomes_ja"))

    def test_mangadex_capas(self):
        busca, _ = bd.http_json("https://api.mangadex.org/manga?title=Dandadan&limit=1&order[relevance]=desc")
        mid = busca["data"][0]["id"]
        d, _ = bd.http_json(f"https://api.mangadex.org/cover?manga[]={mid}&limit=100")
        en = {c["attributes"]["volume"] for c in d["data"] if c["attributes"].get("locale") == "en"}
        self.assertTrue({"1", "2", "3", "4"} <= en, en)

    def test_wikipedia_divisao(self):
        self.assertGreaterEqual(len(bd.wikipedia("Chainsaw Man")["volumes"]), 10)

    def test_mangaupdates_onde_o_anime_para(self):
        mu = info.mangaupdates("Spy x Family")
        self.assertIsNotNone(mu)
        self.assertGreaterEqual(info.anime_ate_capitulo(mu["anime"]["fim"]) or 0, 20)
        self.assertTrue(mu["japao"]["volumes"])

    def test_anilist_anime(self):
        r = info.anilist("Spy x Family")
        self.assertTrue(r and r["animes"])
        self.assertEqual(r["animes"][0]["ano"], 2022)


if __name__ == "__main__":
    unittest.main()
