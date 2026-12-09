import hmac

MAX_FAILED_ATTEMPTS = 5
MIN_PASSWORD_LENGTH = 12

_PLACEHOLDERS = {"your-long-password", "your-password", "changeme"}


def resolve_admin_password(env_value, secret_value):
    # Environment first, then Streamlit secrets. Blank values and the example
    # placeholders count as "not set".
    for value in (env_value, secret_value):
        if value is None:
            continue

        text = str(value)

        if not text.strip():
            continue

        if text.strip().lower() in _PLACEHOLDERS:
            continue

        return text

    return None


def is_acceptable_password(password):
    return len(str(password)) >= MIN_PASSWORD_LENGTH


def password_matches(entered, expected):
    # Constant-time comparison. Never matches when no password is set.
    if not expected or entered is None:
        return False

    return hmac.compare_digest(
        str(entered).encode("utf-8"),
        str(expected).encode("utf-8")
    )


def is_locked_out(failed_attempts):
    return failed_attempts >= MAX_FAILED_ATTEMPTS
