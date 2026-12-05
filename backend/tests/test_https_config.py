from pathlib import Path

from app.core.config import Settings


ROOT_DIR = Path(__file__).resolve().parents[2]


def test_allowed_origins_defaults_to_wildcard():
    cfg = Settings(APP_DOMAIN="", ALLOWED_ORIGINS="*")
    assert cfg.get_allowed_origins() == ["*"]


def test_allowed_origins_uses_app_domain_when_set():
    cfg = Settings(APP_DOMAIN="vertical-erp.duckdns.org", ALLOWED_ORIGINS="*")
    assert cfg.get_allowed_origins() == ["https://vertical-erp.duckdns.org"]


def test_allowed_origins_ignores_port_only_app_domain():
    cfg = Settings(APP_DOMAIN=":80", ALLOWED_ORIGINS="*")
    assert cfg.get_allowed_origins() == ["*"]


def test_allowed_origins_parses_explicit_csv():
    cfg = Settings(
        APP_DOMAIN="vertical-erp.duckdns.org",
        ALLOWED_ORIGINS="https://a.duckdns.org, https://b.com ",
    )
    assert cfg.get_allowed_origins() == [
        "https://a.duckdns.org",
        "https://b.com",
    ]


def test_caddyfile_https_and_security_headers_contract():
    caddyfile = (ROOT_DIR / "Caddyfile").read_text(encoding="utf-8")

    assert "{$APP_DOMAIN::80}" in caddyfile
    assert "reverse_proxy backend:8080" in caddyfile
    assert "X-Forwarded-Proto {scheme}" in caddyfile
    assert "encode zstd gzip" in caddyfile

    for expected_header in (
        "Strict-Transport-Security",
        "X-Content-Type-Options",
        "X-Frame-Options",
        "Referrer-Policy",
        "Permissions-Policy",
        "-Server",
    ):
        assert expected_header in caddyfile


def test_docker_compose_prod_https_contract():
    compose = (ROOT_DIR / "docker-compose.prod.yml").read_text(encoding="utf-8")

    assert not compose.lstrip().startswith("version:")
    assert '"80:80"' in compose
    assert '"443:443"' in compose
    assert "APP_DOMAIN=${APP_DOMAIN:-:80}" in compose
    assert "caddy_data:/data" in compose
    assert "APP_DOMAIN=${APP_DOMAIN:-}" in compose
    assert "ALLOWED_ORIGINS=${ALLOWED_ORIGINS:-*}" in compose


def test_backend_dockerfile_enables_proxy_headers():
    dockerfile = (ROOT_DIR / "backend" / "Dockerfile").read_text(encoding="utf-8")

    assert "--proxy-headers" in dockerfile
    assert "--forwarded-allow-ips" in dockerfile
