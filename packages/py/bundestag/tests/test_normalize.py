import pytest

from bundestag.normalize import name_variants, normalize_name


def test_lowercases_and_strips_titles() -> None:
    assert normalize_name("Dr. Anna Müller") == "anna muller"


def test_folds_umlauts() -> None:
    assert normalize_name("Jürgen Gröbmeier") == "jurgen grobmeier"
    assert normalize_name("Ünal Özdemir") == "unal ozdemir"


def test_keeps_name_order() -> None:
    assert normalize_name("Müller, Anna") == "muller anna"


def test_adel_prefix_variant() -> None:
    assert name_variants("Dr. Karl-Theodor zu Guttenberg") == ["karl theodor zu guttenberg", "karl theodor guttenberg"]


def test_hyphen_becomes_space() -> None:
    assert normalize_name("Anna Müller-Lutz") == "anna muller lutz"


def test_empty_raises() -> None:
    with pytest.raises(ValueError):
        normalize_name("   ")
