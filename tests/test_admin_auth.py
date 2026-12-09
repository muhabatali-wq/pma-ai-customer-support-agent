import pytest

import admin_auth as auth


def test_environment_password_wins():
    assert auth.resolve_admin_password("from-env-value", "from-secrets") == "from-env-value"


def test_secret_is_used_when_environment_is_missing_or_blank():
    assert auth.resolve_admin_password(None, "from-secrets") == "from-secrets"
    assert auth.resolve_admin_password("", "from-secrets") == "from-secrets"
    assert auth.resolve_admin_password("   ", "from-secrets") == "from-secrets"


@pytest.mark.parametrize("env,secret", [
    (None, None), ("", ""), ("  ", None), (None, " "),
])
def test_no_password_means_none(env, secret):
    assert auth.resolve_admin_password(env, secret) is None


def test_placeholder_password_is_ignored():
    assert auth.resolve_admin_password("YOUR-LONG-PASSWORD", None) is None
    assert auth.resolve_admin_password(
        "your-long-password", "real-secret-value"
    ) == "real-secret-value"


def test_non_string_secret_is_converted():
    assert auth.resolve_admin_password(None, 123456789012) == "123456789012"


def test_matching_password():
    assert auth.password_matches("correct horse", "correct horse")


@pytest.mark.parametrize("entered", [
    "", "wrong", "correct horse ", None, "Correct horse",
])
def test_wrong_password_is_rejected(entered):
    assert not auth.password_matches(entered, "correct horse")


@pytest.mark.parametrize("expected", [None, ""])
def test_nothing_matches_when_no_password_is_configured(expected):
    assert not auth.password_matches("", expected)
    assert not auth.password_matches("anything", expected)


def test_non_ascii_password_works():
    assert auth.password_matches("p\u00e4ssw\u00f6rd", "p\u00e4ssw\u00f6rd")


@pytest.mark.parametrize("password,ok", [
    ("short", False),
    ("a" * 11, False),
    ("a" * 12, True),
    ("a much longer pass phrase", True),
])
def test_password_must_be_long_enough(password, ok):
    assert auth.is_acceptable_password(password) is ok


def test_lockout_after_max_failed_attempts():
    assert not auth.is_locked_out(0)
    assert not auth.is_locked_out(auth.MAX_FAILED_ATTEMPTS - 1)
    assert auth.is_locked_out(auth.MAX_FAILED_ATTEMPTS)
    assert auth.is_locked_out(auth.MAX_FAILED_ATTEMPTS + 3)
