"""Roda todos os testes do Meus mangás.

    python testes/rodar.py            -> testes normais (sem internet; ~20 s)
    python testes/rodar.py internet   -> tambem confere os sites de verdade (mais lento)

Se a sua configuracao tiver uma pasta de extensoes, roda tambem os teste_*.py de la e a
verificacao de rastros com a lista proibidos.txt de la.

Os testes usam uma biblioteca falsa numa pasta temporaria e um painel de teste numa porta
separada. No fim, confere que nada em dados/ (os seus dados) foi mexido.
"""
import os
import sys
import time
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
DADOS_REAIS = AQUI.parent / "dados"


def foto_dos_dados():
    if not DADOS_REAIS.exists():
        return {}
    return {str(f.relative_to(DADOS_REAIS)): (f.stat().st_size, f.stat().st_mtime_ns)
            for f in DADOS_REAIS.rglob("*") if f.is_file() and f.name != "reinicio.log"}


class Resultado(unittest.TextTestResult):
    """Mostra um grupo por arquivo de teste, com ✅/❌ e o nome em português."""

    def startTest(self, test):
        grupo = sys.modules[type(test).__module__].__doc__.strip().splitlines()[0]
        if grupo != getattr(self, "_grupo", None):
            self._grupo = grupo
            self.stream.writeln(f"\n▶ {grupo}")
        super().startTest(test)

    def getDescription(self, test):
        return "   " + test._testMethodName.removeprefix("test_").replace("_", " ")


def pasta_extensoes_real():
    """A pasta de extensoes da SUA configuracao (so leitura)."""
    import json
    try:
        p = json.loads((DADOS_REAIS / "config.json").read_text(encoding="utf-8")).get("pasta_extensoes")
    except (OSError, ValueError):
        return None
    return Path(p) if p and Path(p).is_dir() else None


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    if "internet" in sys.argv[1:]:
        os.environ["MEUS_MANGAS_TESTE_INTERNET"] = "1"
    sys.path.insert(0, str(AQUI))
    sys.path.insert(0, str(AQUI.parent))
    antes = foto_dos_dados()
    inicio = time.time()
    ext = pasta_extensoes_real()
    if ext and (ext / "proibidos.txt").is_file():
        os.environ["MEUS_MANGAS_RASTROS"] = str(ext / "proibidos.txt")
    testes = unittest.defaultTestLoader.discover(str(AQUI), pattern="test_*.py", top_level_dir=str(AQUI))
    if ext and any(ext.glob("teste_*.py")):
        testes.addTests(unittest.defaultTestLoader.discover(str(ext), pattern="teste_*.py", top_level_dir=str(ext)))
    r = unittest.TextTestRunner(resultclass=Resultado, verbosity=2, stream=sys.stdout).run(testes)
    mexeu = antes != foto_dos_dados()
    print("\n" + "=" * 60)
    if mexeu:
        print("❌ ATENÇÃO: algum arquivo em dados/ mudou durante os testes!")
    if r.wasSuccessful() and not mexeu:
        pulados = f" ({len(r.skipped)} pulados)" if r.skipped else ""
        print(f"✅ Tudo certo: {r.testsRun} testes em {time.time() - inicio:.0f} s{pulados}. Seus dados não foram tocados.")
        return 0
    print(f"❌ Algo quebrou: {len(r.failures)} falha(s), {len(r.errors)} erro(s). Veja os detalhes acima.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
