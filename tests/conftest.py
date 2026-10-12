import os
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.fixture(scope="session")
def postgres_local(tmp_path_factory):
    """Inicia um PostgreSQL de teste, sem rede TCP nem acesso a bancos externos."""
    pytest.importorskip("psycopg2", reason="Instale as dependências de desenvolvimento para ativar PostgreSQL no rows.")
    executavel = shutil.which("initdb")
    if executavel:
        binarios = Path(executavel).parent
    else:
        instalacoes = sorted(Path("/usr/lib/postgresql").glob("*/bin/initdb"), reverse=True)
        if not instalacoes:
            pytest.skip("Testes SQL exigem PostgreSQL local; instale postgresql e postgresql-contrib.")
        binarios = instalacoes[0].parent
    if os.geteuid() == 0:
        pytest.skip("O PostgreSQL de teste precisa ser iniciado por um usuário sem privilégios de root.")
    diretorio = tmp_path_factory.mktemp("postgres")
    dados = diretorio / "dados"
    sockets = diretorio / "sockets"
    sockets.mkdir()
    subprocess.run(
        [
            str(binarios / "initdb"),
            "-D",
            str(dados),
            "--username=postgres",
            "--auth=trust",
            "--no-locale",
            "--encoding=UTF8",
        ],
        capture_output=True,
        check=True,
        timeout=10,
    )
    opcoes = shlex.join(["-F", "-k", str(sockets), "-h", "", "-c", "jit=off"])
    subprocess.run(
        [
            str(binarios / "pg_ctl"),
            "-D",
            str(dados),
            "-l",
            str(diretorio / "postgres.log"),
            "-o",
            opcoes,
            "-w",
            "-t",
            "5",
            "start",
        ],
        capture_output=True,
        check=True,
        timeout=10,
    )
    try:
        yield binarios, sockets
    finally:
        subprocess.run(
            [str(binarios / "pg_ctl"), "-D", str(dados), "-m", "immediate", "-w", "-t", "5", "stop"],
            capture_output=True,
            check=True,
            timeout=10,
        )
