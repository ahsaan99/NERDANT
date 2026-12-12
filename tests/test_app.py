import pytest

from main import run_options


def test_health_returns_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_run_options_defaults_are_safe_http():
    assert run_options({}) == {"host": "127.0.0.1", "port": 5000, "debug": False}


def test_run_options_reads_host_port_debug():
    env = {"NERDANT_HOST": "0.0.0.0", "NERDANT_PORT": "8000", "NERDANT_DEBUG": "1"}
    assert run_options(env) == {"host": "0.0.0.0", "port": 8000, "debug": True}


def test_run_options_enables_https_when_cert_and_key_given():
    env = {"NERDANT_SSL_CERT": "certs/c.pem", "NERDANT_SSL_KEY": "certs/k.pem"}
    assert run_options(env)["ssl_context"] == ("certs/c.pem", "certs/k.pem")


def test_run_options_rejects_cert_without_key():
    # Fail loudly so nobody believes they are on HTTPS when they are not.
    with pytest.raises(ValueError):
        run_options({"NERDANT_SSL_CERT": "certs/c.pem"})


def test_run_options_adhoc_https():
    assert run_options({"NERDANT_SSL_ADHOC": "1"})["ssl_context"] == "adhoc"


def test_run_options_rejects_adhoc_together_with_cert_files():
    env = {"NERDANT_SSL_ADHOC": "1", "NERDANT_SSL_CERT": "a.pem", "NERDANT_SSL_KEY": "b.pem"}
    with pytest.raises(ValueError):
        run_options(env)
