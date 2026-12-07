"""Tela: o painel de teste aberto no Edge invisivel (sem janela), com as verificacoes de tela.js."""
import json
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from apoio import ligar_painel, p, preparar

AQUI = Path(__file__).resolve().parent
COLETOR = ("<script>window.__erros=[];addEventListener('error',e=>__erros.push(String(e.message)));"
           "addEventListener('unhandledrejection',e=>__erros.push('promessa: '+String(e.reason)));</script>")
RESULTADO = {}


class HandlerDeTeste(p.Handler):
    """O painel de sempre, com os testes de tela colados na pagina."""

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            html = (p.AQUI / "painel_mangas.html").read_text(encoding="utf-8")
            html = html.replace("<head>", "<head>" + COLETOR, 1)
            html = html.replace("</body>", '<script src="/__testes.js"></script></body>', 1)
            return self._enviar(html, "text/html")
        if self.path == "/__testes.js":
            return self._enviar((AQUI / "tela.js").read_text(encoding="utf-8"), "application/javascript")
        return super().do_GET()

    def do_POST(self):
        if self.path == "/__resultado":
            RESULTADO["r"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            return self._enviar("{}", "application/json")
        return super().do_POST()


def edge():
    return next((str(e) for e in p.EDGE if e.exists()), None)


def fechar_edges_de_teste(perfil=None):
    """Fecha o Edge sem janela que o teste abriu. O processo que o teste inicia passa a pagina para
    outro e sai: o 'taskkill' nele deixava o navegador de verdade rodando (centenas de processos e
    GBs de memoria depois de varias rodadas, 12/11/2026). Por isso fecha pelo PERFIL temporario
    (so os do teste: 'meus_mangas_edge_'; sem 'perfil', todos os que sobraram de rodadas antigas)."""
    alvo = str(perfil) if perfil else "meus_mangas_edge_"
    script = ("Get-CimInstance Win32_Process -Filter \"Name='msedge.exe'\" | "
              "Where-Object { $_.CommandLine -like '*" + alvo.replace("'", "''") + "*' } | "
              "ForEach-Object { Invoke-CimMethod -InputObject $_ -MethodName Terminate | Out-Null }")
    subprocess.run(["powershell.exe", "-NoProfile", "-Command", script], capture_output=True, timeout=60,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


@unittest.skipUnless(edge(), "Microsoft Edge não encontrado")
class Tela(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        preparar()
        RESULTADO.clear()
        servidor, url = ligar_painel(HandlerDeTeste)
        perfil = tempfile.mkdtemp(prefix="meus_mangas_edge_")
        proc = subprocess.Popen([edge(), "--headless=new", "--disable-gpu", "--no-first-run",
                                 "--no-default-browser-check", f"--user-data-dir={perfil}",
                                 "--window-size=1400,900", url + "/"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            fim = time.time() + 60
            while "r" not in RESULTADO and time.time() < fim:
                time.sleep(0.2)
        finally:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                pass
            fechar_edges_de_teste(perfil)
            servidor.shutdown()
            servidor.server_close()
            time.sleep(0.5)
            shutil.rmtree(perfil, ignore_errors=True)
        cls.r = RESULTADO.get("r")

    def test_a_pagina_respondeu(self):
        self.assertIsNotNone(self.r, "a página de teste não mandou o resultado em 60 s")

    def test_sem_erros_de_javascript(self):
        # ex.: a variavel duplicada que ja deixou a pagina em branco
        self.assertEqual((self.r or {}).get("erros"), [])

    def test_verificacoes_da_tela(self):
        if not self.r:
            self.skipTest("sem resultado da página")
        self.assertGreaterEqual(len(self.r["resultados"]), 20)
        for item in self.r["resultados"]:
            with self.subTest(item["nome"]):
                self.assertTrue(item["ok"], item["detalhe"])


if __name__ == "__main__":
    unittest.main()
