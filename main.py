import os

from nerdant import create_app


def run_options(env):
    """Server settings from environment variables.

    HTTPS is off by default (phones need it for live camera and GPS). Either set
    NERDANT_SSL_CERT and NERDANT_SSL_KEY together, or NERDANT_SSL_ADHOC=1 for a
    temporary self-signed certificate (needs `pip install cryptography`).
    """
    options = {
        "host": env.get("NERDANT_HOST", "127.0.0.1"),
        "port": int(env.get("NERDANT_PORT", "5000")),
        "debug": env.get("NERDANT_DEBUG") == "1",
    }
    cert, key = env.get("NERDANT_SSL_CERT"), env.get("NERDANT_SSL_KEY")
    if bool(cert) != bool(key):
        raise ValueError("Set both NERDANT_SSL_CERT and NERDANT_SSL_KEY, or neither.")
    adhoc = env.get("NERDANT_SSL_ADHOC") == "1"
    if adhoc and cert:
        raise ValueError("Use NERDANT_SSL_ADHOC=1 or a certificate and key, not both.")
    if adhoc:
        options["ssl_context"] = "adhoc"
    elif cert:
        options["ssl_context"] = (cert, key)
    return options


if __name__ == "__main__":
    create_app().run(**run_options(os.environ))
