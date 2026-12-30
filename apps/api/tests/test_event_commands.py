"""Contract between HTTP validation and domain commands."""

from dataclasses import FrozenInstanceError
from datetime import date
from unittest.mock import create_autospec
from uuid import uuid4

import pytest
from pydantic import ValidationError

from domain.entities import events as commands
from domain.errors import DomainError
from domain.interfaces.events import SettingsEditor
from domain.services import events
from presentation.schemas import event_commands as http


def test_catalog_command_is_an_immutable_snapshot_of_the_selection():
    key = uuid4()
    request = http.Fill.model_validate(
        {"expected_version": 1, "builtin_ids": [str(key)], "expected_approval": False}
    )
    command = request.to_domain()
    request.builtin_ids.clear()
    assert command.builtin_ids == (key,)
    assert command.expected_approval is False
    with pytest.raises(FrozenInstanceError):
        command.expected_version = 2


def test_settings_are_translated_without_http_objects():
    command = http.Edit.model_validate(
        {
            "expected_version": 3,
            "writers": {"writer_mode": "all"},
            "ends_on": "2027-01-03",
        }
    ).to_domain()
    assert command == commands.Edit(
        expected_version=3, writer_mode="all", ends_on=date(2027, 1, 3)
    )
    assert command.voice_id is command.audio_mode is commands.Omitted.VALUE


@pytest.mark.parametrize("name", ["voice_id", "audio_mode"])
def test_clear_setting_cannot_bypass_version_or_validation(name):
    repo = create_autospec(SettingsEditor, instance=True, spec_set=True)
    event = commands.EventState(
        uuid4(), uuid4(), 2, None, "draft", "required", "lora", "all"
    )
    repo.lock.return_value = event
    for version, error in ((1, "version_conflict"), (2, "invalid_value")):
        data = http.Edit.model_validate({"expected_version": version, name: None})
        with pytest.raises(DomainError, match=error):
            events.edit(repo, event.id, uuid4(), data.to_domain())
    repo.save_settings.assert_not_called()
    repo.advance.assert_not_called()


@pytest.mark.parametrize("value", [None, "2027-1-2", "2027-01-02T00:00:00Z", 123])
def test_date_is_omittable_but_cannot_be_cleared_or_sent_as_an_instant(value):
    with pytest.raises(ValidationError):
        http.Edit.model_validate({"expected_version": 1, "ends_on": value})


def test_text_keeps_exactly_the_normalization_of_the_public_contract():
    request = http.Write(display_text=" \u2000\x1cДоброта\x1f\u2000 ")
    assert request.display_text == request.to_domain().display_text == "\x1cДоброта\x1f"


@pytest.mark.parametrize(
    "construct",
    [
        lambda: commands.Action(expected_version=True),
        lambda: commands.Action(expected_version=2**63),
        lambda: commands.Collect(expected_version=1, confirm="false"),
        lambda: commands.Collect(expected_version=1, draft=1),
        lambda: commands.Fill(expected_version=1, builtin_ids=()),
        lambda: commands.Fill(expected_version=1, builtin_ids=("bad",)),
        lambda: commands.SetWriters(expected_version=1, writer_mode="other"),
        lambda: commands.Edit(expected_version=1, voice_id="bad/name"),
        lambda: commands.Edit(expected_version=1, ends_on="2027-01-01"),
        lambda: commands.Edit(expected_version=1, audio_mode="off"),
        lambda: commands.Write(display_text=" "),
        lambda: commands.Write(display_text="x\x00y"),
        lambda: commands.Write(display_text="я" * 401),
        lambda: commands.Write(display_text="Да", expected_approval=0),
        lambda: commands.Revise(display_text="Да", content_version=0),
        lambda: commands.Revise(
            display_text="Да", content_version=1, expected_audio_mode="off"
        ),
    ],
)
def test_invalid_commands_are_rejected_without_http(construct):
    with pytest.raises(ValueError):
        construct()
