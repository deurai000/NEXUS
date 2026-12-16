import ctypes
import comtypes

from contextlib import contextmanager
from pycaw.pycaw import AudioUtilities


@contextmanager
def audio_endpoint():
    comtypes.CoInitialize()

    try:
        device = AudioUtilities.GetSpeakers()
        yield device.EndpointVolume

    finally:
        comtypes.CoUninitialize()


def get_audio_status():
    with audio_endpoint() as audio:

        return {
            "volume": round(audio.GetMasterVolumeLevelScalar() * 100),
            "muted": bool(audio.GetMute()),
        }


def set_volume(value):
    value = max(0, min(100, int(value)))

    with audio_endpoint() as audio:
        audio.SetMasterVolumeLevelScalar(value / 100, None)

    return get_audio_status()


def change_volume(amount):
    with audio_endpoint() as audio:

        current = audio.GetMasterVolumeLevelScalar()

        updated = max(0.0, min(1.0, current + amount / 100))

        audio.SetMasterVolumeLevelScalar(updated, None)

    return get_audio_status()


def toggle_mute():
    with audio_endpoint() as audio:

        audio.SetMute(0 if audio.GetMute() else 1, None)

    return get_audio_status()


MEDIA_KEYS = {"previous": 0xB1, "next": 0xB0, "play_pause": 0xB3, "stop": 0xB2}


def media_action(action):

    if action not in MEDIA_KEYS:
        raise ValueError("Invalid media action")

    key = MEDIA_KEYS[action]

    ctypes.windll.user32.keybd_event(key, 0, 0, 0)

    ctypes.windll.user32.keybd_event(key, 0, 2, 0)


def control_media(action, value=None):

    if action == "set_volume":
        return set_volume(value)

    if action == "volume_up":
        return change_volume(5)

    if action == "volume_down":
        return change_volume(-5)

    if action == "mute":
        return toggle_mute()

    if action in MEDIA_KEYS:
        media_action(action)
        return get_audio_status()

    raise ValueError("Action not allowed")
