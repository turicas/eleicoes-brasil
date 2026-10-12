#!/bin/bash
# Script utilizado para preencher o campo `cpf` na tabela de candidaturas para 2024 com os dados de CPF das
# candidaturas de anos anteriores e os dados de filiação partidária (que contém título eleitoral e CPF) coletados do
# sistema disponibilizado pelo TSE em 2024.
#
# Atenção: o arquivo `data/Filiacao.csv` gerado pelo scraper de filiação partidária é muito grande e, por isso, pode
# é necessário simplificá-lo para rodar nesse script. Use o comando:
#     python scripts/simplifica_filiacao.py data/Filiacao.csv data/output/filiacao_partidaria.csv.gz
#
# Além disso, pode ser útil juntar mais de um arquivo resultante desse processo, dado que o scraping pode retornar
# resultados diferentes em execuções feitas em dias diferentes (e nem sempre a última execução terá todos os dados da
# anterior). Para isso, execute os comandos:
#     python scripts/simplifica_filiacao.py data/2024-08-16-Filiacao.csv.gz data/output/filiacao_partidaria_1.csv.gz
#     python scripts/simplifica_filiacao.py data/2024-09-22-Filiacao.csv.gz data/output/filiacao_partidaria_2.csv.gz
#     python scripts/simplifica_filiacao.py data/2024-09-29-Filiacao.csv.gz data/output/filiacao_partidaria_3.csv.gz
#     python scripts/simplifica_filiacao.py data/2024-12-10-Filiacao.csv.gz data/output/filiacao_partidaria_4.csv.gz
#     python scripts/simplifica_filiacao.py data/2026-03-08-Filiacao.csv.gz data/output/filiacao_partidaria_5.csv.gz
#     python scripts/simplifica_filiacao.py data/2026-08-01-Filiacao.csv.gz data/output/filiacao_partidaria_6.csv.gz
#     python scripts/simplifica_filiacao.py data/2026-10-11-Filiacao.csv.gz data/output/filiacao_partidaria_7.csv.gz
#     for i in 1 2 3 4 5 6 7; do echo "DROP TABLE IF EXISTS filiacao_${i}" | psql --no-psqlrc "$DATABASE_URL"; done
#     for i in 1 2 3 4 5 6 7; do rows pgimport -s :text: -e utf-8 -d excel data/output/filiacao_partidaria_${i}.csv.gz "$DATABASE_URL" filiacao_${i}; done
#     cat > /tmp/filiacao.sql <<'EOL'
#     SELECT DISTINCT * FROM (
#       SELECT titulo_eleitor, cpf, situacao_eleitor, nome FROM filiacao_1
#       UNION
#       SELECT titulo_eleitor, cpf, situacao_eleitor, nome FROM filiacao_2
#       UNION
#       SELECT titulo_eleitor, cpf, situacao_eleitor, nome FROM filiacao_3
#       UNION
#       SELECT titulo_eleitor, cpf, situacao_eleitor, nome FROM filiacao_4
#       UNION
#       SELECT titulo_eleitor, cpf, situacao_eleitor, nome FROM filiacao_5
#       UNION
#       SELECT titulo_eleitor, cpf, situacao_eleitor, nome FROM filiacao_6
#       UNION
#       SELECT titulo_eleitor, cpf, situacao_eleitor, nome FROM filiacao_7
#     ) AS t
#     EOL
#     time rows pgexport $DATABASE_URL "$(cat /tmp/filiacao.sql)" data/output/filiacao_partidaria.csv.gz
#     rm /tmp/filiacao.sql

set -eo pipefail

function log() {
	echo "[$(date --iso=seconds)] $@";
}
function execsql() {
	time psql --no-psqlrc --set=ON_ERROR_STOP=1 "$DATABASE_URL" <<< "$1";
}

filiacao_csv="data/output/filiacao_partidaria.csv.gz"
candidatura_csv="data/output/candidatura.csv.gz"
final_csv_filename="data/output/candidatura_final.csv.gz"
if [[ -z $DATABASE_URL ]]; then
	echo "ERRO: variável DATABASE_URL não está configurada"
	exit 1
elif [[ ! -e $filiacao_csv ]]; then
	echo "ERRO: arquivo ${filiacao_csv} não existe"
	exit 2
elif [[ ! -e $candidatura_csv ]]; then
	echo "ERRO: arquivo ${candidatura_csv} não existe"
	exit 3
fi

log "Instalando funções URLid"
psql --no-psqlrc --set=ON_ERROR_STOP=1 --single-transaction "$DATABASE_URL" -f sql/urlid.sql

execsql "DROP TABLE IF EXISTS filiacao_orig_nova"
rows pgimport \
	--input-encoding=utf-8 \
	--schema=:text: \
	--dialect=excel \
	"${filiacao_csv}" \
	"$DATABASE_URL" \
	filiacao_orig_nova
execsql "
BEGIN;
DROP TABLE IF EXISTS filiacao_orig;
ALTER TABLE filiacao_orig_nova RENAME TO filiacao_orig;
COMMIT;
"

execsql "DROP TABLE IF EXISTS candidatura_orig_nova"
rows pgimport \
	--input-encoding=utf-8 \
	--schema=schema/candidatura.csv \
	--dialect=excel \
	"${candidatura_csv}" \
	"$DATABASE_URL" \
	candidatura_orig_nova
execsql "
BEGIN;
DROP TABLE IF EXISTS candidatura_orig;
ALTER TABLE candidatura_orig_nova RENAME TO candidatura_orig;
COMMIT;
"

log "Criando tabela com mapeamento de títulos de eleitor com CPFs"
query="
BEGIN;
DROP TABLE IF EXISTS titulo_cpf;
CREATE TABLE titulo_cpf AS
  WITH temp AS (
    SELECT DISTINCT
      NULLIF(REGEXP_REPLACE(c.titulo_eleitoral, '[^0-9]', '', 'g'), '')::bigint AS titulo_chave,
      RIGHT('00000000000' || f.cpf, 11) AS cpf
    FROM candidatura_orig AS c
    INNER JOIN filiacao_orig AS f
      ON NULLIF(REGEXP_REPLACE(c.titulo_eleitoral, '[^0-9]', '', 'g'), '')::bigint
       = NULLIF(REGEXP_REPLACE(f.titulo_eleitor, '[^0-9]', '', 'g'), '')::bigint
    WHERE
      COALESCE(f.titulo_eleitor, '') <> ''
      AND COALESCE(f.cpf, '') NOT IN ('', '00000000004', '4', '-4')

    UNION

    SELECT DISTINCT
      NULLIF(REGEXP_REPLACE(c.titulo_eleitoral, '[^0-9]', '', 'g'), '')::bigint AS titulo_chave,
      RIGHT('00000000000' || c.cpf, 11) AS cpf
    FROM candidatura_orig AS c
    WHERE
      COALESCE(c.titulo_eleitoral, '') <> ''
      AND COALESCE(c.cpf, '') NOT IN ('', '00000000004', '4', '-4')
  )
  SELECT
    titulo_chave,
    STRING_AGG(DISTINCT cpf, '') AS cpf
  FROM temp
  WHERE titulo_chave IS NOT NULL
  GROUP BY titulo_chave
    HAVING COUNT(DISTINCT cpf) = 1; -- Descarta títulos que possuam mais de um CPF
ALTER TABLE titulo_cpf ADD PRIMARY KEY (titulo_chave);
COMMIT;
"
execsql "$query"

log "Criando tabela final de candidatura"
query="
BEGIN;
DROP TABLE IF EXISTS candidatura_final;
CREATE TABLE candidatura_final AS
  SELECT
    CASE
      WHEN COALESCE(cpf, '') NOT IN ('', '00000000004', '4', '-4') THEN person_uuid(cpf, nome)
      ELSE NULL
    END AS pessoa_uuid,
    *
  FROM (
    SELECT
      c.candidatura_uuid,
      c.ano,
      c.candidatura_inserida_urna,
      c.codigo_cargo,
      c.codigo_etnia,
      c.codigo_detalhe_situacao_candidatura,
      c.codigo_eleicao,
      c.codigo_estado_civil,
      c.codigo_genero,
      c.codigo_grau_instrucao,
      c.codigo_legenda,
      c.codigo_municipio_nascimento,
      c.codigo_nacionalidade,
      c.codigo_ocupacao,
      c.codigo_situacao_candidatura_pleito,
      c.codigo_situacao_candidatura_urna,
      c.codigo_situacao_candidatura,
      c.codigo_tipo_eleicao,
      c.codigo_totalizacao_turno,
      c.composicao_legenda,
      c.concorre_reeleicao,
      CASE
        WHEN COALESCE(c.cpf, '') IN ('', '00000000004', '4', '-4') THEN t.cpf
        ELSE c.cpf
      END AS cpf,
      c.data_eleicao,
      c.data_nascimento,
      c.declara_bens,
      c.cargo,
      c.etnia,
      c.detalhe_situacao_candidatura,
      c.eleicao,
      c.estado_civil,
      c.genero,
      c.grau_instrucao,
      c.nacionalidade,
      c.ocupacao,
      c.situacao_candidatura_pleito,
      c.situacao_candidatura_urna,
      c.situacao_candidatura,
      c.totalizacao_turno,
      c.unidade_eleitoral,
      c.despesa_maxima_campanha,
      c.email,
      c.idade_data_eleicao,
      c.idade_data_posse,
      c.nome,
      c.nome_exibicao,
      c.legenda,
      c.municipio_nascimento,
      c.partido,
      c.nome_social,
      c.tipo_eleicao,
      c.nome_urna,
      c.numero_partido,
      c.numero_processo_candidatura,
      c.numero_protocolo_candidatura,
      c.numero_sequencial,
      c.turno,
      c.numero_urna,
      c.pergunta,
      c.sigla_legenda,
      c.sigla_partido,
      c.sigla_unidade_eleitoral,
      c.sigla_unidade_federativa,
      c.sigla_unidade_federativa_nascimento,
      c.tipo_abrangencia_eleicao,
      c.tipo_agremiacao,
      c.titulo_eleitoral,
      c.codigo_situacao_candidato_tot,
      c.federacao,
      c.federacao_composicao,
      c.federacao_numero,
      c.federacao_sigla,
      c.situacao_candidato_tot,
      c.situacao_prestacao_contas,
      c.tipo_destinacao_votos,
      c.data_aceite,
      c.ordem_suplencia,
      c.sequencial_substituido,
      c.status_substituido
    FROM candidatura_orig AS c
    LEFT JOIN titulo_cpf AS t
      ON NULLIF(REGEXP_REPLACE(c.titulo_eleitoral, '[^0-9]', '', 'g'), '')::bigint
       = t.titulo_chave
  ) AS t;
COMMIT;
"
execsql "$query"

log "Exportando tabela final de candidatura"
rows pgexport "$DATABASE_URL" "candidatura_final" "${final_csv_filename}"

log "Extraindo estatísticas"
select="
SELECT
  ano,
  COUNT(*) AS registros,
  COUNT(DISTINCT cpf) AS cpfs_distintos,
  COUNT(DISTINCT titulo_eleitoral) AS titulos_eleitorais_distintos
"
where="WHERE COALESCE(cpf, '') IN ('', '00000000004', '4', '-4')"
group_order="GROUP BY 1 ORDER BY 1"
log " -> Candidaturas com CPFs totais e distintos por ano (ANTES de cruzar com filiação + candidaturas históricas):"
execsql "${select} FROM candidatura_orig ${group_order}"
log " -> Candidaturas com CPFs totais e distintos por ano (DEPOIS de cruzar com filiação + candidaturas históricas):"
execsql "${select} FROM candidatura_final ${group_order}"
log " -> Candidaturas com CPFs em branco por ano (ANTES de cruzar com filiação + candidaturas históricas):"
execsql "${select} FROM candidatura_orig ${where} ${group_order}"
log " -> Candidaturas com CPFs em branco por ano (DEPOIS de cruzar com filiação + candidaturas históricas):"
execsql "${select} FROM candidatura_final ${where} ${group_order}"
