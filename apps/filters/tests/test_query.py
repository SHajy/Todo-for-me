import pytest

from apps.filters.query import And, FilterSyntaxError, Not, Or, Term, parse


def kinds(n):
    return n.kind if isinstance(n, Term) else type(n).__name__


@pytest.mark.parametrize("q,kind,val", [
    ("bugün", "today", None), ("TODAY", "today", None), ("BUGUN", "today", None),
    ("yarın", "tomorrow", None), ("YARIN", "tomorrow", None), ("tomorrow", "tomorrow", None),
    ("gecikmiş", "overdue", None), ("gecikmis", "overdue", None), ("overdue", "overdue", None),
    ("tarihsiz", "nodate", None), ("no date", "nodate", None), ("No  Date", "nodate", None),
    ("7 gün", "days", 7), ("7 days", "days", 7), ("30 GÜN", "days", 30), ("1 day", "days", 1),
    ("p1", "priority", 1), ("P4", "priority", 4),
    ("@iş", "label", "iş"), ("#satış", "project", "satış"), ("##ev", "project_tree", "ev"),
    ('#"Ana Proje"', "project", "Ana Proje"), ('##"Ana Proje"', "project_tree", "Ana Proje"),
    ("ara:rapor", "search", "rapor"), ("ara: toplantı notu", "search", "toplantı notu"),
])
def test_terms(q, kind, val):
    t = parse(q)
    assert isinstance(t, Term) and t.kind == kind and t.value == val


def test_precedence_and_over_or():
    n = parse("p1 | p2 & p3")
    assert isinstance(n, Or) and isinstance(n.right, And)


def test_not_binds_tightest():
    n = parse("!p1 & p2")
    assert isinstance(n, And) and isinstance(n.left, Not)


def test_parens_override():
    n = parse("(p1 | p2) & p3")
    assert isinstance(n, And) and isinstance(n.left, Or)


def test_double_negation():
    assert isinstance(parse("!!p1"), Not)


def test_examples():
    n = parse("bugün & p1 & @iş")
    assert isinstance(n, And)
    n = parse("gecikmiş | (7 gün & !@bir_gün)")
    assert isinstance(n, Or) and isinstance(n.right.right, Not)


def test_whitespace_tolerant():
    assert isinstance(parse("  p1   &   p2  "), And)


def test_left_associative():
    n = parse("p1 & p2 & p3")
    assert isinstance(n.left, And) and n.right.value == 3


@pytest.mark.parametrize("q,pos", [
    ("", 0), ("   ", 0), ("p1 &", 4), ("& p1", 0), ("(p1", 3), ("p1)", 2), ("bilinmeyen", 0),
    ("p1 & foo", 5), ("@", 0), ("p5", 0), ("ara:", 0), ("!", 1), ("p1 | | p2", 5),
])
def test_syntax_errors_have_pos(q, pos):
    with pytest.raises(FilterSyntaxError) as e:
        parse(q)
    assert e.value.pos == pos


def test_max_length():
    with pytest.raises(FilterSyntaxError) as e:
        parse("p1 | " * 100)
    assert e.value.pos == 500


def test_depth_limit():
    parse("(" * 20 + "p1" + ")" * 20)
    with pytest.raises(FilterSyntaxError):
        parse("(" * 21 + "p1" + ")" * 21)


def test_negation_depth_limit():
    with pytest.raises(FilterSyntaxError):
        parse("!" * 30 + "p1")


def test_syntax_error_is_validation_error():
    from apps.core.errors import ValidationFailedError
    assert issubclass(FilterSyntaxError, ValidationFailedError)
