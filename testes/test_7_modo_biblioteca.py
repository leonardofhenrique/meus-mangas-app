"""Modo biblioteca: o painel mostra a biblioteca, a divisao fica no serie.json e as rotas da importacao."""
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request

from pathlib import Path

from apoio import caminhos, get_json, gravar, ler, ligar_painel, p, post_json  # primeiro: dados temporarios
import importacao as imp
import test_6_importacao as t6


class ModoBiblioteca(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servidor, cls.url = ligar_painel()

    @classmethod
    def tearDownClass(cls):
        cls.servidor.shutdown()
        cls.servidor.server_close()

    def setUp(self):
        t6.montar_origem()
        (caminhos.DADOS / imp.HISTORICO).unlink(missing_ok=True)
        gravar("config.json", {"pastas": [str(t6.ORIGEM)], "biblioteca": str(t6.BIB), "busca_intervalo": 0})
        # a divisao antiga (modo antigo) e a serie fixada: passam para o serie.json ao importar
        gravar("mapa_volumes.json", {"Serie A": {"fonte": "MangaDex", "volumes": {"1": [1, 3]},
                                                  "origem_volumes": {"1": "MangaDex"}}})
        gravar("series_fixas.json", {"Serie A": {"mangadex": "id-da-serie"}})

    def post(self, rota, **corpo):
        return post_json(f"{self.url}/api/{rota}", corpo)

    def dados(self):
        return get_json(self.url + "/api/dados")

    def importar_e_esperar(self, **corpo):
        r = self.post("importar/iniciar", **corpo)
        self.assertTrue(r["ok"], r)
        for _ in range(200):
            e = get_json(self.url + "/api/importar/estado")
            if not e["estado"]["rodando"]:
                return e
            time.sleep(0.1)
        self.fail("a importação não terminou")

    def test_modo_antigo_mostra_as_origens(self):
        d = self.dados()
        self.assertFalse(d["usar_biblioteca"])
        self.assertEqual(sorted(t["titulo"] for t in d["titulos"]), ["Serie A", "Serie B"])

    def test_esperando_e_previa(self):
        r = get_json(self.url + "/api/importar/origens")
        self.assertEqual([x["nome"] for x in r["esperando"]], ["Serie A", "Serie B"])
        pv = self.post("importar/previa", caminho=str(t6.ORIGEM / "Serie A"))
        self.assertEqual((pv["ok"], len(pv["capitulos"]), pv["titulo_existe"]), (True, 4, False))
        a = self.post("importar/analisar", caminho=str(t6.ORIGEM))
        self.assertEqual(a["tipo"], "coleção")

    def test_primeira_importacao_liga_o_modo_e_leva_a_divisao(self):
        e = self.importar_e_esperar(ativar=True, itens=[{"caminho": str(t6.ORIGEM / "Serie A")}])
        self.assertEqual(e["ultima"]["series"][0]["capitulos"], 4)
        d = self.dados()
        self.assertTrue(d["usar_biblioteca"])
        self.assertEqual([t["titulo"] for t in d["titulos"]], ["Serie A"])      # so a biblioteca
        a = d["titulos"][0]
        self.assertEqual((a["total_capitulos"], a["volumes_mapeados"]), (4, 1))
        s = imp.ler_serie(t6.BIB / "Serie A")
        self.assertEqual(s["divisao"]["volumes"], {"1": [1, 3]})
        self.assertEqual(s["ids"], {"mangadex": "id-da-serie"})
        self.assertNotIn("origem", s["capitulos"]["Chapter 001"])         # o nome da pasta de origem nao e guardado

    def test_divisao_salva_no_serie_json(self):
        self.importar_e_esperar(ativar=True, itens=[{"caminho": str(t6.ORIGEM / "Serie A")}])
        antes = ler("mapa_volumes.json")
        r = self.post("manual", titulo="Serie A", raiz=0, volumes={"1": [1, 2], "2": [2.5, 3]})
        self.assertTrue(r["ok"], r)
        self.assertEqual(imp.ler_serie(t6.BIB / "Serie A")["divisao"]["volumes"], {"1": [1, 2], "2": [2.5, 3]})
        self.assertEqual(ler("mapa_volumes.json"), antes)            # o arquivo antigo nao muda mais
        self.assertTrue(self.post("desfazer", titulo="Serie A", raiz=0)["ok"])
        self.assertEqual(imp.ler_serie(t6.BIB / "Serie A")["divisao"]["volumes"], {"1": [1, 3]})

    def test_desfazer_pela_rota(self):
        self.importar_e_esperar(ativar=True, itens=[{"caminho": str(t6.ORIGEM / "Serie A")}])
        r = self.post("importar/desfazer")
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["desfeito"][0]["capitulos"], 4)
        self.assertFalse((t6.BIB / "Serie A").exists())
        self.assertFalse(self.post("importar/desfazer")["ok"])

    def test_nao_importa_a_propria_biblioteca_nem_pasta_que_nao_existe(self):
        t6.BIB.mkdir(exist_ok=True)
        for c in (str(t6.BIB), str(t6.ORIGEM / "nao existe")):
            self.assertFalse(self.post("importar/iniciar", itens=[{"caminho": c}])["ok"], c)
        self.assertFalse(self.post("importar/iniciar", itens=[])["ok"])

    def test_rotas_get_da_biblioteca_respondem(self):
        # na 0.7 elas davam 404 e a lixeira aparecia sempre 'Vazia.'
        self.assertIn("excluidos", get_json(self.url + "/api/biblioteca/excluidos"))
        self.assertIn("rodando", get_json(self.url + "/api/biblioteca/cbz_estado"))

    def test_painel_nao_desliga_durante_a_importacao(self):
        imp._mudar(rodando=True)
        try:
            self.assertTrue(p.painel_ocupado())
        finally:
            imp._mudar(rodando=False)
        self.assertFalse(p.painel_ocupado())

    def test_miniatura_so_das_origens_e_da_biblioteca(self):
        cap = t6.ORIGEM / "Serie A" / "Chapter 2"
        with urllib.request.urlopen(f"{self.url}/api/importar/miniatura?c={urllib.parse.quote(str(cap))}") as r:
            self.assertEqual(r.headers["Content-Type"], "image/jpeg")
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(f"{self.url}/api/importar/miniatura?c={urllib.parse.quote(str(caminhos.AQUI / 'icone'))}")

    def test_qualidade_e_modo_pelas_configuracoes(self):
        self.assertTrue(self.post("importar/config", qualidade_jpeg=90)["ok"])
        self.assertEqual(self.dados()["importacao"]["qualidade_jpeg"], 90)
        self.assertFalse(self.post("importar/config", qualidade_jpeg=10)["ok"])
        self.assertTrue(self.post("modo_biblioteca", ligado=True)["ok"])
        self.assertTrue(self.dados()["usar_biblioteca"])
        self.assertTrue(t6.BIB.is_dir())
        self.assertTrue(self.post("modo_biblioteca", ligado=False)["ok"])
        self.assertFalse(self.dados()["usar_biblioteca"])


class Lixeira(unittest.TestCase):
    """Excluir titulo da biblioteca: vai para .excluidos; restaurar; apagar de vez."""

    def setUp(self):
        import shutil
        from apoio import TMP
        self.p = p
        self.bib = TMP / "lixeira-bib"
        shutil.rmtree(self.bib, ignore_errors=True)
        (self.bib / "Titulo X" / "Chapter 001").mkdir(parents=True)
        (self.bib / "Titulo X" / "Chapter 001" / "000.jpg").write_bytes(b"x" * 100)
        gravar("config.json", {"biblioteca": str(self.bib), "usar_biblioteca": True})

    def test_excluir_restaurar_e_apagar(self):
        p = self.p
        pasta = p.excluir_titulo("Titulo X")
        self.assertFalse((self.bib / "Titulo X").exists())
        self.assertTrue((self.bib / p.EXCLUIDOS / pasta).is_dir())
        lista = p.excluidos()
        self.assertEqual([(x["titulo"], x["capitulos"], x["bytes"]) for x in lista], [("Titulo X", 1, 100)])
        self.assertEqual(p.restaurar_excluido(pasta), "Titulo X")
        self.assertTrue((self.bib / "Titulo X" / "Chapter 001" / "000.jpg").exists())
        pasta = p.excluir_titulo("Titulo X")
        p.apagar_excluido(pasta)
        self.assertEqual(p.excluidos(), [])

    def test_recusa_o_que_nao_e_titulo_da_biblioteca(self):
        p = self.p
        for ruim in ("", "..", "../fora", "Nao Existe", ".excluidos"):
            with self.assertRaises(ValueError):
                p.excluir_titulo(ruim)
        with self.assertRaises(ValueError):
            p.apagar_excluido("..")
        gravar("config.json", {"biblioteca": str(self.bib), "usar_biblioteca": False})
        with self.assertRaises(ValueError):                         # modo antigo: as pastas sao as origens
            p.excluir_titulo("Titulo X")

    def test_restaurar_com_nome_ja_usado(self):
        p = self.p
        pasta = p.excluir_titulo("Titulo X")
        (self.bib / "Titulo X").mkdir()
        with self.assertRaises(ValueError):
            p.restaurar_excluido(pasta)


class Leitor(unittest.TestCase):
    """0.9: achar o leitor (simulado como unidade e como dispositivo) e o que ja esta nele."""

    def setUp(self):
        import shutil
        from apoio import TMP
        self.raiz = TMP / "leitor-falso"
        shutil.rmtree(self.raiz, ignore_errors=True)
        (self.raiz / "documents" / "Mangas" / "Serie Um").mkdir(parents=True)
        (self.raiz / "koreader").mkdir()               # o aparelho e reconhecido pela pasta do KOReader
        for nome in ("Serie Um - Volume 01.cbz", "Serie Um v02 (Marca).cbz"):
            (self.raiz / "documents" / "Mangas" / "Serie Um" / nome).write_bytes(b"x")
        (self.raiz / "documents" / "Mangas" / "outro livro.cbz").write_bytes(b"x")

    def test_unidade(self):
        import leitor
        k = leitor.encontrar(rodar=lambda *a: {"achou": False}, letras=[str(self.raiz)])
        self.assertEqual(k["tipo"], "unidade")
        self.assertEqual(leitor.sugerir_pasta(k), "documents/Mangas")
        cbz = leitor.cbz_na_pasta(k, "documents/Mangas")
        self.assertEqual(len(cbz), 3)
        self.assertEqual(leitor.volumes_no_leitor(cbz, ["Serie Um", "Outro"]), {"Serie Um": {1, 2}})
        self.assertIsNone(leitor.cbz_na_pasta(k, "documents/Nao Existe"))

    def test_dispositivo(self):
        import leitor
        respostas = {("encontrar", ""): {"achou": True, "nome": "Leitor", "armazenamento": "Internal Storage"},
                     ("cbz", "documents/Mangas"): {"achou": True, "existe": True,
                                                   "cbz": [{"caminho": "Serie Dois/Serie Dois - Volume 03.cbz", "tamanho": 1}]}}
        rodar = lambda acao, cam: respostas.get((acao, cam), {"achou": True, "existe": False})   # noqa: E731
        k = leitor.encontrar(rodar=rodar, letras=[])
        k["_rodar"] = rodar
        self.assertEqual((k["tipo"], k["nome"]), ("dispositivo", "Leitor"))
        self.assertEqual(leitor.volumes_no_leitor(leitor.cbz_na_pasta(k, "documents/Mangas"), ["Serie Dois"]),
                         {"Serie Dois": {3}})

    def test_copiar_para_unidade(self):
        import leitor
        k = {"tipo": "unidade", "nome": "Leitor (teste)", "raiz": str(self.raiz)}
        origem = self.raiz.parent / "Serie Z - Volume 03.cbz"
        origem.write_bytes(b"conteudo do cbz")
        tam = leitor.copiar(k, "documents/Mangas/Serie Z", origem)
        destino = self.raiz / "documents" / "Mangas" / "Serie Z" / "Serie Z - Volume 03.cbz"
        self.assertEqual((tam, destino.read_bytes()), (15, b"conteudo do cbz"))
        origem.write_bytes(b"versao nova")                          # substitui o de mesmo nome
        leitor.copiar(k, "documents/Mangas/Serie Z", origem)
        self.assertEqual(destino.read_bytes(), b"versao nova")
        self.assertEqual(sorted(f.name for f in destino.parent.iterdir()), ["Serie Z - Volume 03.cbz"])   # sem .parcial

    def test_copiar_para_dispositivo(self):
        import leitor
        chamadas = []
        rodar = lambda acao, cam, arq="": chamadas.append((acao, cam, Path(arq).name)) or {"achou": True, "copiado": True, "tamanho": 15}   # noqa: E731
        k = {"tipo": "dispositivo", "nome": "Leitor", "_rodar": rodar}
        self.assertEqual(leitor.copiar(k, "Mangas e Livros/Mangas/Serie Z", Path("C:/x/Serie Z - Volume 03.cbz")), 15)
        self.assertEqual(chamadas, [("copiar", "Mangas e Livros/Mangas/Serie Z", "Serie Z - Volume 03.cbz")])
        k["_rodar"] = lambda *a: {"achou": True, "copiado": False, "tamanho": 3}
        with self.assertRaises(RuntimeError):
            leitor.copiar(k, "a", Path("C:/x/y.cbz"))

    def test_fila_de_envio(self):
        import gerar_cbz as g
        import leitor
        enviados = []
        originais = (leitor.encontrar, leitor.copiar, p._leitor_pronto, p.previa_envio, p.marcar_leitor, g.caminho_cbz)
        k = {"tipo": "unidade", "nome": "Leitor (teste)", "raiz": str(self.raiz)}
        leitor.copiar = lambda kk, pasta, arq: enviados.append((pasta, Path(arq).name)) or 1
        p._leitor_pronto = lambda: (k, "documents/Mangas")
        p.previa_envio = lambda t, vols=None: {"leitor": "Leitor", "destino": "x", "volumes": [
            {"volume": v, "bytes": 10, "ja_no_leitor": v == 2} for v in (vols or [1, 2, 3])]}
        p.marcar_leitor = lambda *a: None
        g.caminho_cbz = lambda raiz, t, v: Path(f"C:/cbz/{t} - Volume {v:02d}.cbz")
        try:
            p.limpar_fila_leitor()
            r1 = p.enviar_ao_leitor("Serie A", [1, 2, 3])                 # o 2 ja esta no leitor: fica de fora
            r2 = p.enviar_ao_leitor("Serie B", [1])                       # outro titulo entra na mesma fila
            for _ in range(100):
                if not p.estado_envio()["rodando"]:
                    break
                time.sleep(0.05)
            e = p.estado_envio()
        finally:
            leitor.encontrar, leitor.copiar, p._leitor_pronto, p.previa_envio, p.marcar_leitor, g.caminho_cbz = originais
        self.assertEqual((r1["volumes"], r2["volumes"]), ([1, 3], [1]))
        self.assertEqual([(x["titulo"], x["volume"], x["status"]) for x in e["itens"]],
                         [("Serie A", 1, "enviado"), ("Serie A", 3, "enviado"), ("Serie B", 1, "enviado")])
        self.assertEqual(enviados[0], ("documents/Mangas/Serie A", "Serie A - Volume 01.cbz"))
        p.limpar_fila_leitor()
        self.assertEqual(p.estado_envio()["itens"], [])

    def test_leitor_desatualizado(self):
        import os
        import gerar_cbz as g
        arq = self.raiz.parent / "cbz-desat" / "Serie Q" / "Serie Q - Volume 01.cbz"
        arq.parent.mkdir(parents=True, exist_ok=True)
        arq.write_bytes(b"versao 1")
        originais = (p.pasta_cbz, p.marcar_leitor)
        p.pasta_cbz = lambda: arq.parent.parent
        p.marcar_leitor = lambda *a: None
        try:
            gravar("leitor_versoes.json", {})
            p.marcar_enviado("Serie Q", 1)
            v = ler("leitor_versoes.json")
            self.assertFalse(p.leitor_desatualizado("Serie Q", 1, v, ["1"]))
            arq.write_bytes(b"versao 2, gerada de novo")                 # o .cbz foi gerado de novo
            os.utime(arq, (1, 2_000_000_000))
            self.assertTrue(p.leitor_desatualizado("Serie Q", 1, v, ["1"]))
            self.assertFalse(p.leitor_desatualizado("Serie Q", 1, v, []))  # caixinha desmarcada: nao avisa
        finally:
            p.pasta_cbz, p.marcar_leitor = originais

    def test_tamanhos_no_leitor(self):
        import leitor
        cbz = [{"caminho": "Serie Q/Serie Q - Volume 01.cbz", "tamanho": 123}]
        self.assertEqual(leitor.tamanhos_no_leitor(cbz, ["Serie Q"]), {"Serie Q": {1: 123}})

    def test_wifi(self):
        import leitor
        comandos = []

        def ssh(cmd):                                   # o 'Leitor' respondendo pelo SSH
            comandos.append(cmd)
            if cmd == "echo ok":
                return 0, "ok\n", ""
            if "find ." in cmd:
                return 0, "123|./Serie Q/Serie Q - Volume 01.cbz\n45|./solto.cbz\n", ""
            if "Nao Existe" in cmd:
                return 3, "", ""
            return 0, "D|0|Serie Q\nF|10|leia-me.txt\n", ""

        w = leitor.leitor_wifi("192.168.0.50", 2222, self.raiz, "/memoria")
        w["_ssh"] = ssh
        k = leitor.encontrar(rodar=lambda *a: {"achou": False}, letras=[], wifi=w)
        self.assertEqual((k["tipo"], k["host"], k["porta"]), ("wifi", "192.168.0.50", 2222))
        self.assertEqual(leitor.listar(k, "Mangas e Livros/Mangas"),
                         [{"nome": "leia-me.txt", "pasta": False, "tamanho": 10}, {"nome": "Serie Q", "pasta": True, "tamanho": 0}])
        self.assertIn("'/memoria/Mangas e Livros/Mangas'", comandos[-1])           # caminho entre aspas
        self.assertEqual(leitor.cbz_na_pasta(k, "Mangas e Livros/Mangas"),
                         [{"caminho": "Serie Q/Serie Q - Volume 01.cbz", "tamanho": 123}, {"caminho": "solto.cbz", "tamanho": 45}])
        self.assertIsNone(leitor.listar(k, "Nao Existe"))
        # nao responde: nao achou
        w["_ssh"] = lambda cmd: (255, "", "Connection timed out")
        self.assertIsNone(leitor.encontrar(rodar=lambda *a: {"achou": False}, letras=[], wifi=w))
        self.assertEqual(leitor._aspas("It's"), "'It'\\''s'")

    def test_copiar_pelo_wifi(self):
        import leitor
        leitor_falso = {}                                   # o que 'esta' no leitor: caminho -> tamanho
        comandos = []

        def ssh(cmd):
            comandos.append(cmd)
            if cmd.startswith("mkdir"):
                return 0, "", ""
            if cmd.startswith("stat"):
                cam = cmd.split("'")[1]
                return (0, f"{leitor_falso[cam]}\n", "") if cam in leitor_falso else (1, "", "nao existe")
            if cmd.startswith("mv"):
                de, para = cmd.split("'")[1], cmd.split("'")[3]
                leitor_falso[para] = leitor_falso.pop(de)
                return 0, "", ""
            return 1, "", "?"

        def sftp(cmds):
            origem, destino = cmds[0].split('"')[1], cmds[0].split('"')[3]
            leitor_falso[destino] = Path(origem).stat().st_size
            return 0, ""

        k = leitor.leitor_wifi("192.168.0.50", 2222, self.raiz, "/memoria")
        k.update(_ssh=ssh, _sftp=sftp)
        origem = self.raiz.parent / "Serie W - Volume 02.cbz"
        origem.write_bytes(b"x" * 1234)
        self.assertEqual(leitor.copiar(k, "Mangas e Livros/Mangas/Serie W", origem), 1234)
        self.assertEqual(leitor_falso, {"/memoria/Mangas e Livros/Mangas/Serie W/Serie W - Volume 02.cbz": 1234})
        self.assertTrue(comandos[0].startswith("mkdir -p '/memoria/Mangas e Livros/Mangas/Serie W'"))
        # chegou cortado (o leitor dormiu): erro e o nome certo nao aparece
        k["_sftp"] = lambda cmds: (leitor_falso.__setitem__(cmds[0].split('"')[3], 100), (0, ""))[1]
        leitor_falso.clear()
        with self.assertRaises(RuntimeError):
            leitor.copiar(k, "Mangas e Livros/Mangas/Serie W", origem)
        self.assertEqual(list(leitor_falso), ["/memoria/Mangas e Livros/Mangas/Serie W/Serie W - Volume 02.cbz.parcial"])

    def test_wifi_procura_a_pasta_do_koreader(self):
        # sem raiz guardada: o app procura a pasta 'koreader' no aparelho e usa a de cima dela
        import leitor
        respostas = {"echo ok": (0, "ok\n", "")}

        def ssh(cmd):
            if cmd == leitor.PROCURA_KOREADER:
                self.assertNotIn("find", cmd)              # so o shell: nem todo aparelho tem o find completo
                return 0, "/memoria/interna/koreader\n/memoria/koreader\n/memoria/koreader\n", ""
            return respostas.get(cmd, (0, "", ""))
        w = leitor.leitor_wifi("192.168.0.50", 2222, self.raiz)
        w["_ssh"] = ssh
        k = leitor.encontrar(rodar=lambda *a: {"achou": False}, letras=[], wifi=w)
        self.assertEqual((k["raiz"], k["raiz_nova"]), ("/memoria", True))
        self.assertEqual(leitor._caminho_wifi(k, "Mangas"), "/memoria/Mangas")
        # sem a pasta do KOReader: nao e um aparelho para o app
        w = leitor.leitor_wifi("192.168.0.50", 2222, self.raiz)
        w["_ssh"] = lambda cmd: (0, "ok\n", "") if cmd == "echo ok" else (0, "", "")
        self.assertIsNone(leitor.encontrar(rodar=lambda *a: {"achou": False}, letras=[], wifi=w))
        # unidade com letra: so com a pasta do KOReader
        outra = self.raiz.parent / "pendrive-qualquer"
        (outra / "documents").mkdir(parents=True, exist_ok=True)
        self.assertIsNone(leitor.unidade_leitor([str(outra)]))
        self.assertEqual(leitor.unidade_leitor([str(self.raiz)]), self.raiz)

    def test_nao_ligado(self):
        import leitor
        self.assertIsNone(leitor.encontrar(rodar=lambda *a: {"achou": False}, letras=[]))

    def test_estado_marca_a_caixinha(self):
        import leitor
        originais = (leitor.encontrar, p.titulos_da_biblioteca)
        leitor.encontrar = lambda *a, **k: {"tipo": "unidade", "nome": "Leitor (teste)", "raiz": str(self.raiz)}
        p.titulos_da_biblioteca = lambda: ["Serie Um"]
        try:
            gravar("config.json", {"leitor": {"pasta": "documents/Mangas"}})
            gravar("leitor_enviados.json", {})
            est = p.leitor_estado(forcar=True)
        finally:
            leitor.encontrar, p.titulos_da_biblioteca = originais
        self.assertEqual((est["ligado"], est["cbz"], est["marcados_agora"]), (True, 3, 2))
        self.assertEqual(ler("leitor_enviados.json"), {"Serie Um": ["1", "2"]})


if __name__ == "__main__":
    unittest.main()
