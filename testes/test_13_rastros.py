"""Rastros: o que nao pode aparecer no app (item 4b).

A lista de palavras proibidas NAO fica no app (seria ela mesma um rastro): fica num arquivo
proibidos.txt na pasta de extensoes; o rodar.py passa o caminho em MEUS_MANGAS_RASTROS. Sem a lista,
o teste e pulado. Confere todos os arquivos de texto do app que vao para o git.
"""
import os
import subprocess
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
LISTA = os.environ.get("MEUS_MANGAS_RASTROS")
TEXTO = {".py", ".html", ".js", ".json", ".md", ".txt", ".bat", ".ps1", ".webmanifest", ".css", ".gitignore"}


def arquivos_do_app():
    r = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=RAIZ,
                       capture_output=True, text=True, encoding="utf-8")
    nomes = [n for n in r.stdout.splitlines() if n]
    return [RAIZ / n for n in nomes if (Path(n).suffix.lower() in TEXTO or Path(n).name in TEXTO)
            and (RAIZ / n).is_file()]


@unittest.skipUnless(LISTA and Path(LISTA).is_file(), "sem a lista de palavras proibidas")
class Rastros(unittest.TestCase):
    def test_nenhuma_palavra_proibida_no_app(self):
        termos = [t.strip() for t in Path(LISTA).read_text(encoding="utf-8").splitlines()
                  if t.strip() and not t.strip().startswith("#")]
        self.assertTrue(termos, "a lista de palavras proibidas está vazia")
        arquivos = arquivos_do_app()
        # sem git (ex.: copia de teste) a lista viria vazia e o teste passaria sem conferir nada
        self.assertGreater(len(arquivos), 20, "não achei os arquivos do app (o git está instalado?)")
        self.assertIn("painel_mangas.py", [a.name for a in arquivos])
        achados = []
        for arq in arquivos:
            texto = arq.read_text(encoding="utf-8", errors="replace").lower()
            for t in termos:
                if t.lower() in texto:
                    achados.append(f"{arq.relative_to(RAIZ)}: {t}")
        self.assertEqual(achados, [], "rastro no app:\n" + "\n".join(achados))


if __name__ == "__main__":
    unittest.main()
