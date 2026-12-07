"""Extensao de exemplo: a divisao em volumes vem de uma planilha sua (divisoes.csv).

Para usar: copie este arquivo para a sua pasta de extensoes (Configuracoes > Fontes da internet)
e crie, na mesma pasta, um divisoes.csv assim (separado por ponto e virgula):

    titulo;volume;de;ate
    Minha Serie;1;1;5
    Minha Serie;2;6;11

Em "Buscar divisao" do titulo aparece mais uma sugestao, "Planilha sua", para voce comparar e aprovar.
Explicacao de como uma extensao funciona: docs/EXTENSOES.md (e o comeco de fontes.py).
"""
import csv
from pathlib import Path

FONTE = {
    "id": "planilha",
    "nome": "Planilha sua",
    "descricao": "divisão em volumes lida do divisoes.csv da pasta de extensões",
    "termos": "seus próprios dados",
}

PLANILHA = Path(__file__).with_name("divisoes.csv")


def divisao(titulo, nomes):
    """Devolve {"fonte", "volumes": {"1": [de, ate], ...}} das linhas desse titulo."""
    resultado = {"fonte": FONTE["nome"], "volumes": {}}
    if not PLANILHA.is_file():
        resultado["aviso"] = "falta o divisoes.csv na pasta de extensões"
        return resultado
    procurados = {titulo.casefold(), *(n.casefold() for n in nomes or ())}
    with PLANILHA.open(encoding="utf-8-sig", newline="") as f:
        for linha in csv.DictReader(f, delimiter=";"):
            if (linha.get("titulo") or "").strip().casefold() in procurados:
                resultado["volumes"][str(int(linha["volume"]))] = [float(linha["de"]), float(linha["ate"])]
    if not resultado["volumes"]:
        resultado["aviso"] = "esse título não está na planilha"
    return resultado
