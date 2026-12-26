from app.core.config import Settings


def test_cors_origins_accept_comma_separated_environment_value(monkeypatch):
    monkeypatch.setenv(
        "APP_CORS_ORIGINS",
        "http://localhost:8080,http://localhost:5173",
    )

    settings = Settings(_env_file=None)

    assert settings.app_cors_origins == [
        "http://localhost:8080",
        "http://localhost:5173",
    ]
