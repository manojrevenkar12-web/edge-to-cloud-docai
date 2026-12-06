from docai.docs.generate import registry
from docai.extract.rules import correct, extract, parse_amount, parse_date, validate
from tests.conftest import digital_pool


def test_dates_and_amounts_in_three_languages():
    assert parse_date("12 mars 2026") == "2026-03-12"
    assert parse_date("3. März 2026") == "2026-03-03"
    assert parse_date("Dated: 07/11/2026") == "2026-11-07"
    assert parse_amount("1 234,56 €") == 123456
    assert parse_amount("EUR 1,234.56") == 123456
    assert parse_amount("1.234,56 EUR") == 123456


def test_rules_read_known_forms_exactly(W):
    pool = digital_pool(W, n=90)
    assert all(all(correct(d["rules"], d["truth"], d["type"]).values()) for d in pool)


def test_new_forms_give_missing_values_not_guesses(W):
    pool = [d for d in digital_pool(W, n=90, unseen=1.0)]
    for d in pool:
        assert d["rules"]["date"] is None                 # unknown label: no date rather than the wrong date
        assert d["rules"]["reference"] == d["truth"]["reference"]   # found by its format


def test_validators_catch_net_for_total_and_bad_prefix():
    reg = registry()
    v = extract("Facture\nMontant HT : 100,00 €\nTVA : 17,00 €\nMontant : 117,00 €", reg)
    v.pop("_src")
    assert v["amount"] == 11700 and v["net"] == 10000
    bad = dict(v, amount=10000, reference="PRC-2026-00001-8", date="2026-01-02", organisation=reg[0])
    assert validate(bad, "invoice", reg).status["amount"] == "fail"
    assert validate(dict(bad, reference="XXX-2026-00001-8"), "invoice", reg).status["reference"] == "fail"
