from alembic import context
from sqlalchemy import create_engine

from data.database.runtime import database_url

with create_engine(database_url(direct=True), hide_parameters=True).connect() as conn:
    context.configure(connection=conn)
    with context.begin_transaction():
        context.run_migrations()
