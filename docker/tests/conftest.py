"""Make the app modules importable without installing anything."""
import sys
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1] / "app"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))


@pytest.fixture(autouse=True)
def _english_messages():
    """Error messages are translated: a test that switches language must not leak it."""
    import i18n

    i18n.set_lang("en")
    yield
    i18n.set_lang("en")
