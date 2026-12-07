"""Anime: leitura do MangaUpdates, AniList (simulado) e onde o anime para no seu mapa."""
import unittest

from apoio import p
import info_serie as i

# textos no formato do campo "Anime Start/End Chapter" do MangaUpdates
REAIS = {
    "Chap 24": 24,
    "Vol 9, Chap 59 (S1)": 59,
    "Chap 47 (S1) Some differences\n\n": 47,
    "Vol 10, Chap 51 (S1P2 + OVA) / Vol 25, Chap 117 (S2P2)": 117,
    "Vol 11, Chap 52 (S1) / Vol 19, Chap 86 (S2P2) / Vol 27, Chap 118 (S3)": 118,
    "Vol 1, Chap 4 (Movie 1) / Vol 9, Chap 42 (S1) Manga abridged and different, "
    "Skips Movie 2 & 3 / Vol 23, Chap 100 (Movie 4) Chap 88-90 & 101-104 expand the arc": 100,
    "Vol 13, Chap 40  Page 40 Abridged": 40,
}


class MangaUpdates(unittest.TestCase):
    def test_capitulo_final_dos_textos_reais(self):
        for texto, cap in REAIS.items():
            with self.subTest(texto=texto[:40]):
                self.assertEqual(i.anime_ate_capitulo(texto), cap)

    def test_so_volume(self):
        self.assertIsNone(i.anime_ate_capitulo("Vol 9"))
        self.assertEqual(i.anime_ate_volume("Vol 9"), 9)
        self.assertIsNone(i.anime_ate_volume("Vol 6, Chap 37"))   # com capitulo, nao usa o volume

    def test_vazio(self):
        self.assertIsNone(i.anime_ate_capitulo(""))
        self.assertIsNone(i.anime_ate_capitulo(None))


def _no(tipo, formato, relacao, titulo, ano=2024, eps=12, status="FINISHED"):
    return {"relationType": relacao, "node": {"id": 1, "type": tipo, "format": formato, "episodes": eps,
                                              "status": status, "seasonYear": ano, "siteUrl": "u",
                                              "title": {"english": titulo, "romaji": titulo}}}


class AniList(unittest.TestCase):
    def setUp(self):
        self.orig = i._post_json
        manga = {"id": 9, "siteUrl": "https://anilist.co/manga/9", "synonyms": [],
                 "title": {"romaji": "Tsuki no Michi", "english": "Moonpath: A Fantasy", "native": None},
                 "relations": {"edges": [
                     _no("MANGA", "NOVEL", "ADAPTATION", "Light novel"),
                     _no("ANIME", "TV", "ALTERNATIVE", "Season 2", 2024, 25),
                     _no("ANIME", "TV", "ALTERNATIVE", "Season 1", 2021, 12),
                     _no("ANIME", "TV", "ALTERNATIVE", "Season 3", None, None, "NOT_YET_RELEASED"),
                     _no("ANIME", "MUSIC", "ADAPTATION", "Abertura"),
                     _no("ANIME", "TV", "SIDE_STORY", "Outra coisa"),
                 ]}}
        i._post_json = lambda url, dados: {"data": {"Page": {"media": [manga]}, "Media": manga}}

    def tearDown(self):
        i._post_json = self.orig

    def test_temporadas_em_ordem_sem_musica(self):
        r = i.anilist("Moonpath - A Fantasy")
        self.assertEqual([a["titulo"] for a in r["animes"]], ["Season 1", "Season 2", "Season 3"])
        self.assertEqual(r["animes"][2]["situacao"], "anunciado")
        self.assertEqual(r["animes"][0]["situacao"], "terminou")

    def test_nome_muito_diferente_nao_pega(self):
        self.assertIsNone(i.anilist("Outro Manga Qualquer"))

    def test_pelo_id_do_mangadex(self):
        self.assertEqual(len(i.anilist("qualquer nome", al_id="9")["animes"]), 3)


class OndePara(unittest.TestCase):
    vols = [(1, 1.0, 5.0), (2, 6.0, 10.0)]
    nums = [float(n) for n in range(1, 13)]

    def info(self, ate=None, fim=None, ate_volume=None):
        return {"tem": True, "animes": [], "mu_fim": fim, "ate_capitulo": ate, "ate_volume": ate_volume}

    def test_mangá_acha_o_volume_e_onde_continuar(self):
        r = p.anime_do_titulo(self.info(7.0), None, self.vols, self.nums, "ja")
        self.assertEqual((r["ate_capitulo"], r["ate_volume"], r["continuar_cap"], r["continuar_vol"]), ("7", 2, "8", 2))

    def test_continua_no_proximo_volume(self):
        r = p.anime_do_titulo(self.info(5.0), None, self.vols, self.nums, "ja")
        self.assertEqual((r["ate_volume"], r["continuar_cap"], r["continuar_vol"]), (1, "6", 2))

    def test_depois_do_ultimo_volume(self):
        r = p.anime_do_titulo(self.info(11.0), None, self.vols, self.nums, "ja")
        self.assertIsNone(r["ate_volume"])
        self.assertEqual(r["continuar_cap"], "12")

    def test_manhwa_mostra_a_versao_original_sem_volume(self):
        r = p.anime_do_titulo(self.info(47.0), None, self.vols, self.nums, "ko")
        self.assertEqual(r["original"], "manhwa")
        self.assertNotIn("ate_volume", r)
        self.assertEqual(p.anime_do_titulo(self.info(3.0), None, self.vols, self.nums, "zh")["original"], "manhua")

    def test_digitado_a_mao_tem_prioridade(self):
        r = p.anime_do_titulo(self.info(7.0), 3.0, self.vols, self.nums, "ja")
        self.assertEqual((r["ate_capitulo"], r["ate_volume"], r["manual"]), ("3", 1, True))

    def test_so_o_volume_do_mangaupdates(self):
        r = p.anime_do_titulo(self.info(None, "Vol 9", 9), None, self.vols, self.nums, "ja")
        self.assertTrue(r["so_volume"])
        self.assertEqual((r["ate_volume"], r["continuar_vol"]), (9, 10))

    def test_sem_informacao(self):
        self.assertIsNone(p.anime_do_titulo(None, None, self.vols, self.nums, "ja"))
        self.assertTrue(p.anime_do_titulo(None, 4.0, self.vols, self.nums, "ja")["tem"])


if __name__ == "__main__":
    unittest.main()
