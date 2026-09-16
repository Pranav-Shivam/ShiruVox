from app.auth.helper import generate_id, hash_password, safe_sort_column, verify_password


def test_generate_id_is_32_hex_chars():
    id_value = generate_id()

    assert len(id_value) == 32
    assert all(c in "0123456789abcdef" for c in id_value)


def test_generate_id_is_unique():
    assert generate_id() != generate_id()


def test_safe_sort_column_allows_whitelisted():
    assert safe_sort_column("email") == "EMAIL"


def test_safe_sort_column_rejects_unknown():
    assert safe_sort_column("password_hash; DROP TABLE users;") == "CREATED_AT"


def test_hash_and_verify_password_round_trip():
    hashed = hash_password("correct horse battery staple")

    assert verify_password("correct horse battery staple", hashed) is True
    assert verify_password("wrong password", hashed) is False


def test_hash_password_never_stores_plaintext():
    hashed = hash_password("my-password")

    assert "my-password" not in hashed
