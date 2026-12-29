"""CLI for the packaged catalog."""

from data.database.runtime import engine
from data.repositories.catalog import import_catalog

if __name__ == "__main__":
    with engine.begin() as conn:
        count = import_catalog(conn)
    print(f"Imported {count} fortunes.")
