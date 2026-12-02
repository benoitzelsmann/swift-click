"""Temporary queue attachment must never leak or inject keyboard input."""
import unittest
from unittest.mock import Mock

from swift_click.system.window_actions import NativeWindows, Window


class FocusAdapterTests(unittest.TestCase):
    def native(self):
        native=NativeWindows.__new__(NativeWindows)
        native.api=Mock()
        native.kernel=Mock()
        native.api.IsIconic.return_value=False
        native.api.IsHungAppWindow.return_value=False
        native.api.GetAsyncKeyState.return_value=0
        native.api.GetForegroundWindow.return_value=10
        native.api.SetForegroundWindow.return_value=False
        native.api.GetWindowThreadProcessId.side_effect=lambda handle,_:handle
        native.api.AttachThreadInput.return_value=True
        native.kernel.GetCurrentThreadId.return_value=1
        native.describe=Mock(return_value=Window(10,'other.exe','Other'))
        return native
    def test_detaches_both_queues_after_retry(self):
        native=self.native()
        native.activate(20)
        self.assertEqual([c.args for c in native.api.AttachThreadInput.call_args_list],
                         [(1,10,True),(1,20,True),(1,20,False),(1,10,False)])
        self.assertEqual(native.api.SetForegroundWindow.call_count,2)
        native.api.SendInput.assert_not_called()
    def test_detaches_after_exception(self):
        native=self.native()
        native.api.SetForegroundWindow.side_effect=[False,OSError('failed')]
        with self.assertRaises(OSError): native.activate(20)
        self.assertEqual(native.api.AttachThreadInput.call_args_list[-1].args,(1,10,False))
    def test_no_attachment_while_a_physical_key_is_held(self):
        native=self.native()
        native.api.GetAsyncKeyState.return_value=0x8000
        native.activate(20)
        native.api.AttachThreadInput.assert_not_called()
    def test_partial_attachment_failure_cleans_up(self):
        native=self.native()
        native.api.AttachThreadInput.side_effect=[True,False,True]
        native.activate(20)
        self.assertEqual(native.api.AttachThreadInput.call_args_list[-1].args,(1,10,False))
        self.assertEqual(native.api.SetForegroundWindow.call_count,1)

    def test_leaving_fullscreen_mywhoosh_never_minimizes_or_moves_it(self):
        # 3.1: switching to a medium must keep the game's window, size and screen.
        native=self.native()
        native.describe.return_value=Window(10,'C:/MyWhoosh.exe','Game')
        native.api.GetForegroundWindow.return_value=10
        native.api.IsIconic.return_value=False
        native.minimize=Mock()
        self.assertFalse(hasattr(native,'release_fullscreen_game'))
        try:
            native.activate(20)
        except RuntimeError:
            pass  # Mocked focus may be refused; what matters is that nothing was minimized.
        native.minimize.assert_not_called()
        native.api.SetWindowPos.assert_not_called()
