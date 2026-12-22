import unittest
from unittest.mock import MagicMock, patch

from controllers import media, playback


class MediaTests(unittest.TestCase):
    def test_session_and_metadata(self):
        manager = MagicMock()
        session = manager.get_current_session.return_value
        session.get_playback_info.return_value.playback_status.name = "PLAYING"
        op = session.try_get_media_properties_async.return_value
        op.wait.return_value = 1
        op.get_results.return_value.title = "  First light "
        op.get_results.return_value.artist = "Artist"
        self.assertEqual(playback._snapshot(manager), {
            "state": "playing", "title": "First light", "artist": "Artist"})
        session.get_playback_info.return_value.playback_status.name = "PAUSED"
        op.wait.return_value = 0
        self.assertEqual(playback._snapshot(manager), {"state": "paused"})
        op.cancel.assert_called_once()
        manager.get_current_session.return_value = None
        self.assertEqual(playback._snapshot(manager), {"state": "idle"})

    def test_unavailable_session_api(self):
        with patch("winrt.runtime.init_apartment", side_effect=OSError):
            self.assertEqual(playback.playback_status(), {"state": "unavailable"})

    def test_volume_validation(self):
        with patch.object(media, "audio_endpoint") as endpoint:
            for invalid in ("", "101", "-1", "1_0", "5.5", None, False, 101):
                with self.assertRaises(ValueError):
                    media.set_volume(invalid)
            endpoint.assert_not_called()

    def test_mixer_reads_windows_after_changes(self):
        with patch.object(media, "audio_endpoint") as endpoint:
            device = endpoint.return_value.__enter__.return_value
            device.GetMasterVolumeLevelScalar.return_value = 0.98
            device.GetMute.return_value = 0
            self.assertEqual(media.control_media("set_volume", "99"), {"volume": 98, "muted": False})
            device.SetMasterVolumeLevelScalar.assert_called_with(0.99, None)
            media.control_media("volume_up")
            device.SetMasterVolumeLevelScalar.assert_called_with(1.0, None)
            device.GetMasterVolumeLevelScalar.return_value = 0.01
            media.control_media("volume_down")
            device.SetMasterVolumeLevelScalar.assert_called_with(0.0, None)
            device.GetMute.side_effect = [0, 1]
            self.assertTrue(media.control_media("mute")["muted"])
            device.SetMute.assert_called_once_with(1, None)
