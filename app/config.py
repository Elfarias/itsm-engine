import os


class ConfigurationError(RuntimeError):
    pass


def require_settings() -> None:
    if not os.environ.get("DATABASE_URL", "").strip():
        raise ConfigurationError(
            "DATABASE_URL não está configurada. Copie .env.example para .env, "
            "preencha as senhas e inicie o servidor novamente. "
            "Veja docs/02-instalacao.md."
        )
