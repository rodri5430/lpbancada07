"""Configuração Django do observatório (M2).

Segredos e parâmetros de execução vêm do ambiente (R13): nada de credenciais no
código. Ver `.env.example` na raiz de `src/web`.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env", override=False)


def _bool(nome: str, omissao: str = "false") -> bool:
    return os.getenv(nome, omissao).strip().lower() in {"1", "true", "yes", "sim"}


SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
DEBUG = _bool("DJANGO_DEBUG")
if not SECRET_KEY:
    if DEBUG:
        # Só para desenvolvimento local; nunca usar em demonstração/produção.
        SECRET_KEY = "dev-apenas-local-nao-usar-em-producao"
    else:
        raise RuntimeError("DJANGO_SECRET_KEY não definida (ver .env.example)")

ALLOWED_HOSTS = [h.strip() for h in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework.authtoken",
    "observacoes",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Base de dados (DB_ENGINE): "mariadb" (ou "mysql") = base do ambiente-base;
# "sqlite" (omissão) = desenvolvimento local e testes. As tabelas são criadas
# por `python manage.py migrate`; create_database.sql serve só para criar a BD.
_motor = os.getenv("DB_ENGINE", "sqlite").strip().lower()
if _motor in {"mariadb", "mysql"}:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": os.getenv("DB_NAME", "bancada7LP"),
            "USER": os.getenv("DB_USER", ""),
            "PASSWORD": os.getenv("DB_PASSWORD", ""),
            "HOST": os.getenv("DB_HOST") or "localhost",
            "PORT": os.getenv("DB_PORT") or "3306",
            "OPTIONS": {"charset": "utf8mb4"},
        }
    }
elif _motor == "sqlite":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": os.getenv("SQLITE_PATH") or str(BASE_DIR / "db.sqlite3"),
        }
    }
else:
    raise RuntimeError(f"DB_ENGINE desconhecido: {_motor!r} (usar sqlite ou mariadb)")

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "pt-pt"
# Convenção temporal comum (secção 4.3): tudo guardado em UTC.
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.TokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    # Por omissão, só utilizadores autenticados consultam (documentado em README_M2.md).
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.LimitOffsetPagination",
    "PAGE_SIZE": 100,
}

# Regras do domínio configuráveis (R08).
OBSERVATORIO = {
    # Uma última observação é "desatualizada" se for mais antiga do que isto.
    "LIMITE_DESATUALIZACAO_MIN": int(os.getenv("LIMITE_DESATUALIZACAO_MIN", "30")),
    # Janelas de agregação admitidas (minutos).
    "JANELAS_MIN": [5, 15, 60, 1440],
}
