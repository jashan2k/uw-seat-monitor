import pytest

from uw_seat_monitor import notify as notify_module
from uw_seat_monitor.notify import NotificationError, make_notifier


def test_phone_failure_still_alerts_the_mac_without_raising(monkeypatch):
    sent = []
    monkeypatch.setattr(notify_module, "notify_mac", lambda title, message: sent.append(title))

    def phone_down(topic, title, message):
        raise NotificationError("ntfy unreachable")

    monkeypatch.setattr(notify_module, "notify_phone", phone_down)

    make_notifier("uw-seat-abcdefgh12345678")("Seat open: ECE 752", "Enrol now.")

    assert sent == ["Seat open: ECE 752"]


def test_raises_only_when_every_channel_fails(monkeypatch):
    def down(*args):
        raise NotificationError("down")

    monkeypatch.setattr(notify_module, "notify_mac", down)
    monkeypatch.setattr(notify_module, "notify_phone", down)

    with pytest.raises(NotificationError):
        make_notifier("uw-seat-abcdefgh12345678")("title", "message")


def test_without_mac_channel_only_the_phone_is_used(monkeypatch):
    sent = []
    monkeypatch.setattr(notify_module, "notify_mac", lambda *args: sent.append("mac"))
    monkeypatch.setattr(notify_module, "notify_phone", lambda *args: sent.append("phone"))

    make_notifier("uw-seat-abcdefgh12345678", mac=False)("title", "message")

    assert sent == ["phone"]


def test_rejects_a_short_or_unsafe_topic():
    with pytest.raises(ValueError):
        make_notifier("abc/../x")
