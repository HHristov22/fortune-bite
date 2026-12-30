"""Check the public limits and response types used by the generated client."""

import pytest
from pydantic import ValidationError

from domain.username import MAX_NAME_LENGTH
from main import app
from presentation.schemas.auth import Signup


@pytest.mark.parametrize("field", ["first_name", "middle_name", "last_name"])
@pytest.mark.parametrize("length", [80, 81, 100, 101])
def test_signup_uses_one_name_limit(field, length):
    fields = dict(
        first_name="Иван",
        middle_name="Иванов",
        last_name="Петров",
        avatar_id=1,
        gender="male",
        email="example@example.test",
    )
    fields[field] = "А" * length
    assert (
        Signup.model_json_schema()["properties"][field]["maxLength"]
        == MAX_NAME_LENGTH
        == 100
    )
    if length <= MAX_NAME_LENGTH:
        assert getattr(Signup(**fields), field) == fields[field]
    else:
        with pytest.raises(ValidationError):
            Signup(**fields)


def test_audio_endpoints_declare_complete_and_partial_binary_responses():
    paths = app.openapi()["paths"]
    for path in (
        "/voices/{v}/sample",
        "/events/{e}/fortunes/{f}/preview",
        "/events/{e}/me/audio",
    ):
        responses = paths["/api/v1" + path]["get"]["responses"]
        for status in ("200", "206"):
            content = responses[status]["content"]
            assert "application/json" not in content
            assert content["audio/mpeg"]["schema"]["format"] == "binary"
        for status in ("206", "416"):
            assert "Content-Range" in responses[status]["headers"]
