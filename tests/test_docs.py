import random

from docai.docs.generate import check_digit, draw_doc, fmt_amount, make_reference, registry


def test_check_digit_catches_single_digit_slips():
    ref = make_reference("PRC", 2026, 4512)
    body = ref.split("-")[1] + ref.split("-")[2]
    good = int(ref[-1])
    assert check_digit(body) == good
    for i in range(len(body)):
        for d in "0123456789":
            if d != body[i]:
                assert check_digit(body[:i] + d + body[i + 1:]) != good


def test_amount_formats_per_language():
    assert fmt_amount("en", 123456789) == "EUR 1,234,567.89"
    assert fmt_amount("fr", 123456789) == "1 234 567,89 €"
    assert fmt_amount("de", 123456789) == "1.234.567,89 EUR"


def test_generation_is_deterministic(W):
    a = draw_doc(random.Random(5), "x", W["clients"][0], W, registry(), 0.0)
    b = draw_doc(random.Random(5), "x", W["clients"][0], W, registry(), 0.0)
    assert a.lines == b.lines and a.truth == b.truth
