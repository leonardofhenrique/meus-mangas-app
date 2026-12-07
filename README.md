# Meus mangás — v0.10

Painel local para organizar uma coleção de mangás baixados: mostra cada título com capa,
volumes, capítulos, lançamentos e anime, e avisa o que precisa de atenção.

O app é dividido em partes:

| Parte | Situação | O que faz |
|---|---|---|
| **Biblioteca** | ✅ pronta (v0.5) | Lê as pastas de mangás que você já tem e mostra tudo organizado por volume, sem mover nada. |
| **Importação** | ✅ 0.6 (capítulos) · ✅ 0.7 (volumes `.cbz`) · ✅ 0.8 (organizar e gerar `.cbz`) | Leva os mangás das pastas de origem para a biblioteca organizada, tratando as imagens (os originais nunca são apagados); separa os volumes `.cbz` em capítulos (pelo sumário, quando precisa); organiza em `Título - Volume XX` e gera um `.cbz` por volume com metadados. Planejamento no [ROADMAP](ROADMAP.md). |
| **KOReader** | ✅ 0.9 · ✅ 0.10 (Wi-Fi) | Envia os `.cbz` ao leitor de livros ou celular com KOReader pelo cabo **ou pelo Wi-Fi** (Servidor SSH do KOReader), com lista de escolha e fila; avisa quando o que está no leitor ficou desatualizado. |

Tudo roda no seu computador: um servidor Python pequeno (`painel_mangas.py`) e uma
página (`painel_mangas.html`) aberta no Edge como aplicativo.

---

## Como abrir

| Jeito | O que acontece |
|---|---|
| **Meus mangás** no menu Iniciar ou na barra de tarefas (app instalado pelo Edge) | Se o painel estiver desligado, mostra "Ligando o painel…" e liga sozinho pelo link `meusmangas://`. |
| `Meus mangás (app).lnk` ou `Abrir painel (app).bat` | Liga o painel sem janela preta e abre o app. Ao fechar o app, o painel desliga sozinho. |
| `Meus mangás (navegador).lnk` ou `Abrir painel no navegador.bat` | Liga com a janela do console visível (útil para ver erros) e abre no navegador. |
| `python painel_mangas.py` | O mesmo, pela linha de comando. Endereço: <http://localhost:8765>. |

O painel **se atualiza sozinho** quando o código muda (reinicia em segundo plano; log em `dados/reinicio.log`).

## As abas

- **Biblioteca** — grade de capas (ou lista) com filtros, ordenação e o painel do título:
  volumes e capítulos, origem da divisão, qualidade, lançamentos, anime, ações
  (dividir manualmente, colar lista, estimar pelas páginas, procurar volumes novos, série errada…).
- **Revisar** — tudo o que precisa de atenção (sugestões de divisão, volume novo, capítulos
  incompletos, duplicados, volume que parece incompleto…), com **Estou ciente** para esconder
  por um tempo, e o botão **Procurar volumes novos em todos**.
- **Importar** — o que está esperando nas origens, prévia (com a comparação de capítulos
  repetidos), importação com andamento, espaço economizado e **Desfazer**.
- **Configurações** — tema e largura, origens / pastas de mangás, pasta da biblioteca, o que a
  aba Biblioteca mostra (biblioteca organizada ou origens), qualidade do JPEG, de quanto em
  quanto tempo procurar volumes novos, leitura automática das pastas, capas que faltam e
  alertas ignorados.

## Requisitos

- Windows 10/11 com o **Microsoft Edge**.
- **Python 3.12** com o **Pillow** (tratamento das imagens na importação e `gerar_icones.py`).
- Internet para buscar divisões, capas, lançamentos e anime (MangaDex, MangaUpdates, Wikipedia
  e AniList; dá para desligar cada uma e acrescentar outras como extensões — ver
  [docs/EXTENSOES.md](docs/EXTENSOES.md)). Sem internet o painel abre e mostra o que já tem.

## Pastas do projeto

| Pasta / arquivo | O que é | Vai para o Git? |
|---|---|---|
| `painel_mangas.py` | servidor, regras da biblioteca e lançador | sim |
| `painel_mangas.html` | a tela inteira (HTML + CSS + JavaScript) | sim |
| `fontes.py` | fontes da internet: liga/desliga e extensões | sim |
| `buscar_divisao.py` | busca da divisão capítulo → volume (MangaDex, Wikipedia e extensões) | sim |
| `estimativa_paginas.py` | estimativa da divisão pelas páginas de cada volume (fonte de páginas) | sim |
| `info_serie.py` | situação da série, lançamentos por país e anime | sim |
| `capas.py` | capas da série e dos volumes | sim |
| `importacao.py` | importação: tratar imagens, ler as origens (pastas e `.cbz`), nomes, importar, parar, desfazer, `serie.json` | sim |
| `sumario.py`, `ocr_windows.ps1` | separa em capítulos o volume sem número de capítulo, lendo o sumário com o OCR do Windows | sim |
| `organizar.py` | "Organizar em volumes": pastas `Título - Volume XX`, páginas seguidas, capa | sim |
| `gerar_cbz.py`, `metadados.py` | gera os `.cbz` dos volumes e os metadados (`ComicInfo.xml` + ComicBookInfo) | sim |
| `leitor.py`, `leitor_windows.ps1` | acha o leitor pelo cabo (unidade ou dispositivo MTP) ou pelo Wi-Fi (SSH/SFTP do KOReader), lista e copia os `.cbz` | sim |
| `caminhos.py` | onde ficam o código e os dados, e a versão do app | sim |
| `gerar_icones.py`, `icone/` | ícone do app, manifesto e telas do aplicativo | sim |
| `testes/` | testes automatizados | sim |
| `docs/` | decisões, dados e extensões | sim |
| `dados/` | **os dados da sua biblioteca** (mapa de volumes, capas, configurações…) | **não** |
| `antigos/` | scripts e cópias da primeira fase, guardados para emergência | **não** |

Como o app usa cada arquivo de `dados/`: [docs/DADOS.md](docs/DADOS.md).
Por que as coisas funcionam do jeito que funcionam: [docs/DECISOES.md](docs/DECISOES.md).

## Testes

```bash
python testes/rodar.py
```

ou dois cliques em `Rodar testes.bat`. Os testes criam uma biblioteca falsa numa pasta
temporária e sobem um painel de teste numa porta separada: **nunca** mexem nos seus
mangás nem em `dados/`. A parte de tela usa o Edge sem janela.

Para conferir também os sites de verdade (mais lento; depende da internet):

```bash
python testes/rodar.py internet
```

## Versões

Versionamento semântico (`MAIOR.MENOR.CORREÇÃO`): `0.x` enquanto o app está em construção;
a parte nova sobe o número do meio (a Importação começou na 0.6); correções sobem o último
(0.5.1); a **1.0** é quando você considerar o app completo. Histórico em [CHANGELOG.md](CHANGELOG.md).

## Licença

Este programa é software livre: você pode usar, estudar, mudar e distribuir, nos termos da
**GNU General Public License, versão 3** (GPL v3). Quem distribuir uma versão modificada precisa
manter o código aberto, com a mesma licença. Texto completo em [LICENSE](LICENSE).

Copyright (C) 2026 Leonardo Fonseca
