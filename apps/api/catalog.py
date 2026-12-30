"""Initialize the catalog only if the database is empty."""

from data.database.runtime import engine
from data.repositories.catalog import import_catalog

if __name__ == "__main__":
    with engine.begin() as conn:
        count = import_catalog(conn)
    print(f"Active catalog entries: {count}.")
