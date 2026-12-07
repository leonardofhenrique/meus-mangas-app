# Histórico de versões — Meus mangás

Formato: [versionamento semântico](https://semver.org/lang/pt-BR/) — `MAIOR.MENOR.CORREÇÃO`.
Enquanto o primeiro número for 0, o app está em construção.

## [Rumo à 1.0] — em andamento

### Licença (07/12/2026)
- O app passa a ter licença **GPL v3** (arquivo `LICENSE`; resumo no README).

### Funcionamento do app (10/11/2026)
- O painel **não desliga mais com o app aberto e parado** (o Edge congela a página minimizada): desliga
  quando o app é fechado de verdade (aviso ao fechar) ou depois de 4 h sem notícia; se tiver caído, ao
  voltar a página religa o painel sozinha.
- **Abertura do app:** splash até a biblioteca aparecer; a última biblioteca guardada aparece na hora
  (`dados/ultima_biblioteca.json`) e a leitura nova atualiza por trás; tenta de novo sozinha; a procura
  do leitor só começa depois.

### Importação: o que veio (10/11/2026)
- Na prévia, cada `.cbz` ou pasta da série aparece como **volume fechado ou capítulos soltos**. Dá para
  mudar para a série toda ou item por item.
- **Só o volume fechado vira divisão "Volume importado" (✅).**
- Capítulo que já existe: o que veio de um volume fechado ganha.
- **Volume em pasta** (pasta com as páginas do volume inteiro) é importado como o `.cbz`: separado pelo
  `c001` das páginas ou pelo sumário. `.cbz` marcado como capítulo pega o número do nome do arquivo.
- Capítulos em pasta e volumes na mesma série agora importam juntos (se nenhum capítulo estiver nos dois).

### Importação: direto pelo Explorer (10/11/2026)
- Na aba Importar, **"Escolher pasta…"** e **"Escolher .cbz…"** (um ou vários, Ctrl/Shift): entra **só o
  que você escolheu**, mesmo que a pasta tenha outras coisas. A pasta pode ser de várias séries, de uma
  série, ou de **um capítulo / um volume só**. `.cbz` de séries diferentes viram séries separadas.
- As miniaturas aparecem também para o que foi escolhido no Explorer; a pasta de cima (ex.: Downloads)
  nunca é apagada.

### Divisão "conferida por você" (11/11/2026)
- Origem nova **"Conferida por você"**: volume que você conferiu no sumário do volume oficial conta como
  oficial (✅). Marca por faixa em ⋯ Mais ações › "Volumes conferidos no sumário oficial" (`1-25`, `todos`,
  `nenhum`); desmarcar volta à origem de antes. Mudar depois a faixa de um volume conferido o devolve a
  "Manual".
- A sua divisão "de olho" (Manual) ficou **neutra**: 🔵 "completa, com divisão manual", separada
  do 🟡 "completa, com estimativa".

### Sem dados pessoais no código (11/11/2026)
- Não há mais pasta de origem padrão com caminho pessoal: na primeira vez (sem pasta escolhida) a tela
  pede "Comece escolhendo onde estão seus mangás". A biblioteca padrão de quem ainda não escolheu passa a
  ser `Documentos\Meus mangás\Biblioteca` (e os .cbz ao lado). Quem já tem as pastas configuradas não
  percebe diferença.
- Exemplos da tela, mensagens e testes sem caminhos e IP reais.

### Fontes da internet e extensões (11/11/2026)
- Configurações › **Fontes da internet**: liga/desliga de cada fonte (MangaDex, Wikipedia, MangaUpdates,
  AniList), com para que serve e o que os termos de uso permitem. O app funciona com qualquer combinação.
- **Extensões**: fontes extras como arquivos `.py` numa pasta escolhida em Configurações, fora do app
  (divisão, capas, páginas por volume, link da série). Extensão com erro não derruba o app. Explicação em
  `docs/EXTENSOES.md`; exemplo em `docs/extensao_exemplo.py` (divisão lida de uma planilha sua).
- Os textos da tela (busca de divisão, estimativa, capas, "Série errada?") mostram as fontes que existem
  e estão ligadas; "Estimar pelas páginas" só aparece com uma fonte de páginas.
- Teste de rastros: com a lista de palavras proibidas da pasta de extensões, confere que nada dela
  aparece no app.

### Textos neutros (11/11/2026)
- Código, testes e documentação sem nomes de sites, caminhos pessoais ou casos pessoais; as origens nos
  testes viraram "Origem A" e "Origem B". O texto do envio ao leitor fala em **KOReader** (no leitor ou
  no celular).
- `ROADMAP.md` passou a ter só os planos do app; README e `docs/` revisados.
- A parte de envio virou **Leitor (KOReader)**: o aparelho é reconhecido pela **pasta do KOReader** (pelo
  cabo, como unidade ou dispositivo), não pelo nome; pelo Wi-Fi, a pasta onde fica o KOReader é procurada
  no aparelho na primeira vez e guardada. Serve para qualquer leitor de livros ou celular com KOReader.
- A verificação de rastros passou a conferir também a documentação.

### Volume ou capítulos lendo os arquivos (12/11/2026)
- Na prévia, o app recomenda **volume** para o que tem capa colorida e tamanho de volume, sumário ou lista
  de capítulos (`.cbz` ou pasta) e
  **capítulos** para o resto (`.cbz` sem essas páginas é separado e contado; pasta de capítulo é sempre
  capítulo). Só o volume vira divisão **"Volume importado"**.
- A sua divisão (no editor ou pela lista colada) e a divisão vinda de extensão aparecem todas como **"Manual"**.
- Selo no título: **"N de volume · M capítulos"** (de onde vieram os capítulos importados).

### A importação nunca apaga os originais (12/11/2026)
- Capítulos, `.cbz` e pastas de volume continuam na origem depois de importar (das pastas de origem ou
  do Explorer). O Desfazer só tira da biblioteca o que entrou.

### Etiquetas de origem (12/11/2026)
- A importação não guarda o nome da pasta de origem: o volume que veio fechado aparece como
  **"Volume importado"**.
- Só as fontes oficiais do app aparecem pelo nome. Extensão nunca: a sugestão dela é **"Outra fonte"** e a
  divisão aprovada vira **"Manual"**.

### Nome limpo sem lista de palavras (12/11/2026)
- O nome da série é limpo só pela **posição**: depois do número do volume, tudo sai; sem ele, saem 2 ou
  mais parênteses seguidos e o ano. Um parêntese sozinho no fim fica (pode ser do título): se já existe
  um título com o nome sem ele, junta com esse; senão, dá para corrigir na prévia.

### Marcação por extensão (12/11/2026)
- A base só sabe se cada coisa veio como volume fechado ou capítulos soltos; não põe marcas a mais nos
  capítulos nem tags a mais no `.cbz`.
- **Encaixes para uma extensão de marcação** (capacidade `opcoes`): ela acrescenta marcas aos capítulos
  importados e diz como aparecem: as opções da prévia (e um campo "por faixa"), o que entra na divisão,
  quem ganha quando o capítulo já existe, um selo e um item de menu no título, e a tag do `.cbz`.
  Sem extensão, nada disso aparece. Ver `docs/EXTENSOES.md`.

### Sem catálogo OPDS (11/11/2026)
- O catálogo OPDS (porta 8766) saiu: era lento, não organizava por série e ficava aberto para a rede.
  O envio sem cabo continua pelo Wi-Fi (SSH do KOReader). O app não abre mais nenhuma porta para a rede.

## [0.10.0] — 09/11/2026 — Enviar ao leitor pelo Wi-Fi

Testada de verdade: dois volumes pelo Wi-Fi (~25 s cada),
com o tamanho conferido no leitor.

- **Servidor SSH do KOReader** (porta 2222, "Login apenas com chave"): o app tem uma chave própria
  (`dados/leitor_ssh`, instalada uma vez pelo cabo em `koreader/settings/SSH/authorized_keys`).
- O painel procura o leitor **no cabo e no Wi-Fi** (o cabo tem preferência); topo: "📱 Leitor (Wi-Fi)"
  ou "(cabo)". IP e porta em Configurações › Leitor (sugere o último aparelho que abriu o catálogo).
- **Enviar ao leitor pelo Wi-Fi** com a mesma lista, a mesma fila e as mesmas telas do cabo, para
  `<pasta de mangás>/<Série>/<Título> - Volume XX.cbz`: SFTP como `.parcial`, confere o tamanho
  no leitor e só então renomeia.
- Ler o leitor pelo Wi-Fi: marca "Leitor" no que já está lá e confere as versões ("Leitor desatualizado").

## [0.9.0] — 09/11/2026 — Leitor

Testada de verdade com KOReader: envio pelo cabo e catálogo pelo Wi-Fi (num leitor de livros e no
celular).

### Achar o leitor
- Pelo cabo, como **unidade** (com letra) ou como **dispositivo** (MTP, pelo Shell do
  Windows). Topo do painel: "📱 Leitor · N .cbz".
- **Pasta de mangás** escolhida na primeira vez (sugere `Mangas e Livros/Mangas`; dá para navegar
  pelas pastas do leitor) em Configurações › Leitor.
- Ao olhar o leitor, marca a caixinha "Leitor" nos volumes que já estão lá (nunca apaga nada).

### Enviar ao leitor pelo cabo
- Para `<pasta>/<Título>/<Título> - Volume XX.cbz`; **lista para escolher vários volumes**
  (todos / nenhum / só os que não estão no leitor); "já está no leitor" → Substituir ou Pular.
- **Fila de envio** (vários títulos), mostrada no topo: na fila, enviando, enviado, erro.
- Grava `.parcial`, confere o tamanho e só então dá o nome certo.

### Catálogo OPDS pelo Wi-Fi
- `http://<ip do PC>:8766/opds` (servidor à parte, só ver e baixar; o painel continua só no PC):
  **Séries A–Z**, **Novos**, **Ainda não estão no leitor**; capas; baixar marca a caixinha "Leitor".
- Nome do arquivo no padrão `Título - Volume XX.cbz` com a opção **"Use server filenames"** do
  KOReader; registro de acessos em `dados/opds.log`.

### Leitor desatualizado
- O painel guarda qual versão do `.cbz` foi para o leitor (cabo, catálogo, ou pelo tamanho do
  arquivo que já estava lá) e marca **Leitor desatualizado** quando o `.cbz` muda; "Enviar de novo só esses".

## [0.8.0] — 09/11/2026 — Organizar em volumes e gerar `.cbz`

Testada de verdade com uma série de 16 volumes: 16 volumes organizados e 16 `.cbz` (~1,4 GB).

### Organizar em volumes (⋯ Mais ações)
- Os capítulos vão para `Título - Volume XX`; páginas numeradas sem recomeçar a cada capítulo.
- Volume montado com capítulos avulsos recebe a **capa oficial** como 1ª página (os de `.cbz` já têm).
- **Volume incompleto** (falta capítulo, marcado "faltam capítulos", parece incompleto): segunda
  tela — **Organizar também** ou **Deixar soltos**.
- Divisão mudou depois: organizar de novo põe cada capítulo no lugar (sem duplicar a capa).
- A Biblioteca e a importação enxergam os capítulos dentro de `Título - Volume XX`.

### Gerar `.cbz`
- Por volume ou de todos os organizados, em segundo plano, com andamento; em
  `D:\Mangas\CBZ\Título\Título - Volume XX.cbz` (pasta em Configurações).
- Sem compressão extra; gravado num `.tmp`, conferido e só então troca o antigo.
- Volume incompleto: segunda tela — **Gerar também** ou **Pular esses**.
- **Metadados** no seu padrão: `ComicInfo.xml` + comentário ComicBookInfo (Calibre) — título,
  série (inglês do MangaDex), número, desenhista, editora (americana se já saiu nos EUA), capítulos,
  gêneros, situação e **Mangas**. A 1ª tela mostra um resumo para conferir.
- Marcas **cbz** e **cbz desatualizado** (páginas ou metadados mudaram), com "Gerar de novo só esses".

### Correções
- As rotas de leitura `/api/biblioteca/…` davam 404: a **Lixeira da biblioteca** aparecia sempre
  vazia (os excluídos continuavam guardados em `.excluidos`).

## [0.7.0] — 08/11/2026 — Importar volumes

Testada de verdade com uma série de 14 volumes `.cbz` ( 10 deles sem o número do capítulo:
3,7 GB → 1,3 GB) e 20 séries por capítulos (1.971 capítulos).

### Volumes `.cbz`
- **Capítulos separados** pelo `c001` no nome de cada página; capítulo que atravessa dois volumes
  vira um só; página sem número (sumário, transição) fica com a vizinha.
- **Extras** (`c004x1`, `c004x2`) não viram capítulo: entram no fim do capítulo deles (quase
  sempre o último do volume), para o painel não acusar capítulo ou volume estranho.
- **Volume sem o número do capítulo:** lido pelo **sumário**, com o OCR do Windows (já vem no
  Windows). O começo de cada capítulo vem do título na página ("Summon 26: […]"), da página
  depois do "END" do anterior ou do número do sumário corrigido pelos vizinhos; páginas de
  transição (cartão cinza, página quase vazia) ficam com o capítulo anterior. Na prévia: a 1ª
  página de cada capítulo, como foi achado, ajuste de uma página para frente/trás e clique para
  ver grande. A leitura fica guardada (`dados/sumarios.json`).
- O `.cbz` só sai da origem quando **todos** os capítulos dele entram.
- `.cbz` **soltos** na raiz da origem viram uma série (pelo nome limpo).

### Divisão e títulos
- Volume que veio fechado entra na divisão como **"Volume importado"**, com **confiança máxima**
  (✅, fica fixo na estimativa). A prévia mostra o que muda na sua divisão; diferença só por um
  capítulo x.5 nas pontas não conta.
- **Volume fechado é melhor que capítulo avulso:** na prévia, o capítulo que veio do volume é
  recomendado para substituir o que veio por capítulo (e o contrário: manter).
- **Nomes limpos** (o que vem depois do número do volume, os parênteses do fim) e **um nome só** para o
  mesmo título vindo de origens diferentes (biblioteca › sua divisão › outras origens); dá para
  trocar o nome na prévia.

### Importar
- **Barra de andamento na prévia** (volume e etapa da leitura do sumário).
- Opção **"Apagar da origem os capítulos repetidos que não entrarem"** (desmarcada por padrão).
- Botão **Parar importação**: termina o capítulo atual e para; entra no histórico (dá para desfazer).
- Lista "Esperando nas origens" reorganizada (título, origem, o que tem; plural certo).

### Biblioteca
- **Excluir da biblioteca** (⋯ Mais ações): vai para a **lixeira da biblioteca**
  (`.excluidos`); Configurações › Lixeira da biblioteca: Restaurar ou Apagar de vez.

### Correções
- O painel reiniciava (código novo) no meio de uma importação ou prévia: agora espera ficar livre.
- "Refazer estimativa do zero" com o último volume oficial: erro '7'.

## [0.6.0] — 08/11/2026 — Importar capítulos

Primeira versão da parte **Importação**. Testada de verdade com duas séries
(202 e 38 capítulos).

- Aba **Importar**: o que está esperando nas origens, prévia (série ou coleção), comparação lado
  a lado de capítulo repetido (substituir / manter / aplicar a todos), andamento, espaço
  economizado e **Desfazer a última importação**.
- **Tratamento das imagens:** no máximo 1920 px de altura, JPEG 85 (configurável), fica o menor
  entre JPEG, PNG e o original, cor original.
- Importação segura: grava, confere e só então apaga a origem; erro num capítulo não mexe nele.
- **`serie.json`** em cada título da biblioteca (divisão, ids, de onde veio cada capítulo); a
  divisão que você já tinha passa para ele.
- **Modo biblioteca:** a aba Biblioteca mostra `D:\Mangas\Biblioteca` (só muda pela importação;
  sem "Atualizar"); liga na primeira importação e dá para voltar ao modo antigo.
- Testes novos: importação (imagens de verdade) e modo biblioteca.

### Correções
- Caminho vazio na importação era tratado como a pasta atual: agora é recusado.
- "Refazer estimativa do zero" dava erro quando o último volume já era oficial (erro '7').
- Página danificada no download não é importada: o capítulo fica
  na origem, inteiro, para baixar de novo.

## [0.5.0] — 08/11/2026 — parte Biblioteca

Primeira versão marcada. A parte **Biblioteca** está completa: lê as pastas de mangás que
você já tem e mostra tudo organizado, sem mover nada. A parte **Importação** é a próxima.

### Biblioteca
- Grade de capas ou lista, filtros (situação, qualidade da divisão, divisão, atenção,
  formato, lançamentos, Leitor), ordenação e painel do título com seções recolhíveis.
- Várias pastas de mangás; título em duas pastas marcado "duplicado em outra pasta".
- Formato de cada título (por capítulos / volume completo / misto), detectado pelo nome
  primeiro e corrigível.
- Capítulos incompletos (🟥 vazio, 🟧 conferir) e possíveis duplicados, com "não é".

### Divisão em volumes
- Busca automática (MangaDex, Wikipedia e outras fontes) com comparação e aprovação.
- Estimativa pelas páginas de cada volume com proporção aprendida por título, corte pela
  soma acumulada, nunca acima de 100%, volumes oficiais fixos, série completa fechando no
  último capítulo e tratamento de edição especial.
- Divisão manual arrastando capítulos, "faltam capítulos", colar lista (faixas **e**
  capítulos separados por vírgula), agrupar pela média e Desfazer.
- Origem guardada por volume e selo de qualidade (✅ 🟡 🟠 🔴).
- "Série errada? Escolher a certa" (ex.: escolher a versão em volumes de uma série).

### Informações da série
- Situação, lançamentos por país (Japão/Coreia, EUA, Brasil) e capas (americana antes da japonesa).
- **Anime:** temporadas, episódios e situação (AniList) e onde o anime para no mangá
  (MangaUpdates), com o volume tirado do seu mapa; manhwa mostra a versão original;
  capítulo digitável à mão.

### Revisar
- Aba com tudo o que precisa de atenção, "Estou ciente" (3/7/30 dias ou até mudar) e
  "N adiados · mostrar".
- Procurar volumes novos em todos, um por vez, e automático a cada 7, 15 ou 30 dias (ou nunca).

### App
- Servidor local com fila de buscas; lista do que está sendo buscado no topo ("N buscando…");
  busca com erro não fica presa no contador.
- App do Edge com ícone nítido, link `meusmangas://`, liga sozinho, desliga ao fechar (mas
  não no meio de uma busca) e se atualiza quando o código muda.
- Topo com largura fixa entre as abas; versão no rodapé.

### Projeto
- Dados da biblioteca em `dados/` e arquivos da primeira fase em `antigos/` (nenhum dos dois vai para o Git).
- Documentação: `README.md`, `docs/DECISOES.md`, `docs/DADOS.md`.
- Testes automatizados (`python testes/rodar.py`), sem mexer nos seus dados.
- Repositório Git privado com a tag `v0.5.0`.
