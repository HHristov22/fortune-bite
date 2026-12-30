"""Check named SQL columns at the adapter boundary, before exposing a domain view."""

from collections.abc import Iterable, Mapping
from functools import cache

from pydantic import TypeAdapter, ValidationError
from sqlalchemy.engine import RowMapping

type Columns = RowMapping | Mapping[str, object]


class ProjectionError(RuntimeError):
    """The database result does not match the declared contract."""


def scalar[T](contract: type[T], value: object) -> T:
    """Check a single PostgreSQL value. In particular, bool is not an SQL integer."""
    if type(value) is not contract:
        raise ProjectionError(f"Expected {contract.__name__} scalar")
    return value


def optional_scalar[T](contract: type[T], value: object) -> T | None:
    return scalar(contract, value) if value is not None else None


@cache
def _adapter[T: Mapping[str, object]](contract: type[T]) -> TypeAdapter[T]:
    return TypeAdapter(contract)


def project[T: Mapping[str, object]](contract: type[T], row: Columns) -> T:
    """Strictly validate even nested projections. Never log the input or its values."""
    adapter: TypeAdapter[T] = _adapter(contract)
    try:
        return adapter.validate_python(dict(row), strict=True, extra="forbid")
    except ValidationError as error:
        # Even the location may contain a private value from a dynamic key.
        reason = error.errors(
            include_input=False, include_context=False, include_url=False
        )[0]["type"]
    raise ProjectionError(f"{contract.__name__} projection failed ({reason})")


def project_optional[T: Mapping[str, object]](
    contract: type[T], row: Columns | None
) -> T | None:
    return project(contract, row) if row is not None else None


def project_many[T: Mapping[str, object]](
    contract: type[T], rows: Iterable[Columns]
) -> list[T]:
    return [project(contract, row) for row in rows]


def project_json[T: Mapping[str, object]](contract: type[T], value: str) -> T:
    """Decode PostgreSQL JSON aggregates, including nested UUIDs, without coercing types."""
    adapter: TypeAdapter[T] = _adapter(contract)
    try:
        return adapter.validate_json(value, strict=True, extra="forbid")
    except ValidationError:
        pass
    raise ProjectionError(f"{contract.__name__} JSON projection failed")
