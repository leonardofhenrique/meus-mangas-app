# Decisões — Meus mangás v0.5 (parte Biblioteca)

O que combinamos e **por quê**. Quando uma regra parecer estranha no código, a explicação
deve estar aqui. Decisões da parte de Importação (nomes de pasta, metadados do `.cbz`,
Calibre) ficam nas seções 6 a 8 abaixo.

Princípio geral: **o painel nunca muda nada sozinho.** Buscas e estimativas viram
*sugestões*; o mapa de volumes só muda quando você aprova, e toda mudança tem **Desfazer**.
Nenhuma pasta de mangá é movida pela parte Biblioteca.

---

## 1. Leitura das pastas

- **Pastas de mangás:** escolhidas por você na primeira vez; dá para ter várias (Configurações).
  Título que aparece em mais de uma pasta ganha a tag **"duplicado em outra pasta"**.
- **Capítulo** = cada subpasta do título; capítulos já dentro de `Volume NN` também contam.
  O número vem do fim do nome (`Chapter 12.5` → 12.5). **Páginas** = imagens da pasta.
- **Formato do título** (`por capítulos`, `volume completo`, `misto`):
  1. **o nome manda:** se a maioria das pastas se chama `Chapter`/`Ch`/`Cap`/`Episode` N,
     é **por capítulos**, mesmo com pastas grandes (manhwa tem capítulos longos — foi um erro
     antigo);
  2. senão, nomes `v`/`vol`/`volume` N ou pastas com mediana ≥ 70 páginas = **volume completo**;
  3. `.cbz`/`.zip` junto de pastas de capítulo = **misto**.
  Dá para corrigir em ⋯ Mais ações › Formato (vazio volta ao automático).
- **Capítulos incompletos:** "normal" = percentil 75 do tamanho dos capítulos inteiros
  (cada mangá tem seu tamanho). 🟥 **3 páginas ou menos** = vazio (com certeza quebrado);
  🟧 **menos da metade do normal** = conferir. Extras (x.5) não entram. Em títulos de volume
  inteiro (normal ≥ 90 páginas) só o 🟥 vale. "Não está incompleto" guarda o nome **e o
  tamanho**: se você baixar de novo e o tamanho mudar, o alerta volta.
- **Duplicados:** capítulo x inteiro **e** 2 ou mais partes x.1, x.2… = provável duplicado.
  "Não é duplicado" guarda o grupo; se aparecer parte nova, o alerta volta.

## 2. Divisão em volumes

### 2.1 Fontes
- **Busca automática:** as fontes ligadas (`fontes.py`): MangaDex (volumes marcados nos capítulos),
  Wikipedia (tabelas `Graphic novel list`) e as extensões com divisão. São comparadas; a
  **recomendada** é a que mais concorda com as outras, depois a que não é só MangaDex,
  depois a com mais volumes. Nada muda até você clicar **Usar esta**.
- **Série certa:** entre séries de nome parecido, prefere a que tem todas as palavras
  marcantes do nome (ex.: Testament **STORM!** → 嵐!). Se mesmo assim errar,
  **"Série errada? Escolher a certa"** fixa pelo link do MangaDex (ou de uma extensão que reconheça o link)
  (`dados/series_fixas.json`); vazio volta à busca automática.
- **Origem por volume:** cada volume guarda de onde veio (MangaDex, Wikipedia, extensões,
  Estimativa, Manual, Média dos volumes, Suas pastas, Volume importado…). "Site oficial" =
  MangaDex, Wikipedia, Volume importado ou Conferida por você.
- **Nome das fontes na tela:** só as fontes oficiais do app aparecem pelo nome (para você saber qual
  escolheu). Extensão **nunca** aparece pelo nome: a sugestão dela é "Outra fonte" e a divisão aprovada
  vira "Manual" (🔵; conferida no sumário vira ✅). Se uma fonte do app deixar de ser
  oficial, passa a seguir essa mesma regra.

### 2.2 Estimativa pelas páginas
Usada quando nenhum site tem a divisão. Pede as **páginas de cada volume** a uma fonte com essa
capacidade (uma extensão; ver `docs/EXTENSOES.md`). Sem ela, a opção não aparece.
- **Proporção aprendida:** quanto os *seus* capítulos ocupam do volume publicado, medido no
  próprio título (soma das páginas dos capítulos ÷ soma das páginas dos volumes, só volumes
  completos e entre 50% e 105%). Usa os volumes de site oficial se houver **4 ou mais**; senão,
  todos os volumes do mapa. Com menos de 2 medidas, usa o padrão de **90%**. Limitada entre
  75% e 100%.
- **Corte pela soma acumulada:** cada volume termina onde a soma acumulada dos capítulos
  fica mais perto de *proporção × páginas acumuladas* (o erro não se acumula de volume em volume).
- **Nunca passa de 100%** das páginas do volume.
- **Volumes de site oficial ficam fixos**, inclusive no "Refazer estimativa do zero"; a
  conta recomeça depois deles e não invade o próximo volume confirmado.
- **Série completa termina no último capítulo:** o que sobra entra no último volume se couber;
  se não fechar, tenta encher cada volume até 100% (a regra antiga), e só usa se fechar certinho.
- **Extras (x.5)** ficam junto do capítulo inteiro anterior.
- **Acima de 95% ou abaixo de 80%** = só aviso ("⚠ conferir"), não bloqueia. Último volume
  com menos de 75% = "provavelmente ainda faltam capítulos dele".
- *Por quê:* a regra antiga (cortar em 95% fixo) falhou em duas séries; cada
  título tem sua proporção (observado 86–97%).
- **Edição especial:** a fonte de páginas deve preferir a edição normal (a especial, com brinde,
  tem páginas a mais). Volume com mais de **1,3×** a mediana dos vizinhos (até 3 de cada
  lado) usa a mediana; o valor original fica guardado em `_ajustes`
  (ex.: Heavy Knight vol. 6: 253 → 167).
- Por padrão estima **só depois do último volume do mapa**; "Refazer estimativa do zero"
  recalcula tudo (menos os fixos).

### 2.3 Divisão manual
- **Um nome só:** a divisão feita no editor, a lista colada e a que veio de uma extensão aparecem como
  **"Manual"** (12/11/2026).
- **Dividir manualmente:** arrastar capítulos entre volumes, com contador de páginas e a
  caixinha **"faltam capítulos"** (marca o volume como incompleto de propósito).
- **Colar lista de volumes:** um volume por linha. Aceita faixas (`vol 1 -- 1 - 9`,
  `Vol. 1: 1-9`, `Volume 1 = caps 1 a 9`) **e capítulos separados por vírgula**
  (`Volume 1 - 0, 1, 2, 3`): o volume vai do menor ao maior capítulo citado. Linhas sem
  número (cabeçalho) são ignoradas; as que não forem entendidas aparecem antes de abrir.
  Sempre abre no editor para conferir antes de salvar.
- **Agrupar capítulos soltos** pela média de páginas dos seus volumes anteriores (vira sugestão).

### 2.4 Qualidade da divisão
- ✅ **perfeita:** todos os volumes de site oficial e nada fora do lugar.
- 🟡 **completa, estimada ou sua:** cobre tudo, mas algum volume é estimativa/manual/lista.
- 🟠 **incompleta:** falta volume no meio, capítulo solto no meio dos volumes, volume marcado
  "faltam capítulos", ou já saiu um volume novo e há capítulos soltos depois do último.
- 🔴 **sem divisão.**
- Aviso **"parece incompleto?"**: último volume com menos de 75% das páginas da média dos 3
  anteriores (só sugestão).

## 3. Informações da série

- **Situação** (em andamento / completa / em hiato / cancelada): MangaDex, com o
  MangaUpdates como segunda opinião.
- **Lançamentos:** Japão (ou Coreia/China quando o original é manhwa/manhua) e EUA pelo
  MangaUpdates; a Wikipedia completa com a **data** só quando o número bate (evita pegar a
  light novel); Brasil = editora pela Wikipedia em português ("nº não informado" quase sempre).
- **Capas:** se o próprio volume vem inteiro numa pasta, usa a 1ª página dele; senão, MangaDex
  (a série com **mais capas** entre as de nome parecido — evita versões coloridas e spin-offs),
  **capa americana antes da japonesa**, miniatura de 512 px; se faltar, as extensões de capas.
  O endereço leva a data do arquivo (`?v=`), então capa trocada aparece na hora.
- **Anime** (linha 📺 no título):
  - **onde o anime para:** campo *Anime Start/End Chapter* do **MangaUpdates**; usa o maior
    capítulo citado no "termina" (a temporada mais recente). Se só tiver o volume
    (ex.: "Vol 9"), mostra o volume;
  - **temporadas, episódios, ano e situação:** **AniList** (anime ligado ao mangá como
    adaptação/alternativa; música não conta). O parêntese do fim do nome da pasta
    sai antes de buscar;
  - **volume:** tirado do *seu* mapa, com "continuar no cap. X (vol. Y)";
  - **manhwa/manhua/webcomic:** mostra "cap. X da versão manhwa (original)" e **não** tenta
    achar o volume — a numeração da versão original não bate com a das edições em volume;
  - se o MangaUpdates não souber ou errar, **⋯ Mais ações › Anime: onde para no mangá**
    (vazio volta ao MangaUpdates). *Cuidado conhecido:* o MangaUpdates às vezes não tem a
    temporada mais nova (às vezes só informa o fim da 1ª).

## 4. Revisar e avisos

- **Estou ciente:** esconde o aviso por **3, 7 ou 30 dias** ou **até mudar algo**. Guarda o
  *estado* do aviso: se o problema mudar, ele volta antes do prazo. Não conta no número
  vermelho da aba (que só aparece com 1 ou mais). "N adiados · mostrar" lista os escondidos.
  *Por quê:* você não gosta de ver notificação pendente, mas o aviso precisa existir.
- **Procurar volumes novos:** nos títulos **em andamento** (ou em hiato) que já têm divisão,
  **um por vez**, com pausa entre os sites. Só vira aviso 🆕 quando alguma fonte tem volume
  maior que o último do mapa. Automático **a cada 7, 15 ou 30 dias, ou nunca**
  (Configurações; padrão 30), contando da última busca, e pelo botão a qualquer hora.
  *Por quê:* toda semana é cedo demais para o ritmo de lançamento de mangá.

## 5. Funcionamento do app

- **Servidor local** na porta 8765, só em `127.0.0.1`. Uma **fila** faz as buscas na internet
  uma de cada vez (2 s de pausa entre elas), para ser educado com os sites.
- **"N buscando…"** no topo mostra o título e o tipo da busca; clicando, lista o que está
  buscando agora, na fila e com erro (clicar abre o título). **Busca com erro não conta
  como buscando** (antes ela ficava presa no contador).
- **Gravação segura:** os arquivos de dados são gravados num `.tmp` e trocados de uma vez.
- **Modo `--sozinho`** (lançador do app): roda sem console (`pythonw`); a página manda um
  sinal (`/api/ping`) a cada 20 s; sem sinal por 150 s o painel desliga — **mas não com busca
  em andamento** (fila, busca geral ou qualquer título buscando).
- **Reinício automático:** quando um `.py` muda, o painel liga um novo processo
  independente (sobrevive ao fechamento do pai) e sai; o novo tenta a porta até ela liberar.
- **Link `meusmangas://`** registrado só para o seu usuário: o app instalado, aberto com o
  painel desligado, mostra "Ligando o painel…" (service worker) e liga o Python por esse link.
- **App do Edge (PWA):** instalado pelo manifesto; é o que deixa o **ícone nítido** na barra
  (ícones menores redesenhados à mão foram descartados por perder a cara do desenho original).
- **Layout:** só a área de conteúdo rola (o topo e o rodapé ficam fixos) e ela sempre reserva
  o espaço da barra de rolagem — assim **o topo não muda de largura entre as abas**.
- **Janelas do próprio painel** para confirmar/avisar/perguntar, no lugar das caixas do navegador.
- **Versão** no rodapé ("Meus mangás v0.5"); vem de `caminhos.py`.

## 6. Importação (0.6 e 0.7)

- **Volume ou capítulos, lendo os arquivos** (12/11/2026): na prévia, o app recomenda pelo conteúdo:
  `.cbz` com **capa colorida** e mais **um** destes: 100 páginas ou mais, o sumário escrito ou uma página
  com a lista dos capítulos = volume (muitos volumes não têm a palavra "Contents"); `.cbz` sem isso = capítulos
  (separados pelo `c001` das páginas e contados); pasta de capítulo = capítulo, mesmo que tenha vindo
  de um volume separado por capítulo (senão só o 1º capítulo seria visto como volume); pasta com um
  volume inteiro (capa e sumário) = volume. Só as pastas que podem ser volume (nome de volume ou 70+
  páginas) são lidas. A leitura usa o OCR do Windows e fica guardada (`dados/sumarios.json`); sem ela
  (na lista "Esperando"), vale o palpite pelo nome. Dá para trocar item por item.
- **Selo de onde vieram:** no título, "N de volume · M capítulos" (capítulos importados de um volume
  fechado e soltos).

O que já está no código:

- **Página danificada** (imagem cortada no download): o capítulo inteiro **não** é importado e
  fica na origem; o erro aparece no resultado. Melhor baixar de novo do que guardar página cinza.

- **Papéis:** a Importação só *traz* e *trata* (do jeito que veio); quem divide em volumes
  continua sendo a Biblioteca.
- **Modo biblioteca** (Configurações › Importação): a aba Biblioteca mostra a
  `D:\Mangas\Biblioteca`, que **só muda pela importação** — some o "⟳ Atualizar" e o "ler
  sozinho". **Liga na primeira importação** (a confirmação avisa) e dá para voltar ao modo
  antigo (mostrar as origens) a qualquer hora. As pastas de antes viram **origens**.
- **Pasta escolhida:** o app vê se é **uma série** ou **uma coleção** (subpastas e `.cbz` soltos
  de várias séries). Entram séries por capítulos (0.6) e volumes `.cbz`/`.zip` (0.7); `.cbr`/`.rar`
  e pastas de volume sem capítulos ainda não.
- **Esperando nas origens:** a aba Importar lista o que está nas origens, por título, com os
  capítulos novos e os repetidos. Só olha.
- **Imagens:** no máximo **1920 px** de altura (nunca aumenta); **JPEG 85** (Configurações);
  fica o **menor** entre JPEG, PNG (só quando a origem não é JPEG) e o **arquivo original**
  (quando não precisou diminuir) — o que já veio bom fica como veio. Página em tons de cinza é
  salva em cinza; colorida continua colorida; transparência vira fundo branco.
  *Por quê:* no teste lado a lado (três séries) você não viu
  diferença entre 95 e 70; a 85 corta ~60% e as medições só mostram ruído a partir da 80;
  recomprimir um JPEG que já veio comprimido deixava **maior**.
- **Nomes:** `Chapter 001`, `Chapter 017.5`; páginas `000.jpg`, `001.jpg`… na ordem natural
  dos arquivos da origem.
- **Segurança da importação** (por capítulo): grava tratado em `.importando/`, **confere**
  (mesmo número de páginas e cada imagem abre) e troca de uma vez. Erro num capítulo não para os
  outros.
- **Os originais nunca são apagados** (decisão de 12/11/2026): capítulos, `.cbz` e pastas de volume
  continuam na origem depois de importar, venham das pastas de origem ou do Explorer.
- **Capítulo que já existe:** a prévia mostra lado a lado (páginas, resolução, tamanho, 1ª
  página) e marca o que parece melhor (mais páginas, depois maior resolução). **Substituir**:
  o antigo vai para `.substituidos/` (para o Desfazer). **Manter**: fica o da biblioteca.
  Sem decisão = manter.
- **Desfazer a última importação:** tira da biblioteca o que entrou (os originais continuam na
  origem) e traz de volta o que foi substituído; título criado pela importação some se ficar vazio.
- **`serie.json`** na pasta de cada título: a divisão passa a morar nele (um dono só). Ao
  importar um título, a divisão que você já tinha (`dados/mapa_volumes.json`) e a série fixada
  no MangaDex são copiadas para ele.
- O painel **não desliga nem reinicia** (código novo) no meio de uma importação, prévia ou busca.
- **Parar importação:** termina o capítulo que está sendo gravado e para; o que não começou fica
  na origem; `.cbz` que entrou só em parte fica na origem; entra no histórico (Desfazer).

### Volumes `.cbz` (0.7)
- **Capítulos pelo nome das páginas:** `Título - c004 (v01) - p093 […]`. O número é lido **antes**
  de renomear. Página sem número fica com a anterior (antes do 1º capítulo: vai para o 1º).
  Capítulo em dois volumes vira um só (conta como do volume onde começa).
- **Extras** (`c004x1`): **não viram capítulo**; as páginas entram no fim do capítulo delas
  (`c004x` → `Chapter 004`); sem o capítulo no volume, no último. *Por quê:* `Chapter 004 - Extra`
  fazia o painel acusar capítulo/volume estranho. (Medido: 30 de 31 extras eram do último capítulo.)
- **Volume sem o número do capítulo** (`page-001.jpg`): lê o **sumário** com o **OCR do Windows**
  (`Windows.Media.Ocr`, já vem no Windows; inglês e português). O número impresso no sumário não
  bate com a página do arquivo (o arquivo pode ter páginas a mais ou a menos), então o começo vem, nesta ordem, do
  **título na página** ("Summon 26: […]"), da página depois do **"END"** do anterior, ou do
  **número do sumário corrigido** pela diferença medida nos vizinhos. Páginas de **transição**
  logo depois (até 3; cartão cinza, página quase vazia = 85–94% num tom só, contra no máximo 66%
  numa página de capítulo) ficam com o capítulo anterior. Capa e sumário vão no 1º capítulo;
  posfácio no último. Sem sumário: o volume fica na origem. Você confere na prévia (1ª página de
  cada capítulo, clique para ver grande, ◀ ▶ uma página). ~1 min por volume na 1ª vez; fica
  guardado em `dados/sumarios.json`.
- **"Volume importado":** o volume que veio fechado vai para a divisão (`serie.json`) com a faixa
  exata, origem **"Volume importado"** (a divisão veio do próprio arquivo; sem o nome da pasta) e **confiança máxima** (conta como site oficial: ✅
  e fixo na estimativa). Se a sua divisão só difere por um x.5 nas pontas (14–18.5 × 14–18), fica
  a sua. O Desfazer devolve a divisão de antes.
- **Volume fechado > capítulo avulso:** capítulo repetido vindo de volume é recomendado para
  substituir o que veio por capítulo; o contrário, manter. Entre iguais: mais páginas, depois
  maior resolução.
- **Repetido que não entra:** fica o da biblioteca; o da origem continua lá, como todo original.
- **Nomes (12/11/2026: só pela posição, sem lista de palavras):** com o número do volume (`v01`,
  `Vol. 1`, `Volume 01`), tudo dali em diante sai; sem ele, sai tudo a partir de 2 ou mais parênteses ou
  colchetes seguidos, e o parêntese que tem só um ano. Um parêntese sozinho no fim fica (pode ser do
  título); se já existe um título com o nome sem ele, junta com esse; senão, dá para corrigir na prévia. O mesmo título
  em origens diferentes recebe **um nome só**: igual a um que já existe (sem ligar para
  pontuação), ou com o mesmo título principal (sem subtítulo), nesta ordem: biblioteca, sua
  divisão, outras origens. Dá para trocar na prévia.
- **`.cbz` soltos** na raiz da origem viram uma série pelo nome limpo.

### Excluir da biblioteca (0.7)
- Vai para a **lixeira da biblioteca** (`<biblioteca>\.excluidos\<Título> (aaaammdd-hhmmss)`):
  no mesmo disco é só renomear (instantâneo) e nada se perde por engano. *Por quê não a lixeira
  do Windows:* tem limite de tamanho e apaga de vez o que passa dele. Restaurar / Apagar de vez
  em Configurações. Capas e informações em `dados/` ficam.

## 7. Organizar em volumes e gerar `.cbz` (0.8)

- **Organizar** (botão, por título): capítulos para `Título - Volume XX` conforme a divisão do
  `serie.json`; páginas numeradas **sem recomeçar** a cada capítulo; é só renomear (instantâneo).
  Volume montado com capítulos avulsos recebe a **capa oficial** como `000.jpg` do 1º capítulo
  (registrada em `organizacao.capas_inseridas`, para tirar/recolocar ao reorganizar); os que vieram
  de `.cbz` já têm. **Volume incompleto** só entra se você confirmar (segunda tela). Divisão mudou:
  organizar de novo devolve o capítulo ao volume certo.
- **Gerar `.cbz`:** só de volumes organizados; incompleto só com a segunda tela. `ZIP_STORED`
  (as imagens já são comprimidas); páginas `000.jpg`… na ordem; grava `.tmp`, confere e troca.
  Em segundo plano (o painel não reinicia nem desliga enquanto gera).
- **Metadados:** `ComicInfo.xml` (Komga, Kavita, KOReader) + comentário ComicBookInfo
  (Calibre). Desenhista, gêneros e nome em inglês vêm do MangaDex, uma vez por título
  (`dados/metadados_series.json`). Editora: a americana se o volume já saiu nos EUA (pelo número
  de volumes lançados lá); senão a japonesa. **Sem data** por enquanto: não há fonte por volume.
- **Tag a mais:** a base não põe nenhuma além de gêneros, situação e `Mangas`; uma extensão de marcação
  pode pôr uma (`tag_cbz`).
- **cbz desatualizado:** compara com o que foi guardado ao gerar (`serie.json` › `cbz`): assinatura
  das páginas (nome, tamanho, data) e os campos principais dos metadados. Só avisa.

## 8. Leitor (0.9)

- **KOReader** (no leitor ou no celular): lê os `.cbz` com os metadados.
- **Reconhecido pela pasta do KOReader** na memória do aparelho (`koreader`, `.adds/koreader` ou
  `applications/koreader`), não pelo nome ou pela marca.
- **Pelo cabo** ele pode aparecer como **unidade** (com letra) ou como
  **dispositivo MTP** (sem letra): o Python não enxerga MTP, então quem lê/copia é o Shell do
  Windows (`leitor_windows.ps1`). Ao procurar unidades, só as removíveis prontas (sem a janela
  "não há disco" de um leitor de cartão vazio).
- **Pasta de mangás** escolhida uma vez (a sua: `Mangas e Livros/Mangas`, o modelo tipo/série/título
  do Calibre); envio para `<pasta>/<Título>/<Título> - Volume XX.cbz`. Grava `.parcial`, confere o
  tamanho e troca. **O app nunca apaga nada no leitor** (só troca o arquivo de mesmo nome ao Substituir).
- **Fila de envio**: um item por volume, de qualquer título; o mesmo volume não entra duas vezes.
- **Sem catálogo OPDS** (tirado em 11/11/2026): era lento, não deixava organizar por série e ficava
  aberto para a rede. O envio sem cabo é o Wi-Fi pelo SSH do KOReader (abaixo). O painel só atende o
  próprio PC (127.0.0.1).
- **Leitor desatualizado:** guarda a versão (tamanho|data) do `.cbz` enviado; o que já estava no
  Leitor é conferido pelo tamanho do arquivo de lá.

### Pelo Wi-Fi (0.10)
- **SSH/SFTP do KOReader** em vez de imitar a conexão do Calibre: o Windows já tem o OpenSSH
  (`ssh`/`sftp`), o KOReader traz o `dropbear` e o `sftp-server`, e o envio respeita as subpastas por
  série sem deixar o KOReader numa tela especial.
- **Chave própria** (`dados/leitor_ssh/chave`, ed25519, só o seu usuário lê; fora do Git), instalada
  uma vez pelo cabo em `koreader/settings/SSH/authorized_keys`. No KOReader: **Login apenas com
  chave** (sem isso, entraria com a senha do sistema do leitor, fraca em muitos aparelhos), **Iniciar com o
  KOReader** (envio sem passo a mais; seguro com a chave) e **Forçar o fechamento das conexões ao
  parar** (sem ela o servidor ficava preso em "desligando").
- Pelo SSH, a pasta onde fica o KOReader é **procurada no aparelho** na primeira vez (`find`) e
  guardada em `config.json` › `leitor` › `wifi` › `raiz`. O endereço do leitor fica em
  `dados/leitor_ssh/known_hosts` (se outro aparelho responder no lugar, o app recusa).
- **Ordem:** cabo primeiro; sem cabo, Wi-Fi (espera ~5 s). O leitor só responde com a tela ligada e
  o Wi-Fi conectado.
- **Envio:** `mkdir -p` da pasta da série, SFTP como `.parcial`, `stat` do tamanho no leitor, `mv` para
  o nome certo. Medido: ~25 s por volume de ~68 MB.

## 9. Organização do projeto e versões

- **`dados/`** guarda os dados da sua biblioteca e **não vai para o Git** (são seus, não código).
  O app acha a pasta por `caminhos.py`; os testes trocam por uma pasta temporária com a
  variável `MEUS_MANGAS_DADOS` (e a porta com `MEUS_MANGAS_PORTA`).
- **`antigos/`** guarda os scripts e cópias da primeira fase, só no computador, para emergência.
- **Git:** repositório **privado** `meus-mangas` no GitHub; os atalhos `.lnk` não sobem
  (guardam caminhos do seu PC), os `.bat` sobem.
- **Versões:** versionamento semântico; **0.5** = parte Biblioteca pronta, metade do caminho
  até a 1.0. A Importação deve ser 0.6+, correções 0.5.1…, e a 1.0 quando você achar completo.
- **Programa desktop (`.exe`)** só depois da 1.0.
