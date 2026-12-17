import unittest
from unittest.mock import patch

from controllers import applications, display, media, power, windows


class ControlTests(unittest.TestCase):
    def test_playback(self):
        with patch.object(media, "media_action") as send, patch.object(media, "get_audio_status"):
            for command in ("previous","next","play_pause","stop"):
                media.control_media(command)
                send.assert_called_with(command)
            with self.assertRaises(ValueError):
                media.control_media("unknown")

    def test_displays(self):
        with patch.object(display.subprocess, "Popen") as run:
            for mode, switch in display.DISPLAY_MODES.items():
                display.change_display_mode(mode)
                run.assert_called_with([str(display.DISPLAY_SWITCH),switch],shell=False)
        with patch.object(windows.sbc, "list_monitors_info",return_value=[{}]), \
                patch.object(windows.sbc, "set_brightness") as set_level, \
                patch.object(windows.sbc, "get_brightness",return_value=[55]):
            self.assertEqual(windows.set_monitor_brightness("0","55")["brightness"],55)
            set_level.assert_called_once_with(55,display=0)
            with self.assertRaises(ValueError):
                windows.set_monitor_brightness(0,101)

    def test_shortcuts(self):
        with patch.object(windows, "press_shortcut") as send:
            for action, keys in windows.WINDOW_ACTIONS.items():
                windows.control_window(action)
                send.assert_called_with(keys)
        with patch.object(windows, "user32") as api:
            for action in ("restore","minimize"):
                windows.control_window(action)
            self.assertEqual(api.ShowWindow.call_count,2)
        self.assertFalse(applications.launch_application("unknown")["success"])
        with self.assertRaises(ValueError):
            power.request_power("unknown")

