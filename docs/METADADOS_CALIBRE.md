# Metadados que o Calibre usa

Tirado do código-fonte do Calibre (GitHub `kovidgoyal/calibre`, em 06/11/2026):
- `src/calibre/ebooks/metadata/book/__init__.py`: campos de todo livro
- `src/calibre/ebooks/metadata/archive.py`: como ele lê CBZ/CBR

## 1. Como o Calibre lê metadados de um .cbz

**Ele não lê o `ComicInfo.xml`** (o formato do ComicRack). Lê só o **comentário do arquivo zip**,
que deve ter um JSON no formato **ComicBookInfo**:

```json
{
  "appID": "OrganizadorDeMangas/1.0",
  "lastModified": "2026-11-06 23:00:00",
  "ComicBookInfo/1.0": {
    "series": "Título Exemplo",
    "title": "Título Exemplo - Volume 01",
    "volume": 1,
    "numberOfVolumes": 33,
    "publisher": "Kodansha",
    "publicationYear": 2015,
    "publicationMonth": 7,
    "language": "en",
    "genre": "Fantasy",
    "tags": ["Isekai", "Manga"],
    "rating": 8,
    "credits": [
      {"person": "Fuse", "role": "Writer", "primary": true},
      {"person": "Kawakami, Taiki", "role": "Artist"}
    ],
    "comments": "Capítulos 1–5. Sinopse..."
  }
}
```

O que cada campo vira no Calibre:

| ComicBookInfo | Campo no Calibre | Observação |
|---|---|---|
| `series` | Série | |
| `volume` (ou `issue`, se não tiver volume) | Número na série (`series_index`) | É o que ordena os volumes |
| `title` | Título | |
| `publisher` | Editora | |
| `publicationYear` + `publicationMonth` | Data de publicação | Sem mês, usa junho; o dia é sempre 15 |
| `language` | Idioma | Ex.: `en`, `pt`, `ja` |
| `tags` | Etiquetas (tags) | Lista |
| `rating` | Avaliação | 0 a 10 |
| `credits` com papel `Writer`, `Artist`, `Cartoonist` ou `Creator` | Autores | `"Sobrenome, Nome"` vira `"Nome Sobrenome"`. Outros papéis são ignorados |
| `comments` | Comentários (sinopse) | Aceita HTML simples |
| `genre`, `country`, `numberOfVolumes`, `numberOfIssues` | *não usados* | Fazem parte do formato, mas o Calibre ignora |

A capa é a primeira imagem do .cbz, em ordem alfabética.

> O `ComicInfo.xml` só é lido com o plugin de terceiros **"Embed Comic Metadata"**.
> Se formos gerar os .cbz, o melhor é gravar **os dois**: o comentário ComicBookInfo para o Calibre e o
> `ComicInfo.xml` para outros leitores (Komga, Kavita, CDisplayEx…).

## 2. Todos os campos de um livro no Calibre

**Principais (os que você edita):**
- `title`, `title_sort`: título e título para ordenar
- `authors`, `author_sort`, `author_sort_map`: autores e como ordená-los
- `series`, `series_index`: série e número na série
- `tags`: etiquetas
- `rating`: avaliação de 0 a 10
- `comments`: sinopse/comentários (HTML)
- `publisher`: editora
- `pubdate`: data de publicação
- `languages`: idiomas
- `identifiers`: códigos, ex. `{"isbn": "...", "mangadex": "..."}`
- `rights`: direitos autorais
- `cover`, `cover_data`, `thumbnail`: capa

**Controle do Calibre (preenchidos sozinhos):**
- `timestamp`: data em que entrou na biblioteca
- `last_modified`, `uuid`, `db_id`, `application_id`
- `formats`: formatos disponíveis (CBZ, AZW3…)
- `pages`: número de páginas calculado
- `book_producer`, `publication_type`, `user_categories`, `link_maps`

**Dispositivo (Leitor etc.):** `device_collections`, `lpath`, `size`, `mime`.

**Colunas personalizadas:** `user_metadata`, para as colunas que você cria no Calibre
(ex.: "Capítulos", "Situação da série").

## 3. Ideias para o organizador

- Ao gerar o .cbz de cada volume, gravar `series` = título, `volume` = nº do volume,
  `title` = "Título - Volume NN" e `comments` = "Capítulos X–Y".
- `publisher`, ano e autores podem vir do MangaDex/MangaUpdates, que o painel já consulta.
- `identifiers` pode guardar o link do MangaDex (`mangadex:<id>`) para achar a série depois.
