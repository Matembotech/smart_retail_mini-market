"""Alembic migration environment connected to application settings and Base metadata."""

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.db.base import Base

# Import module models so Alembic autogenerate sees all registered tables.
from app.modules.audit import models as _audit_models  # noqa: F401
from app.modules.catalogue import models as _catalogue_models  # noqa: F401
from app.modules.finance import models as _finance_models  # noqa: F401
from app.modules.identity import models as _identity_models  # noqa: F401
from app.modules.inventory import models as _inventory_models  # noqa: F401
from app.modules.notifications import models as _notifications_models  # noqa: F401
from app.modules.payments import models as _payments_models  # noqa: F401
from app.modules.pos import models as _pos_models  # noqa: F401
from app.modules.purchasing import models as _purchasing_models  # noqa: F401
from app.modules.reporting import models as _reporting_models  # noqa: F401
from app.modules.sync import models as _sync_models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Always pull the authoritative database URL from app settings / environment.
# Escape '%' for configparser interpolation safety when passwords are URL-encoded.
config.set_main_option("sqlalchemy.url", get_settings().database_url.replace("%", "%%"))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode (emit SQL without a DB connection)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        compare_server_default=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode with a live PostgreSQL connection."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        connect_args={"options": "-c timezone=utc"},
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
            compare_server_default=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
