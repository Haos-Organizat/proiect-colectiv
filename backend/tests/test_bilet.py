import re

from backend.domain.bilet import genereaza_cod_bilet

FORMAT_COD = re.compile(r"UC-[2-9A-HJ-NP-Z]{4}-[2-9A-HJ-NP-Z]{4}-[2-9A-HJ-NP-Z]{4}")


def test_cod_bilet_are_formatul_corect_fara_caractere_ambigue() -> None:
    for _ in range(500):
        assert FORMAT_COD.fullmatch(genereaza_cod_bilet())


def test_coduri_bilet_sunt_aleatoare_si_distincte() -> None:
    coduri = {genereaza_cod_bilet() for _ in range(2000)}
    assert len(coduri) == 2000
