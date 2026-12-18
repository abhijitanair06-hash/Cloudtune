from datetime import datetime, timezone

from scripts.sweep_orphaned_storage import (
    find_orphaned_paths,
    is_cloudtune_managed_object,
    parse_timestamp,
)


def test_managed_object_names_require_uuid_and_supported_extension():
    assert is_cloudtune_managed_object("d9428888-122b-4a38-9f4d-4f1b0d4f1f21.mp3")
    assert is_cloudtune_managed_object("D9428888-122B-4A38-9F4D-4F1B0D4F1F21.JPG")
    assert not is_cloudtune_managed_object("../d9428888-122b-4a38-9f4d-4f1b0d4f1f21.mp3")
    assert not is_cloudtune_managed_object("not-a-uuid.mp3")
    assert not is_cloudtune_managed_object("d9428888-122b-4a38-9f4d-4f1b0d4f1f21.exe")


def test_parse_timestamp_normalizes_offsets_and_naive_values_to_utc():
    assert parse_timestamp("2026-12-18T12:00:00Z") == datetime(
        2026, 12, 18, 12, 0, tzinfo=timezone.utc
    )
    assert parse_timestamp("2026-12-18T17:30:00+05:30") == datetime(
        2026, 12, 18, 12, 0, tzinfo=timezone.utc
    )
    assert parse_timestamp("2026-12-18T12:00:00") == datetime(
        2026, 12, 18, 12, 0, tzinfo=timezone.utc
    )
    assert parse_timestamp("not-a-date") is None
    assert parse_timestamp(None) is None


def test_only_old_unreferenced_managed_objects_are_eligible():
    cutoff = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
    referenced = {"d9428888-122b-4a38-9f4d-4f1b0d4f1f21.mp3"}
    objects = [
        {
            "name": "d9428888-122b-4a38-9f4d-4f1b0d4f1f21.mp3",
            "created_at": "2026-12-17T00:00:00Z",
        },
        {
            "name": "e9428888-122b-4a38-9f4d-4f1b0d4f1f22.jpg",
            "metadata": {"created_at": "2026-12-17T00:00:00Z"},
        },
        {
            "name": "f9428888-122b-4a38-9f4d-4f1b0d4f1f23.webp",
            "created_at": "2026-12-18T11:59:00Z",
        },
        {"name": "a9428888-122b-4a38-9f4d-4f1b0d4f1f24.png"},
        {"name": "profile-avatar.png", "created_at": "2026-12-17T00:00:00Z"},
    ]

    orphan_paths, unknown_age = find_orphaned_paths(objects, referenced, cutoff)

    assert orphan_paths == ["e9428888-122b-4a38-9f4d-4f1b0d4f1f22.jpg"]
    assert unknown_age == 1
