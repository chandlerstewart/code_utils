from authkit import AuthKit

auth = AuthKit(secret_key="f01741bca7f5d1bf6420ad48dc85397fdddff125d502f787992c0f4b52de2c79")


def test_hash_password_is_not_plain():
    hashed = auth.hash_password("mypassword")
    assert hashed != "mypassword"


def test_hash_password_is_string():
    assert isinstance(auth.hash_password("mypassword"), str)


def test_verify_password_correct():
    hashed = auth.hash_password("correct-password")
    assert auth.verify_password("correct-password", hashed) is True


def test_verify_password_wrong():
    hashed = auth.hash_password("correct-password")
    assert auth.verify_password("wrong-password", hashed) is False


def test_hash_is_unique_per_call():
    h1 = auth.hash_password("same")
    h2 = auth.hash_password("same")
    assert h1 != h2


def test_verify_works_across_unique_hashes():
    h1 = auth.hash_password("same")
    h2 = auth.hash_password("same")
    assert auth.verify_password("same", h1) is True
    assert auth.verify_password("same", h2) is True


def test_empty_password_hashable():
    hashed = auth.hash_password("")
    assert auth.verify_password("", hashed) is True


def test_wrong_password_never_matches():
    hashed = auth.hash_password("secret")
    assert auth.verify_password("Secret", hashed) is False  # case sensitive
    assert auth.verify_password("secret ", hashed) is False  # trailing space
