"""The tests never read or write the settings of the person running them."""
import atexit
import os
import tempfile

if not os.environ.get("SWIFT_CLICK_DATA_DIR"):
    _data = tempfile.TemporaryDirectory(prefix="swift-click-tests-", ignore_cleanup_errors=True)
    atexit.register(_data.cleanup)
    os.environ["SWIFT_CLICK_DATA_DIR"] = _data.name
