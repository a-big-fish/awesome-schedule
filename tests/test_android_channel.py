"""Public Android feed must reject development builds before upload."""
import zipfile
from pathlib import Path

import pytest


@pytest.mark.parametrize(("flags", "origin", "allowed"), [
    ("application-debuggable", b"https://schedule.hunaochufang.xyz", False),
    ("", b"https://example.invalid", False),
    ("", b"https://schedule.hunaochufang.xyz", True),
    ("", b"", False),
])
def test_channel_build(tmp_path, monkeypatch, flags, origin, allowed):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    import publish_android_r2 as channel

    apk = tmp_path / "fixture.apk"
    with zipfile.ZipFile(apk, "w") as archive:
        archive.writestr("classes.dex", b"fixture")
        archive.writestr("classes2.dex", origin)
    monkeypatch.setattr(channel, "run", lambda *args: flags)
    if allowed:
        channel.verify_channel_build(apk, tmp_path)
    else:
        with pytest.raises(channel.PublishError):
            channel.verify_channel_build(apk, tmp_path)
