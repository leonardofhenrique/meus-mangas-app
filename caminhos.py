"""Onde ficam as coisas do Meus mangás.

  - AQUI:  a pasta do codigo (painel, icones, testes, documentacao)
  - DADOS: os dados da sua biblioteca (mapa de volumes, capas, configuracoes...).
           Nao vao para o Git. Os testes apontam para uma pasta temporaria com a
           variavel de ambiente MEUS_MANGAS_DADOS, para nunca mexer nos seus dados.
"""
import os
from pathlib import Path

VERSAO = "0.10.0"
AQUI = Path(__file__).resolve().parent
DADOS = Path(os.environ.get("MEUS_MANGAS_DADOS") or AQUI / "dados")
DADOS.mkdir(parents=True, exist_ok=True)
