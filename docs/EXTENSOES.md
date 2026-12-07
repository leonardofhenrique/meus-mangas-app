# Fontes da internet e extensões

O Meus mangás busca **informações** sobre as séries (divisão em volumes, capas, situação, lançamentos,
anime) em algumas fontes da internet. Ele nunca baixa capítulos: só organiza os arquivos que você já tem.

## Fontes que vêm com o app

| Fonte | Para que serve | Termos |
|---|---|---|
| MangaDex | acha a série; nomes, situação, desenhista, gêneros, divisão e capas | uso gratuito com crédito; sem anúncios nem serviço pago |
| Wikipedia | divisão em volumes, datas de lançamento | CC BY-SA, com crédito |
| MangaUpdates | situação, editoras, até onde o anime chegou | com crédito |
| AniList | temporadas do anime | gratuito; uso comercial grande pede licença |

Cada uma pode ser **desligada** em Configurações › Fontes da internet. Desligada, ela não é consultada;
o que já foi guardado continua. O app funciona com qualquer combinação (até com todas desligadas: aí
a divisão é a sua e as capas são a primeira página dos volumes).

## Extensões

Dá para acrescentar outras fontes: escolha uma **pasta de extensões** em Configurações e coloque nela
arquivos `.py`. Cada arquivo é uma fonte. A pasta fica fora da pasta do app.

Uma extensão tem um `FONTE` (nome, para que serve, termos) e uma ou mais destas funções. O nome dela
só aparece em Configurações (para ligar e desligar): nas sugestões ela é "Outra fonte" e a divisão
aprovada dela vira "Manual" (nunca conta como fonte oficial).

| Função | Usada em |
|---|---|
| `divisao(titulo, nomes)` | "Buscar divisão": mais uma sugestão para comparar e aprovar |
| `capas(titulo, res)` | capas que faltaram |
| `paginas(titulo, nomes_ja)` | "Estimar pelas páginas": páginas de cada volume |
| `link_serie(link)` | "Série errada? Escolher a certa": reconhecer o link da série |

O formato de cada uma está no começo de `fontes.py`. Um exemplo completo e comentado, que lê a divisão
de uma planilha sua: [`docs/extensao_exemplo.py`](extensao_exemplo.py).

### Extensão de marcação

Na importação, a base só sabe se cada coisa veio como **volume fechado** ou **capítulos soltos**. Uma
extensão com a função `opcoes()` pode acrescentar **marcas** aos capítulos importados (guardadas no
`serie.json` de cada capítulo) e dizer como elas aparecem. Todas as funções abaixo são opcionais, menos
`opcoes()`; vale só a primeira extensão de marcação ligada.

| Função | Usada em |
|---|---|
| `opcoes()` | as escolhas da prévia: `[{"valor", "rotulo", "formato": "volume" ou "capitulo", "marcas": {...}}]` |
| `marcas_padrao(formato, nome)` | as marcas de cada item antes de você escolher |
| `campo_faixa()` | um campo "por faixa" na prévia: `{"rotulo", "marca", "fora", "explicacao"}` |
| `resumo(unidades)` | o texto "O que veio" da prévia |
| `entra_na_divisao(marcas)` | se o volume fechado vira divisão "Volume importado" |
| `peso(formato, marcas)` / `rotulo(formato, marcas)` | quem ganha quando o capítulo já existe, e o nome que aparece |
| `marcas_do_registro(info)` | as marcas de um capítulo que já está na biblioteca |
| `selo(registro, capitulos)` / `menu(registro, capitulos)` | um selo e um item de menu no topo do título |
| `aplicar(pasta_titulo, resposta)` | o que o item de menu faz com a sua resposta |
| `tag_cbz(volume, registros, eua_volumes, contexto)` | uma tag a mais no `.cbz` gerado (`contexto`: `{"pasta_titulo", "titulo", "ler"}`) |

Se a extensão grava rótulos próprios na divisão, ela os lista em `ORIGENS = ("...",)` para aparecerem
como estão (os outros viram "Manual").

Arquivos que começam com `_` não são carregados; os que começam com `teste_` rodam junto com os testes
do app. Uma extensão com erro não derruba o app: o erro aparece em Configurações.

**Responsabilidade:** quem escreve ou usa uma extensão é responsável por respeitar os termos de uso da
fonte que ela consulta.
