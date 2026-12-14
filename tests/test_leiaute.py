"""Leiaute 1.02 (NT 009): esquemas por versão, montagem, transporte e documentos alfanuméricos.

As regras citadas (R-…, L…) estão em docs/leiaute-102/plano.md.
"""

import pytest

from easy_nfse import dominios, dps


@pytest.mark.parametrize("versao", ["1.01", "1.02"])
@pytest.mark.parametrize("nome", ["DPS", "NFSe", "pedRegEvento", "evento"])
def test_esquemas_das_duas_versoes_compilam(versao, nome):  # L6
    assert dps._schema(versao, nome) is not None


def test_enums_da_tela_vem_do_leiaute_102():  # R-DPS-4: mdPrestacao 5 só existe no 1.02
    assert "5" in dominios._enum_xsd("TSModoPrestacao", "1.02")
    assert "5" not in dominios._enum_xsd("TSModoPrestacao", "1.01")
    assert "5" in dominios.opcoes("TSModoPrestacao")
