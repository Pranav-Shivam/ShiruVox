from core.utils.id import generate_id


def test_generate_id_returns_32_char_hex():
    value = generate_id()
    assert len(value) == 32
    int(value, 16)  # raises ValueError if not hex


def test_generate_id_is_unique():
    assert generate_id() != generate_id()
