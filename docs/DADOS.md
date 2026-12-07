# Dados — como o Meus mangás usa a pasta `dados/`

A pasta `dados/` guarda **tudo o que é da sua biblioteca**: o que você decidiu, o que foi
buscado na internet e as capas. Ela **não vai para o Git**. Se apagar um arquivo, o painel
cria de novo vazio (e volta a buscar o que for de internet); o que é decisão sua
(mapa de volumes, marcas, configurações) se perde — por isso vale ter backup da pasta.

- **Onde fica:** `dados/` ao lado do código (definido em `caminhos.py`). Os testes usam uma
  pasta temporária pela variável de ambiente `MEUS_MANGAS_DADOS`.
- **Como é gravado:** JSON em UTF-8, escrito primeiro num `.tmp` e trocado de uma vez
  (se o PC desligar no meio, o arquivo antigo continua inteiro). Gravações passam por uma
  trava (`TRAVA`), então duas buscas não se atropelam.
- **Chave dos títulos:** quase sempre o **nome exato da pasta** do título. As marcas da aba
  Revisar usam o `uid` = `"<nº da pasta de mangás>|<nome da pasta>"`, porque o mesmo título
  pode estar em duas pastas.

---

## Na biblioteca: `serie.json` de cada título

Com o **modo biblioteca** ligado, cada título em `D:\Mangas\Biblioteca\<Título>\` tem um
`serie.json` (fica na biblioteca, **não** em `dados/`; um backup da biblioteca leva junto):
```json
{
 "formato": 1,
 "titulo": "Título Exemplo",
 "criado_em": "2026-11-08 10:00",
 "ids": {"mangadex": "..."},
 "divisao": { "...": "o mesmo formato de uma entrada do mapa_volumes.json (abaixo)" },
 "capitulos": {
  "Chapter 001": {"nome_original": "Chapter 1",
                  "importado_em": "2026-11-08 10:01", "paginas": 32},
  "Chapter 025": {"nome_original": "Chapter 025 (v05)", "importado_em": "...",
                  "paginas": 39, "arquivo": ["Título v05 (Grupo).cbz"],
                  "volume_origem": "05", "formato_origem": "volume"}
 }
}
```
- `divisao`: a divisão em volumes (é **o** lugar dela no modo biblioteca; o painel lê e grava aqui).
- `capitulos`: de onde cada capítulo veio.
  `arquivo` e `volume_origem` = veio de um volume (`.cbz` ou pasta de volume; o nome do arquivo/pasta).
  `formato_origem` (`volume` | `capitulo`) = o que você disse na prévia (desde 10/11/2026). Sem ele:
  com `arquivo` = volume. Quando o capítulo já existe, o que veio de volume ganha. Uma extensão de
  marcação (`docs/EXTENSOES.md`) pode guardar marcas a mais em cada capítulo (outras chaves).
- O nome da pasta de origem **não é guardado** (para o app não importa de onde veio).
- Na `divisao`, volume com origem `Volume importado` veio fechado: confiança máxima (✅). Origens que não são
  fontes oficiais do app (ex.: de uma extensão) e as divisões suas aparecem na tela como "Manual".
- Pastas que começam com `.` dentro do título são da importação: `.importando/` (capítulo sendo
  gravado; some no fim) e `.substituidos/` (capítulos trocados, para o Desfazer).

## Decisões suas

### `mapa_volumes.json` — a divisão capítulo → volume (modo antigo)
No modo biblioteca este arquivo não muda mais: ao importar um título, a divisão dele é
copiada para o `serie.json`.

O arquivo mais importante. Lido em toda atualização; gravado quando você aprova uma
sugestão, salva o editor, cola uma lista ou desfaz.
```json
{
 "_como_ler": "volume -> [primeiro capitulo, ultimo capitulo] ...",
 "Título Exemplo": {
  "fonte": "Wikipedia (List of ... volumes) + MangaDex",
  "confianca": "alta (lista oficial de capitulos)",
  "volumes": {"1": [1, 4], "2": [5, 8]},
  "origem_volumes": {"1": "Wikipedia + MangaDex", "2": "Wikipedia + MangaDex"},
  "volumes_incompletos": ["19"],
  "ignorar": ["Chapter 0 - Prólogo"],
  "obs": "nota livre"
 }
}
```
- `volumes`: faixa de capítulos de cada volume; capítulos x.5 vão no volume do x.
  Capítulos depois do último volume ficam "soltos" (ainda não saíram em volume).
- `origem_volumes`: de onde veio cada volume (define a qualidade ✅/🟡 e quais ficam fixos na estimativa).
- `volumes_incompletos`: volumes marcados "faltam capítulos" no editor.
- `ignorar`: pastas que não entram em volume nenhum.
- Chaves começando com `_` são comentários.

### `historico_mapa.json` — para o Desfazer
Antes de cada mudança no mapa, guarda como o título estava.
```json
{"Título": [{"quando": "2026-11-07 00:47", "motivo": "divisao manual", "antes": { ...entrada antiga do mapa... }}]}
```

### `config.json` — Configurações
```json
{
 "pastas": ["D:\\Mangas\\Origem A", "D:\\Mangas\\Origem B"],
 "biblioteca": "D:\\Mangas\\Biblioteca",
 "busca_intervalo": 30,
 "ultima_busca_novos": "2026-11-07",
 "app_id": "localhost-DF2A4DA_...!App"
}
```
- `pastas`: pastas de mangás lidas (sem a chave, a tela pede para escolher).
- `biblioteca`: destino da futura Importação.
- `busca_intervalo`: dias entre as buscas automáticas de volumes novos (7, 15, 30; 0 = nunca).
  Configurações antigas com `"busca_mensal": false` valem como 0.
- `ultima_busca_novos`: data da última busca geral (base para o intervalo).
- `app_id`: o app do Edge instalado (guardado para abrir rápido; o painel descobre sozinho).
- `usar_biblioteca`: `true` = a aba Biblioteca mostra a biblioteca organizada (modo biblioteca);
  sem a chave ou `false` = mostra as `pastas` (modo antigo). Liga na primeira importação.
- `importacao`: `{"qualidade_jpeg": 85, "altura_max": 1920}` (qualidade: 95, 90, 85, 80 ou 75).
- `pasta_cbz`: onde ficam os `.cbz` gerados (sem a chave: `CBZ` ao lado da biblioteca).
- `leitor`: `{"pasta": "Mangas e Livros/Mangas", "wifi": {"host": "192.168.0.50", "porta": 2222}}` — a pasta
  de mangás no leitor (relativa à raiz dele) e o leitor pelo Wi-Fi (o IP é o que você salvar em Configurações; `raiz` = onde
  fica o KOReader no aparelho, achada sozinha na primeira vez).
- `pastas` passa a ser a lista de **origens da importação** no modo biblioteca.

### `series_fixas.json` — "Série errada? Escolher a certa"
```json
{"Título Exemplo": {"mangadex": "<id da série no MangaDex>"}}
```
`mangadex` = id da série; as outras chaves vêm das extensões (o que o `link_serie` delas devolve). Usado pela busca da divisão,
capas, lançamentos e estimativa. Fixar apaga as capas antigas do título e busca de novo.

### `formato_titulos.json` — formato corrigido por você
`{"Título": "por capítulos" | "volume completo" | "misto"}`. Sem o título = detecção automática.

### `anime_manual.json` — onde o anime para, digitado por você
`{"Título": 24}` (número do último capítulo adaptado). Tem prioridade sobre o MangaUpdates.

### `ciente.json` — "Estou ciente" da aba Revisar
```json
{"0|Título Exemplo": {
  "ultimo-incompleto": {"estado": "Vol 16 incompleto | faltam capítulos...", "ate": "2026-11-14", "em": "2026-11-07"}}}
```
Por `uid` e por tipo de aviso. `ate` = até quando fica escondido (`null` = até mudar);
`estado` = como o aviso estava: se mudar, ele volta.

### `incompletos_ignorados.json` — "Não está incompleto"
`{"Título": ["Chapter 27|19"]}` — nome do capítulo **e** nº de páginas; se o tamanho mudar, o alerta volta.

### `duplicados_ignorados.json` — "Não é duplicado"
`{"Título": ["Chapter 70|Chapter 70.5|Chapter 70.6"]}` — o grupo inteiro; parte nova = alerta volta.

### `leitor_enviados.json` — caixinha "Leitor" de cada volume
`{"Título": ["1", "2"]}`.

---

## Buscado na internet (pode apagar: o painel busca de novo)

### `sugestoes_volumes.json` — sugestões de divisão
O resultado de cada busca (MangaDex, Wikipedia, extensões, Estimativa por páginas, Média…),
com `volumes`, `ocupacao`, `conferir`, `aviso`, `sugerida` e, na busca de volumes novos,
`volumes_novos`. Aparece no título e na aba Revisar até você usar ou descartar
(`"descartada": true`).

### `info_series.json` — situação, lançamentos e anime
```json
{"Título": {
  "buscado_em": "2026-11-08 01:17",
  "fontes": [{"nome": "MangaDex", "link": "..."}, {"nome": "AniList", "link": "..."}],
  "situacao": "em andamento", "lingua": "ja",
  "mangadex": {"escolhido": "...", "ano": 2021, "ultimo_volume": null},
  "lancamentos": {"japao": {"volumes": 9, "data": "..", "editora": ".."}, "eua": {...}, "brasil": {...}},
  "anime": {"tem": true, "animes": [{"titulo": "..", "formato": "TV", "episodios": 12, "ano": 2024, "situacao": "terminou"}],
            "mu_inicio": "Vol 1, Chap 1", "mu_fim": "Chap 24", "ate_capitulo": 24.0, "ate_volume": null}}}
```
`lingua` (`ja`, `ko`, `zh`, `en`) decide se é mangá ou versão original manhwa/manhua/webcomic.
Título sem entrada aqui é buscado sozinho ao aparecer.

### `paginas_volumes.json` — páginas de cada volume (fonte de páginas)
`{"Título": [[1, 180], [2, 176]]}` — usado na estimativa e na barra de páginas do editor.

### `capas/` e `capas/indice.json` — capas baixadas
Uma pasta por título (`serie.jpg`, `vol_001.jpg`…) e o índice:
```json
{"Título": {"id": "<mangadex>", "serie": "nome", "capa": "Pasta/serie.jpg",
            "volumes": {"1": "Pasta/vol_001.jpg"}, "idiomas": {"1": "en", "5": "ja-bw"},
            "link": "https://...", "buscado_em": "..."}}
```
`idiomas`: `en` = americana, `ja` = japonesa (MangaDex), outros valores = de uma extensão.

---

### `importacoes.json` — histórico da importação (para Desfazer)
As últimas 30 importações: título, origem, cada capítulo (de onde veio, para onde foi, o que foi
substituído), páginas, tamanho antes/depois e erros. "Desfazer esta importação" usa a última.

### `sumarios.json` — volumes separados pelo sumário (pode apagar: lê de novo, ~1 min/volume)
Por volume (`nome do .cbz|tamanho|data`): página do sumário, palavra do capítulo ("Summon"),
`capitulos: [{"n": 26, "inicio": 41, "como": "título" | "fim do anterior" | "sumário" |
"ajustado por você", "pulou": 2}]` (`inicio` = página do arquivo, a partir de 0; `pulou` =
páginas de transição) ou `{"sem_sumario": "motivo"}`. O ajuste ◀ ▶ da prévia grava aqui.

### `metadados_series.json` — MangaDex para os metadados do `.cbz` (pode apagar: busca de novo)
`{"Título": {"mangadex": "id", "titulo_en": "...", "romaji": "...", "desenhistas": [...],
"autores": [...], "generos": [...], "buscado_em": "..."}}`.

## Na biblioteca: mais coisas no `serie.json` (0.8)
- `organizacao`: `{"em": "data", "volumes": [1, 2], "capas_inseridas": {"15": ["Chapter 086", "000.jpg"]}}`
  — a capa oficial que o app pôs (para tirar/recolocar ao reorganizar).
- `cbz`: `{"5": {"arquivo", "paginas", "bytes", "assinatura", "metadados": {...}, "gerado_em"}}` — o
  que entrou em cada `.cbz` (base da marca "cbz desatualizado").


### `leitor_versoes.json` — que versão do `.cbz` está no leitor
`{"Título": {"5": {"versao": "tamanho|data" ou "no leitor|tamanho", "em": "..."}}}` — base da marca
"Leitor desatualizado".

### `leitor_ssh/` — a chave do app para o leitor pelo Wi-Fi
`chave` (privada; só o seu usuário lê), `chave.pub` (a que vai para o leitor) e `known_hosts` (o
"documento" do leitor). Se apagar, gere de novo e instale a nova `chave.pub` no leitor pelo cabo.

## Pasta dos `.cbz`
`D:\Mangas\CBZ\<Título>\<Título> - Volume XX.cbz` (ou o que estiver em `config.json` › `pasta_cbz`).

## Na biblioteca: `.excluidos/` — lixeira da biblioteca
Títulos excluídos (`<Título> (aaaammdd-hhmmss)`), até Restaurar ou Apagar de vez em Configurações.

## Outros

- `reinicio.log` — registro dos reinícios automáticos do painel (quando o código muda).
- `ultima_biblioteca.json` — a última biblioteca lida (no máximo 1x por minuto): aparece na hora ao abrir o app,
  enquanto a leitura nova roda por trás. Pode apagar.
- `*.tmp` — sobra de gravação interrompida; pode apagar.

## Fora do painel (estado só na memória)
A fila de buscas, o que cada título está buscando e o progresso da busca geral **não** são
gravados: ao desligar o painel, somem (a busca automática recomeça no próximo intervalo).
