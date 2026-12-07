"""Servidor: o painel de teste de verdade, com a biblioteca falsa e os dados temporarios."""
import threading
import time
import unittest
import urllib.error
import urllib.request

from apoio import caminhos, get_json, ler, ligar_painel, p, post_json, preparar, titulo


class Servidor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        preparar()
        cls.servidor, cls.url = ligar_painel()

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()

    def setUp(self):
        preparar()

    def dados(self):
        return get_json(self.url + "/api/dados")

    def post(self, rota, **corpo):
        return post_json(f"{self.url}/api/{rota}", corpo)

    # ------------------------------------------------------------ leitura
    def test_dados_da_biblioteca(self):
        d = self.dados()
        self.assertNotIn("erro", d)
        self.assertEqual(d["versao"], caminhos.VERSAO)
        nomes = sorted({t["titulo"] for t in d["titulos"]})
        self.assertEqual(nomes, ["Alpha Saga", "Beta Quest", "Delta (Volume)", "Epsilon", "Gamma"])
        alpha = titulo(d, "Alpha Saga")
        self.assertTrue(alpha["em_outra_pasta"])
        self.assertEqual(alpha["volumes_mapeados"], 2)
        self.assertEqual(alpha["qualidade"][0], "perfeito")
        self.assertEqual(titulo(d, "Beta Quest")["qualidade"][0], "sem divisão")
        self.assertEqual(titulo(d, "Delta (Volume)")["formato"], "por capítulos")
        self.assertEqual(titulo(d, "Gamma")["formato"], "volume completo")
        self.assertEqual(titulo(d, "Epsilon")["formato"], "misto")

    def test_avisos_de_incompleto_e_duplicado(self):
        beta = titulo(self.dados(), "Beta Quest")
        self.assertEqual(sorted(x["nome"] for x in beta["incompletos"]), ["Chapter 4", "Chapter 6"])
        self.assertEqual(len(beta["duplicados"]), 1)
        chave = next(x["chave"] for x in beta["incompletos"] if x["nome"] == "Chapter 4")
        self.assertTrue(self.post("incompleto", titulo="Beta Quest", raiz=0, chave=chave, ignorar=True)["ok"])
        beta = titulo(self.dados(), "Beta Quest")
        self.assertEqual([x["nome"] for x in beta["incompletos"]], ["Chapter 6"])
        self.assertEqual(beta["incompletos_ignorados"], 1)

    def test_anime_no_titulo(self):
        d = self.dados()
        a = titulo(d, "Alpha Saga")["anime"]
        self.assertEqual((a["ate_capitulo"], a["ate_volume"], a["continuar_cap"]), ("7", 2, "8"))
        self.assertEqual(titulo(d, "Delta (Volume)")["anime"]["original"], "manhwa")
        self.assertIsNone(titulo(d, "Gamma")["anime"])

    # ------------------------------------------------------------ acoes
    def test_estou_ciente_nao_precisa_de_titulo(self):
        # erro antigo: "titulo nao encontrado na pasta" ao clicar em Estou ciente
        uid = titulo(self.dados(), "Beta Quest")["uid"]
        self.assertTrue(self.post("ciente", uid=uid, chave="inc", dias=7, estado="2 incompletos")["ok"])
        marca = ler("ciente.json")[uid]["inc"]
        self.assertEqual(marca["estado"], "2 incompletos")
        self.assertIsNotNone(marca["ate"])
        self.assertTrue(self.post("ciente", uid=uid, chave="ate-mudar", dias=0, estado="x")["ok"])
        self.assertIsNone(ler("ciente.json")[uid]["ate-mudar"]["ate"])
        self.assertTrue(self.post("ciente", uid=uid, chave="*", desfazer=True)["ok"])
        self.assertNotIn(uid, ler("ciente.json"))

    def test_intervalo_da_busca_de_volumes_novos(self):
        for dias in (7, 15, 30, 0):
            self.assertTrue(self.post("busca_mensal", dias=dias)["ok"])
            self.assertEqual(self.dados()["busca_geral"]["intervalo"], dias)
        self.assertFalse(self.post("busca_mensal", dias=9)["ok"])

    def test_configuracao_antiga_desligada_vale_nunca(self):
        cfg = ler("config.json")
        cfg.pop("busca_intervalo")
        cfg["busca_mensal"] = False
        from apoio import gravar
        gravar("config.json", cfg)
        self.assertEqual(p.intervalo_busca(), 0)

    def test_anime_digitado_a_mao(self):
        self.assertTrue(self.post("anime", titulo="Alpha Saga", raiz=0, capitulo="3")["ok"])
        a = titulo(self.dados(), "Alpha Saga")["anime"]
        self.assertEqual((a["ate_capitulo"], a["ate_volume"], a["manual"]), ("3", 1, True))
        r = self.post("anime", titulo="Alpha Saga", raiz=0, capitulo="abc")
        self.assertFalse(r["ok"])
        self.assertIn("número", r["erro"])
        self.assertTrue(self.post("anime", titulo="Alpha Saga", raiz=0, capitulo="")["ok"])
        self.assertFalse(titulo(self.dados(), "Alpha Saga")["anime"]["manual"])

    def test_serie_fixada(self):
        link = "https://mangadex.org/title/11111111-2222-3333-4444-555555555555/qualquer"
        self.assertTrue(self.post("serie", titulo="Delta (Volume)", raiz=0, link=link)["ok"])
        self.assertEqual(ler("series_fixas.json")["Delta (Volume)"]["mangadex"], "11111111-2222-3333-4444-555555555555")
        self.assertEqual(p.ESTADO_INFO.get("Delta (Volume)"), "na fila")     # busca de novo com a serie certa
        self.assertFalse(self.post("serie", titulo="Delta (Volume)", raiz=0, link="https://exemplo.com")["ok"])
        self.assertTrue(self.post("serie", titulo="Delta (Volume)", raiz=0, link="")["ok"])
        self.assertNotIn("Delta (Volume)", ler("series_fixas.json"))

    def test_formato_corrigido(self):
        self.assertTrue(self.post("formato", titulo="Gamma", raiz=0, formato="misto")["ok"])
        g = titulo(self.dados(), "Gamma")
        self.assertEqual((g["formato"], g["formato_corrigido"]), ("misto", True))
        self.post("formato", titulo="Gamma", raiz=0, formato="")
        self.assertEqual(titulo(self.dados(), "Gamma")["formato"], "volume completo")

    def test_janela_do_windows_em_processo_separado(self):
        # 11/11/2026: o tkinter nas threads do servidor quebrava ("main thread is not in main loop")
        import json as _json
        import subprocess
        original = subprocess.run

        def finge(args, **kw):
            self.assertEqual(args[1], "-c")                 # roda num Python separado
            resposta = "D:/Mangas" if args[3] == "pasta" else ["D:/a.cbz", "D:/b.cbz"]
            open(args[4], "w", encoding="utf-8").write(_json.dumps(resposta))
        subprocess.run = finge
        try:
            self.assertEqual(p.janela_do_windows("pasta"), "D:/Mangas")
            self.assertEqual(p.escolher_cbz(), [str(__import__("pathlib").Path("D:/a.cbz")), str(__import__("pathlib").Path("D:/b.cbz"))])
            subprocess.run = lambda args, **kw: None       # cancelou / deu erro: nada escolhido
            self.assertEqual(p.janela_do_windows("pasta"), "")
        finally:
            subprocess.run = original

    def test_primeira_vez_sem_pasta_padrao(self):
        # item 4a: sem pastas escolhidas, nao ha origem padrao (nada de caminho pessoal no codigo)
        cfg = ler("config.json")
        try:
            from apoio import gravar
            gravar("config.json", {k: v for k, v in cfg.items() if k not in ("pastas", "usar_biblioteca")})
            self.assertEqual(p.origens(), [])
            d = self.dados()
            self.assertTrue(d["primeira_vez"])
            self.assertEqual(d["titulos"], [])
            self.assertIn("Meus mangás", p.BIBLIOTECA_PADRAO)
        finally:
            gravar("config.json", cfg)
        self.assertFalse(self.dados()["primeira_vez"])

    def test_volumes_conferidos_por_voce(self):
        self.assertTrue(self.post("manual", titulo="Beta Quest", raiz=0, volumes={"1": [1, 4], "2": [5, 8]},
                                  de_lista=True)["ok"])
        r = self.post("conferidos", titulo="Beta Quest", raiz=0, faixa="1-2")
        self.assertEqual((r["ok"], r["conferidos"], r["mudou"]), (True, [1, 2], 2))
        m = ler("mapa_volumes.json")["Beta Quest"]
        self.assertEqual(m["origem_volumes"], {"1": "Conferida por você", "2": "Conferida por você"})
        # desmarcar o 2: volta para a origem de antes
        self.post("conferidos", titulo="Beta Quest", raiz=0, faixa="1")
        self.assertEqual(ler("mapa_volumes.json")["Beta Quest"]["origem_volumes"]["2"], "Manual")
        # mudar a faixa do volume conferido: ele volta a ser 'Manual'; o que nao mudou continua conferido
        self.post("manual", titulo="Beta Quest", raiz=0, volumes={"1": [1, 4], "2": [5, 9]})
        m = ler("mapa_volumes.json")["Beta Quest"]
        self.assertEqual(m["origem_volumes"], {"1": "Conferida por você", "2": "Manual"})
        self.post("manual", titulo="Beta Quest", raiz=0, volumes={"1": [1, 3], "2": [4, 9]})
        self.assertEqual(ler("mapa_volumes.json")["Beta Quest"]["origem_volumes"]["1"], "Manual")
        self.assertFalse(self.post("conferidos", titulo="Beta Quest", raiz=0, faixa="um a dois")["ok"])
        # desfazer volta a marcacao
        self.post("conferidos", titulo="Beta Quest", raiz=0, faixa="todos")
        self.assertTrue(self.post("desfazer", titulo="Beta Quest", raiz=0)["ok"])
        self.assertEqual(ler("mapa_volumes.json")["Beta Quest"]["origem_volumes"]["1"], "Manual")

    def test_divisao_manual_e_desfazer(self):
        r = self.post("manual", titulo="Beta Quest", raiz=0, volumes={"1": [1, 4], "2": [4, 8]})
        self.assertFalse(r["ok"])
        self.assertIn("sobrepoem", r["erro"])
        self.assertTrue(self.post("manual", titulo="Beta Quest", raiz=0, volumes={"1": [1, 4], "2": [5, 8]},
                                  de_lista=True, incompletos=[2])["ok"])
        m = ler("mapa_volumes.json")["Beta Quest"]
        self.assertEqual(m["origem_volumes"], {"1": "Manual", "2": "Manual"})       # lista colada tambem e "Manual"
        self.assertEqual(m["volumes_incompletos"], ["2"])
        self.assertEqual(titulo(self.dados(), "Beta Quest")["qualidade"][0], "incompleto")
        self.assertTrue(self.post("desfazer", titulo="Beta Quest", raiz=0)["ok"])
        self.assertNotIn("Beta Quest", ler("mapa_volumes.json"))
        self.assertFalse(self.post("desfazer", titulo="Beta Quest", raiz=0)["ok"])

    def test_titulo_que_nao_existe_ou_fora_da_pasta(self):
        for nome in ("Nao Existe", "../dados", "..\\Beta Quest"):
            r = self.post("info", titulo=nome, raiz=0)
            self.assertFalse(r["ok"], nome)
            self.assertIn("titulo nao encontrado", r["erro"])

    # ------------------------------------------------------------ arquivos
    def test_pagina_icones_e_app(self):
        for rota in ("/", "/manifest.webmanifest", "/sw.js", "/ligando.html", "/icone/icone_64.png", "/api/ping"):
            with self.subTest(rota=rota), urllib.request.urlopen(self.url + rota, timeout=10) as r:
                self.assertEqual(r.status, 200)

    def test_nao_entrega_arquivo_fora_das_pastas(self):
        for rota in ("/capas/../config.json", "/capas/..%2Fconfig.json", "/icone/../painel_mangas.py", "/nada"):
            with self.subTest(rota=rota), self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(self.url + rota, timeout=10)

    # ------------------------------------------------------------ buscas e desligamento
    def test_busca_com_erro_nao_conta_como_ocupado(self):
        self.assertFalse(p.painel_ocupado())
        p.ESTADO_INFO["Gamma"] = "erro: o site caiu"
        self.assertFalse(p.painel_ocupado())
        for estado in ("na fila", "buscando", "estimando", "procurando volumes novos"):
            p.ESTADO_CAPAS["Gamma"] = estado
            self.assertTrue(p.painel_ocupado(), estado)
        p.ESTADO_CAPAS.clear()
        p.BUSCA_GERAL.update({"total": 3, "feitos": 1})
        self.assertTrue(p.painel_ocupado())               # nao desliga no meio da busca do mes

    def test_busca_automatica_respeita_o_intervalo(self):
        chamadas = []
        orig = p.procurar_todos
        p.procurar_todos = lambda motivo="": chamadas.append(motivo)
        try:
            from apoio import gravar
            hoje = time.strftime("%Y-%m-%d")
            dez_dias = time.strftime("%Y-%m-%d", time.localtime(time.time() - 10 * 86400))
            for intervalo, ultima, espera in ((0, dez_dias, 0), (15, dez_dias, 0), (30, hoje, 0), (7, dez_dias, 1)):
                chamadas.clear()
                cfg = ler("config.json")
                cfg.update({"busca_intervalo": intervalo, "ultima_busca_novos": ultima})
                gravar("config.json", cfg)
                p.busca_mensal_se_precisar()
                for t in threading.enumerate():
                    if t is not threading.current_thread() and t.daemon and t.name.startswith("Thread"):
                        t.join(0.2)
                self.assertEqual(len(chamadas), espera, (intervalo, ultima))
        finally:
            p.procurar_todos = orig


class UltimaBiblioteca(unittest.TestCase):
    """Ao abrir o app, a ultima biblioteca guardada aparece na hora."""

    def test_guarda_e_devolve(self):
        p.ULTIMOS_DADOS["gravado"] = 0
        (caminhos.DADOS / "ultima_biblioteca.json").unlink(missing_ok=True)
        srv, url = ligar_painel()
        try:
            self.assertEqual(get_json(url + "/api/dados?guardada=1"), {"guardada": False})
            novos = get_json(url + "/api/dados")                    # a leitura normal guarda
            g = get_json(url + "/api/dados?guardada=1")
            self.assertTrue(g["guardada"])
            self.assertEqual([t["titulo"] for t in g["titulos"]], [t["titulo"] for t in novos["titulos"]])
        finally:
            srv.shutdown()
            srv.server_close()
            (caminhos.DADOS / "ultima_biblioteca.json").unlink(missing_ok=True)


class Desligar(unittest.TestCase):
    """O painel nao desliga com o app aberto e parado (10/11/2026)."""

    def test_regras(self):
        d = p.deve_desligar
        t0 = 1000.0
        # app aberto e parado (o Edge congelou a pagina): 1 h sem aviso -> continua ligado
        self.assertIsNone(d(t0 + 3600, t0, t0, None, False))
        # horas sem noticia -> desliga
        self.assertTrue(d(t0 + 5 * 3600, t0, t0, None, False))
        # fechou a janela: desliga depois de alguns segundos...
        self.assertIsNone(d(t0 + 5, t0, t0, t0 + 1, False))
        self.assertTrue(d(t0 + 20, t0, t0, t0 + 1, False))
        # ...mas se foi so recarregar (a pagina avisou de novo), nao
        self.assertIsNone(d(t0 + 20, t0, t0 + 3, t0 + 1, False))
        # ocupado (importacao, .cbz, envio): nunca
        self.assertIsNone(d(t0 + 9 * 3600, t0, t0, t0 + 1, True))
        # ligou e ninguem abriu
        self.assertTrue(d(t0 + 400, t0, None, None, False))

    def test_rota_fechei(self):
        import urllib.request
        srv, url = ligar_painel()
        try:
            antes = p.FECHOU[0]
            r = urllib.request.urlopen(urllib.request.Request(url + "/api/fechei", data=b"", method="POST"), timeout=10)
            self.assertEqual(r.status, 204)
            self.assertNotEqual(p.FECHOU[0], antes)
        finally:
            p.FECHOU[0] = None
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
