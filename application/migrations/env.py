from alembic import context
from store import configure, metadata

if context.is_offline_mode():
    context.configure(url=configure().url.render_as_string(hide_password=False), target_metadata=metadata,
                      literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = configure()
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()

