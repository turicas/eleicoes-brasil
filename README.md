# Eleições Brasil

Esse repositório de código contém programas que baixam dados do Tribunal Superior Eleitoral, normalizam, agrupam e
limpam. Atualmente as bases de dados disponíveis são:

- Candidaturas (1996 a 2020)
- Bens declarados (2006 a 2020)
- Votação por zona eleitoral (1996 a 2020)
- Prestação de contas (2002 a 2020)

## Metodologia

A fonte primária é o [Repositório de Dados Eleitorais do
TSE](http://www.tse.jus.br/eleicoes/estatisticas/repositorio-de-dados-eleitorais-1). O processo é o seguinte:

- Baixar arquivos ZIP
- Para cada ZIP, extrair (em memória) os arquivos internos
- Para cada arquivo interno, processá-lo (identificar cabeçalho, limpar)
- Juntar todos os resultados em um arquivo


## Normalização

Algumas etapas de normalização são necessárias para facilitar análises e conversões dos dados, como:

- Melhorar a grafia para valores categóricos, facilitando a exibição (ex: "2o SUPLENTE" -> "2º Suplente Senador").
  Categorias desconhecidas interrompem a conversão, alertando que uma revisão no mapeamento é necessária;
- Criar uma nova coluna com o nome completo padronizado (`nome_exibicao`), facilitando a exibição. O nome e nome na
  urna originais são mantidos nas colunas `nome` e `nome_urna`, respectivamente, com sequências de espaços em branco
  (`\s+`, incluindo espaços não separáveis `U+00A0`) substituídas por um único espaço comum (`U+0020`), sem alterar
  acentos, capitalização ou pontuação;
- Representar valores indisponíveis como células em branco: `#NULO` e `#NULO#` indicam informação em branco na base do
  TSE; `#NE` e `#NE#`, informação que não era registrada naquele ano; e, nos dados de candidatura, `NÃO DIVULGÁVEL` (ou
  `Não divulgável`), `-4`, `-1` e `-3` (representação do TSE para "nulo" e "não aplicável" em campos numéricos). Embora
  tenham origens distintas, todos ficam como nulas/vazias no CSV final, facilitando análises e reduzindo o tamanho do
  arquivo. Em campos monetários, `-1` e `-3` também são ausência, inclusive quando escritos com casas decimais,
  conforme o leiame. Outros negativos e zero são preservados; `-4` não é documentado como ausência monetária nos
  leiames de bens examinados. Sequências somente de `#` em valores monetários (ex.: "##################") também
  viram vazio, pois não contêm valor numérico recuperável;
- Preservar os códigos de cargo publicados pelo TSE e melhorar somente a descrição, inclusive para doadores e
  fornecedores em prestação de contas. A descrição não é deduzida do número do código; valores desconhecidos
  interrompem a conversão. Sentinelas de ausência viram vazio, sem criar códigos substitutos;
- Renomear colunas: nem todas as colunas possuem nomes intuitivos e foram renomeadas (exemplo: `COD_SIT_TOT_TURNO` foi
  renomeado para `codigo_totalizacao_turno`). Para saber mais detalhes sobre as colunas que foram renomeadas, olhe os
  arquivos no diretório `headers/` (caso você altere algum desses arquivos, gere novamente os cabeçalhos finais com
  `python tse.py headers`). Em tabelas e saídas novas:
  - Campos do próprio registro: não repetem o nome da tabela (ex.: `nome_urna`).
  - Campos de entidades externas: são prefixados com o nome da entidade (ex.: `partido_sigla`, `partido_numero`,
    `eleicao_codigo`, `fornecedor_cpf_cnpj`, `fornecedor_nome`) para garantir que colunas da mesma entidade fiquem
    agrupadas em ordem alfabética.
  - A tabela histórica `candidatura` preserva seus nomes originais por compatibilidade com sistemas legados.

O campo `cnpj` de candidatura é o CNPJ da campanha eleitoral, publicado pelo TSE em `NR_CNPJ_CANDIDATO` nos
arquivos de 2022, 2024 e 2026. É exportado como texto, preservando zeros à esquerda; nos anos anteriores, fica
vazio. O script de correção de CPFs preserva o CNPJ de cada registro, sem preenchê-lo a partir de outra campanha.

O script `scripts/conserta-candidatura-2024.sh` cruza títulos pela mesma chave numérica usada no agrupamento,
sem alterar o título original na saída. Para preencher um CPF ausente, exige título, nome normalizado e nascimento
iguais no mesmo registro histórico com CPF, ou título e nome normalizado iguais na filiação. O nome é comparado com
`slug` de `sql/urlid.sql`, sem aproximação de grafia. Nos dois caminhos, só usa títulos com um único CPF nas duas
fontes, verificado antes de filtrar nome e nascimento; conflitos impedem o preenchimento. Preserva CPFs já preenchidos,
processa todos os anos e recalcula os UUIDs pelo SQL. Erros SQL interrompem a execução; importações são feitas em
tabelas de preparação antes da substituição transacional. A proteção é por
etapa: uma falha preserva a tabela anterior daquela etapa, mas não reverte etapas já concluídas. Durante a
importação, é necessário espaço para manter a tabela anterior e a nova simultaneamente.

> Nota: nem todos os códigos/descrição foram normalizados (alguns apresentam inconsistências ainda não resolvidas e
> serão feitos em breve).


## Instalando

Os programas requerem Python 3.7+. Instale as dependências executando:

```bash
pip install -r requirements.txt
```


## Rodando com containers

Para rodar o projeto sem instalar Python e suas dependências na máquina, são necessários Docker, Docker Compose v2 e
`make`. O `compose.yml` monta o diretório do projeto em `/app`; portanto, os arquivos baixados e gerados pelo container
permanecem no diretório local `data/`.

Construa a imagem de desenvolvimento antes do primeiro uso:

```bash
make build
```

Execute uma extração passando os argumentos de `tse.py` em `ARGS`:

```bash
make tse ARGS='candidatura --years=2014,2018'
make tse ARGS='candidatura --use-mirror'
```

Para executar todas as extrações previstas em `run.sh`:

```bash
make run
```

Também é possível executar um comando diretamente pelo Compose:

```bash
docker compose run --rm main python tse.py candidatura --years=2014,2018
```

Os comandos de desenvolvimento são executados no mesmo container:

```bash
make test
make lint-check
make lint
make bash
```

Use `make help` para listar todos os atalhos. Para reconstruir a imagem sem reutilizar camadas, execute
`make build-no-cache`.


## Rodando

O script `tse.py` baixa, trata e extrai os dados. Basta rodá-lo, passando que tipo de dado quer baixar/tratar/extrair:

```bash
python tse.py candidatura
python tse.py bem_declarado
python tse.py votacao_zona
python tse.py receita
python tse.py despesa
```

Os dados ficarão disponíveis em:

- `data/download/`: arquivos originais baixados, por ano
- `data/output/`: arquivos extraídos (agrupados por tipo)

Caso queira converter os arquivos `.csv.gz` gerados em um banco de dados SQLite (facilita as análises), execute:

```bash
./csv2sqlite.sh
```

Esse script irá rodar o comando `rows csv-to-sqlite` em todos os arquivos gerados em `data/output` e criará o arquivo
`data/eleicoes-brasil.sqlite`.

### Opções

As opções listadas abaixo podem ser utilizadas em conjunto.

#### Anos

Você pode especificar para quais anos deseja a extração (separados por vírgulas), como em:

```bash
python tse.py candidatura --years=2014,2018
```

#### Alterar fonte dos dados

Como os servidores do TSE podem estar lentos em épocas de eleição, você pode baixar os dados de algum servidor mais
rápido que hospede uma cópia deles (chamamos de *mirror*). No Brasil.IO mantemos um *mirror* de alguns arquivos do
Repositório de Dados Eleitorais do TSE, **porém** note que ainda não temos uma política de atualização frequente desses
dados e, por isso, eles podem estar desatualizados (estamos trabalhando para que sejam atualizados com mais frequência
e que a data de cópia dos dados fique explícita em uma página).

Para que o script colete os daos usando nosso *mirror*, execute-o com a opção `--use-mirror`:

```bash
python tse.py candidatura --use-mirror
```

Você pode especificar também a URL base do *mirror*, que por padrão é do [Brasil.IO](https://brasil.io/):

```bash
python tse.py candidatura --use-mirror --mirror-url=https://data.brasil.io/mirror/eleicoes-brasil/
```


#### Apenas baixar

Caso queira apenas baixar os arquivos, utilize a opção `--download-only`.

#### Forçar download

Por padrão, caso os arquivos necessários para uma extração já existam em `data/download/`, eles não serão baixados
novamente. Você pode utilizar a opção `--force-redownload` para que eles sejam deletados e baixados novamente.

#### Arquivo de saída

Você pode especificar o arquivo de saída (que será sempre um CSV, mas pode estar compactado):

```bash
python tse.py candidatura --output=candidatura.csv.gz
```

#### Observações

Em alguns casos o TSE libera arquivos compactados no formato RAR (mesmo com a extensão ".zip"). Para extrair os dados
desses arquivos você precisa instalar em seu sistema o bsdtar ou unrar (em sistemas Debian e derivados):
`apt install libarchive-tools` ou `apt install unrar` - o último não é software livre).


## Links do DivulgaCandContas

Use `url_candidatura` para montar a página pública de uma linha de `candidatura.csv.gz`:

```python
from divulgacandcontas import url_candidatura

url = url_candidatura(linha)
```

A função usa `ano`, `numero_sequencial`, `sigla_unidade_federativa` e `sigla_unidade_eleitoral`.
Nota: o `codigo_eleicao` do CSV não é o identificador usado pelo DivulgaCandContas: nas eleições ordinárias o
identificador é mapeado pelo ano. Para uma `ELEICAO SUPLEMENTAR`, consulte o ID no endpoint
`/divulga/rest/v1/eleicao/suplementares/{ano}/{uf}` do TSE e informe-o como `codigo_eleicao_divulgacand`.

## Desenvolvendo/contribuindo

Instale as dependências de desenvolvimento:

```bash
pip install -r requirements-development.txt
```


Os testes ficam em `tests/test_<dominio>.py`. `make test` executa a suíte completa e os doctests;
use `make test TEST_ARGS="tests/test_candidatura.py -q"` para uma execução focada.

Os testes de `scripts/conserta-candidatura-2024.sh` iniciam um PostgreSQL temporário, isolado por conexão local
sem rede TCP, e executam o script com CSVs sintéticos. Os pacotes `postgresql` e `postgresql-contrib` estão
incluídos no container de desenvolvimento; fora dele, instale-os e rode os testes sem privilégios de root.
Sem os executáveis ou o suporte PostgreSQL do `rows`, esses testes são marcados como ignorados.

Rode os testes:

```bash
make test
```

Ao alterar os arquivos, execute `make lint` para normalizá-los com relação à
[PEP-0008](https://www.python.org/dev/peps/pep-0008/).

Veja outros atalhos executando `make help`.
