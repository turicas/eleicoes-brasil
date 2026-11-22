import csv
import gzip
import os
import shutil
import subprocess
import tempfile
import unittest
import uuid
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import pytest

import settings
from extractors import CandidaturaExtractor


class CandidaturaExtractorTestCase(unittest.TestCase):
    def assert_fix_fobj(self, input_str, expected_str):
        extractor = CandidaturaExtractor()
        result = extractor.fix_fobj(StringIO(input_str))
        self.assertEqual(result.read(), expected_str)

    def test_fix_line_correct_escape(self):
        input_data = '''"83494650853";"SONIA ""MEREU""";"2";"DEFERIDO"'''
        expected_data = '''"83494650853";"SONIA ""MEREU""";"2";"DEFERIDO"'''
        self.assert_fix_fobj(input_data, expected_data)

    def test_fix_line_incorrect_escape(self):
        input_data = '''"83494650853";"SONIA "MEREU"";"2";"DEFERIDO"'''
        expected_data = '''"83494650853";"SONIA ""MEREU""";"2";"DEFERIDO"'''
        self.assert_fix_fobj(input_data, expected_data)

    def test_fix_line_incorrect_escape_2(self):
        input_data = '''"83494650853";"SONIA MEREU"";"2";"DEFERIDO"'''
        expected_data = '''"83494650853";"SONIA MEREU""";"2";"DEFERIDO"'''
        self.assert_fix_fobj(input_data, expected_data)

    def test_fix_line_incorrect_escape_3(self):
        input_data = '''"61937410978";"DAVID ''XIXICO"";"2";"DEFERIDO"'''
        expected_data = '''"61937410978";"DAVID ''XIXICO""";"2";"DEFERIDO"'''
        self.assert_fix_fobj(input_data, expected_data)

    def test_fix_line_incorrect_escape_4(self):
        input_data = '''"61937410978";""DAVID XIXICO"";"2";"DEFERIDO"'''
        expected_data = '''"61937410978";"""DAVID XIXICO""";"2";"DEFERIDO"'''
        self.assert_fix_fobj(input_data, expected_data)

    def test_converte_dados_nao_divulgaveis_em_campos_vazios(self):
        fields = [
            "ano",
            "numero_sequencial",
            "codigo_cargo",
            "cargo",
            "cpf",
            "nome",
            "data_eleicao",
            "data_aceite",
            "data_nascimento",
            "sigla_unidade_federativa",
            "sigla_unidade_federativa_nascimento",
            "titulo_eleitoral",
            "candidatura_inserida_urna",
            "email",
            "nome_social",
            "codigo_genero",
            "etnia",
            "estado_civil",
            "genero",
            "grau_instrucao",
            "unidade_eleitoral",
            "tipo_abrangencia_eleicao",
            "tipo_eleicao",
            "tipo_agremiacao",
            "ocupacao",
        ]
        row = [
            "2024",
            "123",
            "1",
            "PRESIDENTE",
            "-4",
            "CANDIDATO NAO DIVULGAVEL",
            "",
            "",
            "",
            "BR",
            "Não divulgável",
            "-4",
            "SIM",
            "NÃO DIVULGÁVEL",
            "Não divulgável",
            "-4",
            "PARDA",
            "CASADO(A)",
            "FEMININO",
            "ENSINO MÉDIO COMPLETO",
            "ABADIA DE GOIÁS",
            "MUNICIPAL",
            "ELEIÇÃO SUPLEMENTAR",
            "PARTIDO ISOLADO",
            "ADVOGADO",
        ]

        result = CandidaturaExtractor().convert_row(fields, fields)(row)

        self.assertEqual(result["cpf"], "")
        self.assertIsNone(result["pessoa_uuid"])
        self.assertEqual(result["titulo_eleitoral"], "")
        self.assertEqual(result["email"], "")
        self.assertEqual(result["nome_social"], "")
        self.assertEqual(result["codigo_genero"], "")
        self.assertEqual(result["sigla_unidade_federativa_nascimento"], "")

    def test_conversao_preserva_nome_original_e_nome_urna_e_calcula_nome_exibicao(self):
        fields = [
            "ano",
            "numero_sequencial",
            "codigo_cargo",
            "cargo",
            "cpf",
            "nome",
            "nome_urna",
            "data_eleicao",
            "data_aceite",
            "data_nascimento",
            "sigla_unidade_federativa",
            "sigla_unidade_federativa_nascimento",
            "titulo_eleitoral",
            "candidatura_inserida_urna",
            "etnia",
            "estado_civil",
            "genero",
            "grau_instrucao",
            "unidade_eleitoral",
            "tipo_abrangencia_eleicao",
            "tipo_eleicao",
            "tipo_agremiacao",
            "ocupacao",
        ]
        row = [
            "2024",
            "123456789",
            "6",
            "DEPUTADO FEDERAL",
            "12345678901",
            "LUIZ INACIO LULA DA SILVA",
            "CB PM LULA",
            "06/10/2024",
            "15/08/2024",
            "27/10/1945",
            "SP",
            "PE",
            "123456789012",
            "SIM",
            "PRETA",
            "SOLTEIRO(A)",
            "MASCULINO",
            "SUPERIOR INCOMPLETO",
            "AFONSO CLÁUDIO",
            "FEDERAL",
            "ELEIÇÃO SUPLEMENTAR",
            "COLIGAÇÃO",
            "PROFESSOR DE ENSINO MÉDIO",
        ]

        result = CandidaturaExtractor().convert_row(fields, fields)(row)

        self.assertEqual(result["nome"], "LUIZ INACIO LULA DA SILVA")
        self.assertEqual(result["nome_exibicao"], "Luiz Inacio Lula da Silva")
        self.assertEqual(result["nome_urna"], "CB PM LULA")  # Preserva nome_urna como publicado

    def test_download_adiciona_cache_busting_em_urls_do_tse(self):
        extractor = CandidaturaExtractor()
        with tempfile.TemporaryDirectory() as tmpdir:
            orig_path = settings.DOWNLOAD_PATH
            try:
                settings.DOWNLOAD_PATH = Path(tmpdir)
                chamadas = []

                def fake_download_file(url, **kwargs):
                    chamadas.append(url)
                    temp_fobj = tempfile.NamedTemporaryFile(delete=False)
                    temp_fobj.write(b"conteudo")
                    temp_fobj.close()
                    return temp_fobj.name

                with patch("extractors.download_file", side_effect=fake_download_file):
                    extractor.download(2026, force=True)

                self.assertEqual(len(chamadas), 1)
                self.assertIn("cdn.tse.jus.br", chamadas[0])
                self.assertIn("_=", chamadas[0])
            finally:
                settings.DOWNLOAD_PATH = orig_path

    def test_uses_2024_headers_for_2026(self):
        headers = CandidaturaExtractor().get_headers(2026, None, "consulta_cand_2026_AC.csv")

        self.assertEqual(headers["year_fields"][0].nome_tse, "DT_GERACAO")
        self.assertEqual(headers["year_fields"][-1].nome_tse, "DS_SIT_TOT_TURNO")


@pytest.fixture
def candidatura_identidade():
    return {
        "ano": "2024",
        "numero_sequencial": "123",
        "codigo_cargo": "6",
        "cargo": "DEPUTADO FEDERAL",
        "cpf": "12345678901",
        "nome": "JOÃO D´ÁVILA",
        "nome_urna": "JOÃO",
        "data_eleicao": "06/10/2024",
        "data_aceite": "",
        "data_nascimento": "",
        "sigla_unidade_federativa": "SP",
        "sigla_unidade_federativa_nascimento": "SP",
        "titulo_eleitoral": "",
        "candidatura_inserida_urna": "SIM",
        "etnia": "",
        "estado_civil": "",
        "genero": "",
        "grau_instrucao": "",
        "unidade_eleitoral": "SÃO PAULO",
        "tipo_abrangencia_eleicao": "FEDERAL",
        "tipo_eleicao": "ELEIÇÃO ORDINÁRIA",
        "tipo_agremiacao": "PARTIDO ISOLADO",
        "ocupacao": "",
    }


def converte_candidatura_identidade(candidatura_identidade):
    campos = list(candidatura_identidade)
    return CandidaturaExtractor().convert_row(campos, campos)(list(candidatura_identidade.values()))


@pytest.mark.parametrize(
    "nome,esperado",
    [
        ("JOÃO D´ÁVILA", "6bf49b6a-7d3f-5b93-85ad-485a15e69d14"),
        ("` D' ÁVILA", "3a1f337d-ddea-5390-9d1b-1c5e652ff3cd"),
        (" ANA  MARIA ", "66010900-8181-5149-9aad-932ef9cbe79c"),
        ("MARIA DE SOUZA", "8c262b4d-fb51-5b0a-9184-033e3aeb9118"),
        ("JOÃO-MARIA III", "f2973e32-a8f4-5e93-8ce7-4cd981959577"),
        ("MCDONALD D’ÁVILA", "84617c8c-ff82-5035-9e23-4f1739ea5fe6"),
    ],
)
def test_uuid_compativel_com_identidade_publicada(candidatura_identidade, nome, esperado):
    candidatura_identidade["nome"] = nome
    assert str(converte_candidatura_identidade(candidatura_identidade)["pessoa_uuid"]) == esperado


def test_nome_original_e_apresentacao_separados(candidatura_identidade):
    resultado = converte_candidatura_identidade(candidatura_identidade)
    assert resultado["nome"] == "JOÃO D´ÁVILA"
    assert resultado["nome_exibicao"] == "João D'Ávila"
    assert resultado["nome_urna"] == "JOÃO"


@pytest.mark.parametrize("campo", ["nome", "nome_urna"])
@pytest.mark.parametrize(
    "valor,esperado",
    [
        ("ANA\xa0MARIA", "ANA MARIA"),
        ("ANA\xa0\xa0D´ÁVILA", "ANA D´ÁVILA"),
        ("ANA MARIA", "ANA MARIA"),
        ("ANA  MARIA", "ANA MARIA"),
        ("ANAMARIA", "ANAMARIA"),
        ("ANA\u2003MARIA", "ANA MARIA"),
        ("ANA\t\n\xa0 MARIA", "ANA MARIA"),
        ("ANA\u202f\u202fMARIA", "ANA MARIA"),
        ("ANA\r\nMARIA", "ANA MARIA"),
        ("ANA\v\fMARIA", "ANA MARIA"),
        ("ANA\u200bMARIA", "ANA\u200bMARIA"),
        ("SOLANGE JANE  TAVARES DUAILIBE DE JESUS", "SOLANGE JANE TAVARES DUAILIBE DE JESUS"),
        ("AMELIO CAYRES DE  ALMEIDA", "AMELIO CAYRES DE ALMEIDA"),
        ("JOSÉ AUGUSTO  RODRIGUES", "JOSÉ AUGUSTO RODRIGUES"),
        ("ANA DE   CARLI", "ANA DE CARLI"),
    ],
)
def test_nomes_normalizam_sequencias_de_espacos(candidatura_identidade, campo, valor, esperado):
    candidatura_identidade[campo] = valor
    resultado = converte_candidatura_identidade(candidatura_identidade)
    assert resultado[campo] == esperado


@pytest.mark.parametrize("espacos", ["\xa0", "  ", "\u2003", "\t\n\xa0 "])
def test_normalizacao_de_espacos_preserva_identidade_e_apresentacao(candidatura_identidade, espacos):
    candidatura_identidade["nome"] = "ANA MARIA D´ÁVILA"
    esperado = converte_candidatura_identidade(candidatura_identidade)
    candidatura_identidade["nome"] = f"ANA{espacos}MARIA{espacos}D´ÁVILA"
    resultado = converte_candidatura_identidade(candidatura_identidade)
    assert resultado["pessoa_uuid"] == esperado["pessoa_uuid"]
    assert resultado["nome_exibicao"] == esperado["nome_exibicao"] == "Ana Maria D'Ávila"


def test_identidade_independe_da_apresentacao(candidatura_identidade, monkeypatch):
    import extractors

    esperado = converte_candidatura_identidade(candidatura_identidade)["pessoa_uuid"]
    monkeypatch.setattr(extractors, "nome_bonito", lambda nome: "Apresentação diferente")
    resultado = converte_candidatura_identidade(candidatura_identidade)
    assert resultado["pessoa_uuid"] == esperado
    assert resultado["nome_exibicao"] == "Apresentação diferente"


@pytest.mark.parametrize("cpf", ["", "#NULO#", "-4"])
def test_pessoa_sem_cpf_nao_ganha_uuid(candidatura_identidade, cpf):
    candidatura_identidade["cpf"] = cpf
    assert converte_candidatura_identidade(candidatura_identidade)["pessoa_uuid"] is None


def test_nome_ausente_nao_quebra_conversao(candidatura_identidade):
    candidatura_identidade["nome"] = "#NULO#"
    resultado = converte_candidatura_identidade(candidatura_identidade)
    assert resultado["nome"] == resultado["nome_exibicao"] == ""


def test_nome_exibicao_no_schema_dicionario_e_exportacao(candidatura_identidade, tmp_path):
    import csv
    from io import StringIO

    import rows

    import settings
    from tse import create_final_headers

    extractor = CandidaturaExtractor()
    assert extractor.schema["nome_exibicao"] is rows.fields.TextField
    destino = tmp_path / "candidatura_final.csv"
    create_final_headers("candidatura", extractor.order_columns, destino, extractor.calculated_fields)
    with destino.open() as arquivo:
        gerado = list(csv.DictReader(arquivo))
    with (settings.HEADERS_PATH / "candidatura_final.csv").open() as arquivo:
        assert gerado == list(csv.DictReader(arquivo))
    descricao = next(campo["descricao"] for campo in gerado if campo["nome_final"] == "nome_exibicao")
    assert "calculada" in descricao and "Aparece no TSE" not in descricao
    metadados = extractor.get_headers(2024, None, "consulta_cand_2024_SP.csv")
    assert "nome_exibicao" not in [campo.nome_final for campo in metadados["year_fields"]]
    campos_finais = [campo.nome_final for campo in metadados["final_fields"] if campo.nome_final]
    resultado = extractor.convert_row(list(candidatura_identidade), campos_finais)(
        list(candidatura_identidade.values())
    )
    saida = StringIO()
    escritor = csv.DictWriter(saida, fieldnames=list(extractor.schema))
    escritor.writeheader()
    escritor.writerow(resultado)
    publicado = next(csv.DictReader(StringIO(saida.getvalue())))
    assert publicado["nome"] == candidatura_identidade["nome"]
    assert publicado["nome_exibicao"] == "João D'Ávila"


def test_extracao_publica_preserva_header_tse_e_calcula_apresentacao(candidatura_identidade, tmp_path, monkeypatch):
    import csv
    from io import StringIO
    from zipfile import ZipFile

    import settings
    from utils import TSEDialect

    extractor = CandidaturaExtractor()
    monkeypatch.setattr(settings, "DOWNLOAD_PATH", tmp_path)
    metadados = extractor.get_headers(2024, None, "consulta_cand_2024_SP.csv")
    colunas = list(metadados["year_fields"])
    conteudo = StringIO()
    escritor = csv.writer(conteudo, dialect=TSEDialect)
    escritor.writerow([campo.nome_tse for campo in colunas])
    escritor.writerow([candidatura_identidade.get(campo.nome_final, "") for campo in colunas])
    destino = extractor.download_filename(2024)
    destino.parent.mkdir(parents=True)
    with ZipFile(destino, "w") as arquivo:
        arquivo.writestr("consulta_cand_2024_SP.csv", conteudo.getvalue().encode("latin-1"))
    resultados = list(extractor.extract(2024))
    assert len(resultados) == 1
    assert resultados[0]["nome"] == candidatura_identidade["nome"]
    assert resultados[0]["nome_exibicao"] == "João D'Ávila"
    assert str(resultados[0]["pessoa_uuid"]) == "6bf49b6a-7d3f-5b93-85ad-485a15e69d14"


@pytest.mark.parametrize("ano", [2018, 2020, 2022, 2024, 2026])
def test_cnpj_na_extracao_respeita_formato_do_ano(ano, candidatura_identidade, tmp_path, monkeypatch):
    from zipfile import ZipFile

    from utils import TSEDialect

    extractor = CandidaturaExtractor()
    monkeypatch.setattr(settings, "DOWNLOAD_PATH", tmp_path)
    metadados = extractor.get_headers(ano, None, f"consulta_cand_{ano}_SP.csv")
    colunas = list(metadados["year_fields"])
    assert ("NR_CNPJ_CANDIDATO" in [campo.nome_tse for campo in colunas]) == (ano >= 2022)
    dados = {**candidatura_identidade, "ano": str(ano), "cnpj": "00123456000100"}
    conteudo = StringIO()
    escritor = csv.writer(conteudo, dialect=TSEDialect)
    escritor.writerow([campo.nome_tse for campo in colunas])
    escritor.writerow([dados.get(campo.nome_final, "") for campo in colunas])
    destino = extractor.download_filename(ano)
    destino.parent.mkdir(parents=True)
    with ZipFile(destino, "w") as arquivo:
        arquivo.writestr(f"consulta_cand_{ano}_SP.csv", conteudo.getvalue().encode("latin-1"))
    resultado = list(extractor.extract(ano))
    assert len(resultado) == 1
    assert resultado[0]["cnpj"] == ("00123456000100" if ano >= 2022 else "")


@pytest.mark.parametrize(
    "cnpj,esperado",
    [("00123456000100", "00123456000100"), ("", ""), ("#NULO", ""), ("#NULO#", ""), ("-4", ""), ("00000000000000", "")],
)
def test_cnpj_preserva_texto_e_normaliza_ausencia(candidatura_identidade, cnpj, esperado):
    extractor = CandidaturaExtractor()
    metadados = extractor.get_headers(2024, None, "consulta_cand_2024_SP.csv")
    finais = [campo.nome_final for campo in metadados["final_fields"] if campo.nome_final]
    dados = {**candidatura_identidade, "cnpj": cnpj}
    resultado = extractor.convert_row(list(dados), finais)(list(dados.values()))
    assert resultado["cnpj"] == esperado


def test_cnpj_no_schema_e_dicionario():
    import rows

    extractor = CandidaturaExtractor()
    assert extractor.schema["cnpj"] is rows.fields.TextField
    with (settings.HEADERS_PATH / "candidatura_final.csv").open(encoding="utf-8", newline="") as entrada:
        campo = next(campo for campo in csv.DictReader(entrada) if campo["nome_final"] == "cnpj")
    assert "NR_CNPJ_CANDIDATO (2022)" in campo["descricao"]
    assert "Coluna adicionada em 2022" in campo["descricao"]
    assert "campanha eleitoral" in campo["descricao"]


@pytest.fixture
def candidatura_categorias():
    return {
        "ano": "2024",
        "numero_sequencial": "123",
        "codigo_cargo": "6",
        "cargo": "DEPUTADO FEDERAL",
        "cpf": "12345678901",
        "nome": "JOÃO D´ÁVILA",
        "nome_urna": "JOÃO",
        "data_eleicao": "06/10/2024",
        "data_aceite": "",
        "data_nascimento": "",
        "sigla_unidade_federativa": "SP",
        "sigla_unidade_federativa_nascimento": "SP",
        "titulo_eleitoral": "",
        "candidatura_inserida_urna": "SIM",
        "etnia": "",
        "estado_civil": "",
        "genero": "",
        "grau_instrucao": "",
        "unidade_eleitoral": "SÃO PAULO",
        "tipo_abrangencia_eleicao": "FEDERAL",
        "tipo_eleicao": "ELEIÇÃO ORDINÁRIA",
        "tipo_agremiacao": "PARTIDO ISOLADO",
        "ocupacao": "",
    }


def converte_candidatura_categorias(candidatura_categorias):
    campos = list(candidatura_categorias)
    return CandidaturaExtractor().convert_row(campos, campos)(list(candidatura_categorias.values()))


CATEGORIAS_HISTORICAS = [
    ("estado_civil", "NÃO INFORMADO", "Não informado"),
    ("genero", "NÃO INFORMADO", "Não informado"),
    ("grau_instrucao", "1º GRAU COMPLETO", "1º grau completo"),
    ("grau_instrucao", "1º GRAU INCOMPLETO", "1º grau incompleto"),
    ("grau_instrucao", "2º GRAU COMPLETO", "2º grau completo"),
    ("grau_instrucao", "2º GRAU INCOMPLETO", "2º grau incompleto"),
    ("grau_instrucao", "FUNDAMENTAL COMPLETO", "Ensino fundamental completo"),
    ("grau_instrucao", "FUNDAMENTAL INCOMPLETO", "Ensino fundamental incompleto"),
    ("grau_instrucao", "MÉDIO COMPLETO", "Ensino médio completo"),
    ("grau_instrucao", "MÉDIO INCOMPLETO", "Ensino médio incompleto"),
    ("grau_instrucao", "NÃO INFORMADO", "Não informado"),
    ("tipo_agremiacao", "", ""),
    ("tipo_eleicao", "ORDINÁRIA", "Eleição ordinária"),
]


@pytest.mark.parametrize("campo,original,esperado", CATEGORIAS_HISTORICAS)
def test_categorias_historicas(candidatura_categorias, campo, original, esperado):
    candidatura_categorias[campo] = original
    assert converte_candidatura_categorias(candidatura_categorias)[campo] == esperado


@pytest.mark.parametrize("campo", ["estado_civil", "genero", "grau_instrucao", "tipo_agremiacao", "tipo_eleicao"])
def test_categoria_desconhecida_nao_e_silenciada(candidatura_categorias, campo):
    candidatura_categorias[campo] = "CATEGORIA SEM SIGNIFICADO CONFIRMADO"
    with pytest.raises(KeyError):
        converte_candidatura_categorias(candidatura_categorias)


@pytest.mark.parametrize("campo", ["estado_civil", "genero", "grau_instrucao", "tipo_agremiacao"])
@pytest.mark.parametrize("ausencia", ["", "#NULO#", "#NE#"])
def test_ausencia_de_categoria(candidatura_categorias, campo, ausencia):
    candidatura_categorias[campo] = ausencia
    assert converte_candidatura_categorias(candidatura_categorias)[campo] == ""


@pytest.fixture
def candidatura_sentinelas():
    return {
        "ano": "2024",
        "numero_sequencial": "123",
        "codigo_cargo": "6",
        "cargo": "DEPUTADO FEDERAL",
        "cpf": "12345678901",
        "nome": "JOÃO D´ÁVILA",
        "nome_urna": "JOÃO",
        "data_eleicao": "06/10/2024",
        "data_aceite": "",
        "data_nascimento": "",
        "sigla_unidade_federativa": "SP",
        "sigla_unidade_federativa_nascimento": "SP",
        "titulo_eleitoral": "",
        "candidatura_inserida_urna": "SIM",
        "etnia": "",
        "estado_civil": "",
        "genero": "",
        "grau_instrucao": "",
        "unidade_eleitoral": "SÃO PAULO",
        "tipo_abrangencia_eleicao": "FEDERAL",
        "tipo_eleicao": "ELEIÇÃO ORDINÁRIA",
        "tipo_agremiacao": "PARTIDO ISOLADO",
        "ocupacao": "",
        "idade_data_posse": "42",
        "codigo_etnia": "1",
        "numero_partido": "10",
        "despesa_maxima_campanha": "0",
    }


def converte_candidatura_sentinelas(extractor, dados):
    campos = list(dados)
    return extractor.convert_row(campos, campos)(list(dados.values()))


@pytest.mark.parametrize("sentinela", ["-1", "-3", "-4", "#NULO", "#NULO#", "#NE", "#NE#", "NÃO DIVULGÁVEL"])
@pytest.mark.parametrize(
    "campo",
    [
        "cpf",
        "titulo_eleitoral",
        "codigo_etnia",
        "idade_data_posse",
        "numero_partido",
        "nome",
        "nome_urna",
        "data_eleicao",
        "data_nascimento",
        "tipo_eleicao",
        "tipo_abrangencia_eleicao",
        "estado_civil",
        "genero",
        "grau_instrucao",
        "etnia",
        "tipo_agremiacao",
        "ocupacao",
        "candidatura_inserida_urna",
    ],
)
def test_ausencia_nao_monetaria_em_candidatura(candidatura_sentinelas, campo, sentinela):
    candidatura_sentinelas[campo] = sentinela
    resultado = converte_candidatura_sentinelas(CandidaturaExtractor(), candidatura_sentinelas)
    assert resultado[campo] in ("", None)
    if campo == "cpf":
        assert resultado["pessoa_uuid"] is None
    if campo == "nome":
        assert resultado["nome_exibicao"] == ""


@pytest.mark.parametrize("valor", ["-4", "0", "-1,25", "-113,14"])
def test_candidatura_preserva_valor_monetario(candidatura_sentinelas, valor):
    candidatura_sentinelas["despesa_maxima_campanha"] = valor
    assert (
        converte_candidatura_sentinelas(CandidaturaExtractor(), candidatura_sentinelas)["despesa_maxima_campanha"]
        == valor
    )


def test_cpf_real_mantem_uuid_publicado(candidatura_sentinelas):
    assert (
        str(converte_candidatura_sentinelas(CandidaturaExtractor(), candidatura_sentinelas)["pessoa_uuid"])
        == "6bf49b6a-7d3f-5b93-85ad-485a15e69d14"
    )


@pytest.mark.parametrize("valor", ["-1", "-3", "-1,00", "-3,00", "-1.00", "-3.00"])
def test_limite_de_despesa_sentinela_e_ausencia(candidatura_sentinelas, valor):
    candidatura_sentinelas["despesa_maxima_campanha"] = valor
    resultado = converte_candidatura_sentinelas(CandidaturaExtractor(), candidatura_sentinelas)
    assert resultado["despesa_maxima_campanha"] == ""


def consulta_conserta(banco, sql):
    resultado = subprocess.run(
        ["psql", "--no-psqlrc", "--set=ON_ERROR_STOP=1", "--tuples-only", "--no-align", banco],
        input=sql,
        text=True,
        capture_output=True,
        check=True,
        timeout=5,
    )
    return resultado.stdout.strip()


def grava_csv_conserta(arquivo, campos, registros):
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(arquivo, "wt", encoding="utf-8", newline="") as saida:
        writer = csv.DictWriter(saida, fieldnames=campos)
        writer.writeheader()
        writer.writerows(registros)


def prepara_dados_conserta(diretorio, candidaturas, filiacoes):
    with (diretorio / "schema/candidatura.csv").open(encoding="utf-8", newline="") as entrada:
        campos = [registro["field_name"] for registro in csv.DictReader(entrada)]
    registros = []
    for indice, candidatura in enumerate(candidaturas, start=1):
        registro = dict.fromkeys(campos, "")
        registro.update(
            ano="2024",
            candidatura_uuid=str(uuid.UUID(int=indice)),
            numero_sequencial=str(indice),
            nome="ANA MARIA",
            nome_exibicao="Ana Maria",
            data_nascimento="1980-01-02",
        )
        registro.update(candidatura)
        registros.append(registro)
    grava_csv_conserta(diretorio / "data/output/candidatura.csv.gz", campos, registros)
    grava_csv_conserta(
        diretorio / "data/output/filiacao_partidaria.csv.gz",
        ["titulo_eleitor", "cpf", "nome"],
        [{"nome": "ANA MARIA", **filiacao} for filiacao in filiacoes],
    )


@pytest.fixture
def ambiente_conserta(postgres_local, tmp_path, monkeypatch):
    from urllib.parse import quote

    binarios, sockets = postgres_local
    monkeypatch.setenv("PATH", f"{binarios}{os.pathsep}{os.environ['PATH']}")
    nome_banco = f"candidatura_{uuid.uuid4().hex}"
    conexao = f"postgresql://postgres@/postgres?host={quote(str(sockets))}"
    consulta_conserta(conexao, f'CREATE DATABASE "{nome_banco}";')
    banco = f"postgresql://postgres@/{nome_banco}?host={quote(str(sockets))}"
    projeto = Path(__file__).resolve().parents[1]
    for arquivo in ("scripts/conserta-candidatura-2024.sh", "schema/candidatura.csv", "sql/urlid.sql"):
        destino = tmp_path / arquivo
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(projeto / arquivo, destino)
    prepara_dados_conserta(
        tmp_path,
        [{"titulo_eleitoral": "001234", "cpf": ""}],
        [{"titulo_eleitor": "1234", "cpf": "11111111111"}],
    )
    return tmp_path, banco


def executa_conserta(diretorio, banco):
    ambiente = dict(os.environ, DATABASE_URL=banco)
    return subprocess.run(
        ["bash", "scripts/conserta-candidatura-2024.sh"],
        cwd=diretorio,
        env=ambiente,
        capture_output=True,
        check=True,
        text=True,
        timeout=10,
    )


class TestConsertaCandidatura:
    def test_historico_exige_nome_e_nascimento_no_mesmo_registro(self, ambiente_conserta):
        diretorio, banco = ambiente_conserta
        historicos = [
            {"ano": "2020", "titulo_eleitoral": "001", "cpf": "11111111111"},
            {"ano": "2020", "titulo_eleitoral": "002", "cpf": "11111111111", "nome": "OUTRA PESSOA"},
            {"ano": "2020", "titulo_eleitoral": "003", "cpf": "11111111111", "data_nascimento": "1981-01-02"},
            {"ano": "2020", "titulo_eleitoral": "004", "cpf": "11111111111"},
            {"ano": "2020", "titulo_eleitoral": "005", "cpf": "11111111111", "data_nascimento": ""},
            {"ano": "2020", "titulo_eleitoral": "006", "cpf": "11111111111", "nome": ""},
            {"ano": "2020", "titulo_eleitoral": "007", "cpf": "11111111111", "data_nascimento": "1981-01-02"},
            {"ano": "2020", "titulo_eleitoral": "007", "cpf": "11111111111", "nome": "OUTRA PESSOA"},
            {"ano": "2020", "titulo_eleitoral": "008", "cpf": "11111111111"},
            {"ano": "2020", "titulo_eleitoral": "009", "cpf": "11111111111", "nome": "..."},
            {"ano": "2020", "titulo_eleitoral": "010", "cpf": "11111111111", "nome": "ANA MARI"},
        ]
        alvos = [
            {"titulo_eleitoral": "1", "nome": "ÁNA  MARIA"},
            {"titulo_eleitoral": "2"},
            {"titulo_eleitoral": "3"},
            {"titulo_eleitoral": "4", "data_nascimento": ""},
            {"titulo_eleitoral": "5"},
            {"titulo_eleitoral": "6", "nome": ""},
            {"titulo_eleitoral": "7"},
            {"titulo_eleitoral": "8", "ano": "2014"},
            {"titulo_eleitoral": "9", "nome": "..."},
            {"titulo_eleitoral": "10"},
        ]
        prepara_dados_conserta(diretorio, historicos + alvos, [])
        executa_conserta(diretorio, banco)
        with gzip.open(
            diretorio / "data/output/candidatura_final.csv.gz", "rt", encoding="utf-8", newline=""
        ) as entrada:
            registros = list(csv.DictReader(entrada))
        assert len(registros) == len(historicos) + len(alvos)
        por_sequencial = {int(registro["numero_sequencial"]): registro for registro in registros}
        for indice, alvo in enumerate(alvos, start=len(historicos) + 1):
            resultado = por_sequencial[indice]
            if alvo["titulo_eleitoral"] in ("1", "8"):
                assert resultado["cpf"] == "11111111111"
                assert resultado["pessoa_uuid"] == consulta_conserta(
                    banco, f"SELECT person_uuid('11111111111', '{alvo.get('nome', 'ANA MARIA')}');"
                )
            else:
                assert resultado["cpf"] == resultado["pessoa_uuid"] == ""
        assert all(por_sequencial[indice]["cpf"] == "11111111111" for indice in range(1, len(historicos) + 1))

    def test_filiacao_exige_nome_mas_nao_nascimento(self, ambiente_conserta):
        diretorio, banco = ambiente_conserta
        candidaturas = [
            {"titulo_eleitoral": "1", "nome": "ÁNA  MARIA", "data_nascimento": ""},
            {"titulo_eleitoral": "2"},
            {"titulo_eleitoral": "3"},
            {"titulo_eleitoral": "4", "nome": ""},
            {"titulo_eleitoral": "5", "nome": "..."},
            {"titulo_eleitoral": "6", "cpf": "22222222222"},
            {"titulo_eleitoral": "7", "nome": "ANA MARIA"},
            {"titulo_eleitoral": "007", "cpf": "11111111111", "ano": "2020", "data_nascimento": "1981-01-02"},
            {"titulo_eleitoral": "8"},
        ]
        filiacoes = [
            {"titulo_eleitor": "001", "cpf": "11111111111", "nome": "ANA MARIA"},
            {"titulo_eleitor": "001", "cpf": "11111111111", "nome": "ÁNA MARIA"},
            {"titulo_eleitor": "002", "cpf": "11111111111", "nome": "OUTRA PESSOA"},
            {"titulo_eleitor": "003", "cpf": "11111111111", "nome": ""},
            {"titulo_eleitor": "004", "cpf": "11111111111", "nome": ""},
            {"titulo_eleitor": "005", "cpf": "11111111111", "nome": "..."},
            {"titulo_eleitor": "006", "cpf": "22222222222", "nome": "OUTRA PESSOA"},
            {"titulo_eleitor": "007", "cpf": "11111111111", "nome": "ANA MARIA"},
            {"titulo_eleitor": "008", "cpf": "11111111111", "nome": "ANA MARI"},
        ]
        prepara_dados_conserta(diretorio, candidaturas, filiacoes)
        executa_conserta(diretorio, banco)
        assert consulta_conserta(banco, "SELECT COUNT(*) FROM candidatura_final;") == str(len(candidaturas))
        assert (
            consulta_conserta(
                banco,
                "SELECT STRING_AGG(COALESCE(cpf, '-'), ',' ORDER BY numero_sequencial::integer) FROM candidatura_final;",
            )
            == "11111111111,-,-,-,-,22222222222,11111111111,11111111111,-"
        )

    def test_correspondencias_preservam_nascimento_e_nao_multiplicam_registros(self, ambiente_conserta):
        diretorio, banco = ambiente_conserta
        prepara_dados_conserta(
            diretorio,
            [
                {"ano": "2020", "titulo_eleitoral": "001", "cpf": "11111111111"},
                {"titulo_eleitoral": "1"},
                {"titulo_eleitoral": "1", "data_nascimento": "1981-01-02"},
                {"ano": "2020", "titulo_eleitoral": "002", "cpf": "11111111111"},
                {"titulo_eleitoral": "2"},
            ],
            [
                {"titulo_eleitor": "002", "cpf": "11111111111"},
                {"titulo_eleitor": "002", "cpf": "11111111111", "nome": "ÁNA MARIA"},
            ],
        )
        executa_conserta(diretorio, banco)
        assert consulta_conserta(banco, "SELECT COUNT(*) FROM candidatura_final;") == "5"
        assert (
            consulta_conserta(
                banco,
                "SELECT STRING_AGG(COALESCE(cpf, '-'), ',' ORDER BY numero_sequencial::integer) FROM candidatura_final;",
            )
            == "11111111111,11111111111,-,11111111111,11111111111"
        )

    def test_cnpj_da_campanha_e_preservado_ao_preencher_cpf(self, ambiente_conserta):
        diretorio, banco = ambiente_conserta
        prepara_dados_conserta(
            diretorio,
            [
                {"ano": "2020", "titulo_eleitoral": "001", "cpf": "11111111111", "cnpj": "00123456000100"},
                {"titulo_eleitoral": "1", "cnpj": "00987654000100"},
                {"titulo_eleitoral": "1", "cnpj": ""},
            ],
            [],
        )
        executa_conserta(diretorio, banco)
        with gzip.open(
            diretorio / "data/output/candidatura_final.csv.gz", "rt", encoding="utf-8", newline=""
        ) as entrada:
            registros = list(csv.DictReader(entrada))
        assert len(registros) == 3
        por_sequencial = {registro["numero_sequencial"]: registro for registro in registros}
        assert [por_sequencial[str(indice)]["cnpj"] for indice in (1, 2, 3)] == ["00123456000100", "00987654000100", ""]
        assert all(registro["cpf"] == "11111111111" for registro in registros)
        with (diretorio / "schema/candidatura.csv").open(encoding="utf-8", newline="") as entrada:
            assert list(registros[0]) == [campo["field_name"] for campo in csv.DictReader(entrada)]

    def test_conflitos_sao_verificados_antes_de_nome_e_nascimento(self, ambiente_conserta):
        diretorio, banco = ambiente_conserta
        candidaturas = [
            {"titulo_eleitoral": "1"},
            {"titulo_eleitoral": "2"},
            {"titulo_eleitoral": "3"},
            {"titulo_eleitoral": "4"},
            {"titulo_eleitoral": "5"},
            {"titulo_eleitoral": "001", "cpf": "22222222222", "nome": "OUTRA PESSOA", "data_nascimento": "1981-01-02"},
            {"titulo_eleitoral": "002", "cpf": "11111111111"},
            {"titulo_eleitoral": "002", "cpf": "22222222222", "nome": "OUTRA PESSOA"},
            {"titulo_eleitoral": "004", "cpf": "-4"},
            {"titulo_eleitoral": "005", "cpf": "11111111111"},
        ]
        filiacoes = [
            {"titulo_eleitor": "001", "cpf": "11111111111"},
            {"titulo_eleitor": "003", "cpf": "11111111111"},
            {"titulo_eleitor": "003", "cpf": "22222222222", "nome": "OUTRA PESSOA"},
            {"titulo_eleitor": "004", "cpf": "11111111111"},
            {"titulo_eleitor": "005", "cpf": "-4", "nome": "OUTRA PESSOA"},
        ]
        prepara_dados_conserta(diretorio, candidaturas, filiacoes)
        executa_conserta(diretorio, banco)
        assert consulta_conserta(banco, "SELECT COUNT(*) FROM candidatura_final;") == str(len(candidaturas))
        assert (
            consulta_conserta(
                banco,
                "SELECT STRING_AGG(COALESCE(cpf, '-'), ',' ORDER BY numero_sequencial::integer) FROM candidatura_final;",
            )
            == "-,-,-,11111111111,11111111111,22222222222,11111111111,22222222222,11111111111,11111111111"
        )

    @pytest.mark.parametrize("cpfs", [("11111111111", "11111111111"), ("11111111111", "22222222222")])
    def test_grafias_do_mesmo_titulo_nao_multiplicam_candidaturas(self, ambiente_conserta, cpfs):
        diretorio, banco = ambiente_conserta
        prepara_dados_conserta(
            diretorio,
            [
                {"ano": "2016", "titulo_eleitoral": "001234", "cpf": cpfs[0]},
                {"ano": "2020", "titulo_eleitoral": "1234", "cpf": cpfs[1]},
                {"titulo_eleitoral": "000001234", "cpf": ""},
            ],
            [],
        )
        executa_conserta(diretorio, banco)
        with gzip.open(
            diretorio / "data/output/candidatura_final.csv.gz", "rt", encoding="utf-8", newline=""
        ) as entrada:
            resultado = list(csv.DictReader(entrada))
        assert len(resultado) == 3
        por_sequencial = {registro["numero_sequencial"]: registro for registro in resultado}
        assert por_sequencial["1"]["titulo_eleitoral"] == "001234"
        assert por_sequencial["2"]["titulo_eleitoral"] == "1234"
        assert por_sequencial["3"]["titulo_eleitoral"] == "000001234"
        assert por_sequencial["1"]["cpf"] == cpfs[0]
        assert por_sequencial["2"]["cpf"] == cpfs[1]
        if cpfs[0] == cpfs[1]:
            assert por_sequencial["3"]["cpf"] == cpfs[0]
            assert consulta_conserta(banco, "SELECT COUNT(*) FROM titulo_cpf;") == "1"
        else:
            assert por_sequencial["3"]["cpf"] == por_sequencial["3"]["pessoa_uuid"] == ""
            assert consulta_conserta(banco, "SELECT COUNT(*) FROM titulo_cpf;") == "0"

    @pytest.mark.parametrize("titulo", ["", "#NE#"])
    def test_titulo_sem_chave_nao_cruza(self, ambiente_conserta, titulo):
        diretorio, banco = ambiente_conserta
        prepara_dados_conserta(
            diretorio,
            [{"titulo_eleitoral": titulo, "cpf": "11111111111"}, {"titulo_eleitoral": titulo, "cpf": ""}],
            [{"titulo_eleitor": titulo, "cpf": "22222222222"}],
        )
        executa_conserta(diretorio, banco)
        assert consulta_conserta(banco, "SELECT COUNT(*) FROM titulo_cpf;") == "0"
        assert consulta_conserta(banco, "SELECT COUNT(*) FROM candidatura_final;") == "2"
        assert consulta_conserta(banco, "SELECT cpf FROM candidatura_final WHERE numero_sequencial = '2';") == ""

    def test_conflito_entre_filiacao_e_historico_nao_preenche_cpf(self, ambiente_conserta):
        diretorio, banco = ambiente_conserta
        prepara_dados_conserta(
            diretorio,
            [
                {"ano": "2020", "titulo_eleitoral": "1234", "cpf": "22222222222"},
                {"titulo_eleitoral": "0001234", "cpf": ""},
            ],
            [{"titulo_eleitor": "001234", "cpf": "11111111111"}],
        )
        executa_conserta(diretorio, banco)
        assert consulta_conserta(banco, "SELECT COUNT(*) FROM titulo_cpf;") == "0"
        assert consulta_conserta(banco, "SELECT COUNT(*) FROM candidatura_final;") == "2"
        assert consulta_conserta(banco, "SELECT cpf FROM candidatura_final WHERE numero_sequencial = '2';") == ""

    def test_filiacao_usa_chave_numerica_unica(self, ambiente_conserta):
        diretorio, banco = ambiente_conserta
        executa_conserta(diretorio, banco)
        assert consulta_conserta(banco, "SELECT cpf FROM candidatura_final;") == "11111111111"
        with pytest.raises(subprocess.CalledProcessError):
            consulta_conserta(banco, "INSERT INTO titulo_cpf SELECT * FROM titulo_cpf;")

    def _cria_tabelas_anteriores(self, diretorio, banco):
        for tabela in ("filiacao_orig", "candidatura_orig", "titulo_cpf", "candidatura_final"):
            consulta_conserta(banco, f"CREATE TABLE {tabela} AS SELECT 'anterior'::text AS marcador;")
        (diretorio / "data/output/candidatura_final.csv.gz").write_bytes("saída anterior".encode("utf-8"))

    def _verifica_saida_anterior(self, diretorio, banco, tabelas):
        for tabela in tabelas:
            assert consulta_conserta(banco, f"SELECT marcador FROM {tabela};") == "anterior"
        assert (diretorio / "data/output/candidatura_final.csv.gz").read_bytes() == "saída anterior".encode("utf-8")

    def test_erro_na_instalacao_sql_interrompe_e_reverte_funcoes(self, ambiente_conserta):
        diretorio, banco = ambiente_conserta
        self._cria_tabelas_anteriores(diretorio, banco)
        arquivo = diretorio / "sql/urlid.sql"
        arquivo.write_text(arquivo.read_text(encoding="utf-8") + "\nSELECT 1 / 0;\n", encoding="utf-8")
        with pytest.raises(subprocess.CalledProcessError):
            executa_conserta(diretorio, banco)
        self._verifica_saida_anterior(
            diretorio, banco, ("filiacao_orig", "candidatura_orig", "titulo_cpf", "candidatura_final")
        )
        assert consulta_conserta(banco, "SELECT to_regprocedure('person_uuid(text,text)') IS NULL;") == "t"
        assert (
            consulta_conserta(banco, "SELECT COUNT(*) FROM pg_extension WHERE extname IN ('unaccent', 'uuid-ossp');")
            == "0"
        )

    def test_erro_no_mapa_preserva_mapa_e_saida_anteriores(self, ambiente_conserta):
        diretorio, banco = ambiente_conserta
        self._cria_tabelas_anteriores(diretorio, banco)
        prepara_dados_conserta(
            diretorio,
            [{"titulo_eleitoral": "9223372036854775808", "cpf": ""}],
            [{"titulo_eleitor": "9223372036854775808", "cpf": "11111111111"}],
        )
        with pytest.raises(subprocess.CalledProcessError):
            executa_conserta(diretorio, banco)
        self._verifica_saida_anterior(diretorio, banco, ("titulo_cpf", "candidatura_final"))

    def test_erro_na_tabela_final_reverte_remocao_e_nao_exporta(self, ambiente_conserta):
        diretorio, banco = ambiente_conserta
        self._cria_tabelas_anteriores(diretorio, banco)
        arquivo = diretorio / "sql/urlid.sql"
        arquivo.write_text(
            arquivo.read_text(encoding="utf-8")
            + """
CREATE OR REPLACE FUNCTION person_uuid(cpf TEXT, nome TEXT) RETURNS UUID AS $$
BEGIN
  RAISE EXCEPTION 'Falha sintética na geração do UUID';
END; $$ LANGUAGE plpgsql;
""",
            encoding="utf-8",
        )
        with pytest.raises(subprocess.CalledProcessError):
            executa_conserta(diretorio, banco)
        self._verifica_saida_anterior(diretorio, banco, ("candidatura_final",))
        assert consulta_conserta(banco, "SELECT cpf FROM titulo_cpf;") == "11111111111"

    @pytest.mark.parametrize("origem,tabela", [("filiacao", "filiacao_orig"), ("candidatura", "candidatura_orig")])
    def test_erro_de_importacao_preserva_tabela_anterior(self, ambiente_conserta, origem, tabela):
        diretorio, banco = ambiente_conserta
        self._cria_tabelas_anteriores(diretorio, banco)
        if origem == "filiacao":
            (diretorio / "data/output/filiacao_partidaria.csv.gz").write_bytes("gzip inválido".encode("utf-8"))
        else:
            prepara_dados_conserta(
                diretorio,
                [{"ano": "inválido", "titulo_eleitoral": "1234", "cpf": ""}],
                [{"titulo_eleitor": "1234", "cpf": "11111111111"}],
            )
        with pytest.raises(subprocess.CalledProcessError):
            executa_conserta(diretorio, banco)
        self._verifica_saida_anterior(diretorio, banco, (tabela, "titulo_cpf", "candidatura_final"))

    @pytest.mark.parametrize("tabela", ["filiacao_orig", "candidatura_orig"])
    def test_erro_na_substituicao_da_importacao_preserva_tabela_e_dependencia(self, ambiente_conserta, tabela):
        diretorio, banco = ambiente_conserta
        self._cria_tabelas_anteriores(diretorio, banco)
        consulta_conserta(banco, f"CREATE VIEW referencia_anterior AS SELECT marcador FROM {tabela};")
        with pytest.raises(subprocess.CalledProcessError):
            executa_conserta(diretorio, banco)
        self._verifica_saida_anterior(
            diretorio, banco, (tabela, "referencia_anterior", "titulo_cpf", "candidatura_final")
        )

    def test_erro_de_renomeacao_reverte_remocao_da_tabela_importada(self, ambiente_conserta):
        diretorio, banco = ambiente_conserta
        self._cria_tabelas_anteriores(diretorio, banco)
        consulta_conserta(
            banco,
            """
CREATE FUNCTION impede_alteracao() RETURNS event_trigger AS $$
BEGIN
  RAISE EXCEPTION 'Falha sintética na alteração da tabela';
END; $$ LANGUAGE plpgsql;
CREATE EVENT TRIGGER impede_alteracao ON ddl_command_start
  WHEN TAG IN ('ALTER TABLE') EXECUTE FUNCTION impede_alteracao();
""",
        )
        with pytest.raises(subprocess.CalledProcessError):
            executa_conserta(diretorio, banco)
        self._verifica_saida_anterior(
            diretorio, banco, ("filiacao_orig", "candidatura_orig", "titulo_cpf", "candidatura_final")
        )

    def test_execucao_bem_sucedida_substitui_tabelas_anteriores(self, ambiente_conserta):
        diretorio, banco = ambiente_conserta
        self._cria_tabelas_anteriores(diretorio, banco)
        executa_conserta(diretorio, banco)
        assert consulta_conserta(banco, "SELECT cpf FROM filiacao_orig;") == "11111111111"
        assert consulta_conserta(banco, "SELECT titulo_eleitoral FROM candidatura_orig;") == "001234"
        assert consulta_conserta(banco, "SELECT cpf FROM titulo_cpf;") == "11111111111"
        assert consulta_conserta(banco, "SELECT cpf FROM candidatura_final;") == "11111111111"
        with gzip.open(
            diretorio / "data/output/candidatura_final.csv.gz", "rt", encoding="utf-8", newline=""
        ) as entrada:
            resultado = list(csv.DictReader(entrada))
        assert len(resultado) == 1
        assert resultado[0]["cpf"] == "11111111111"
