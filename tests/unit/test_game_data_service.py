# SPDX-License-Identifier: GPL-3.0-or-later
import io
import shutil
import tarfile

import pytest

from bcsfe_studio.service import game_data as gd
from bcsfe_studio.service.errors import StudioError

META = {"base_url": "https://example.invalid/", "versions": {
    "xx": {"1.0.0": "xx-1.0.0.tar.xz", "1.1.0": "xx-1.1.0.tar.xz", "2.0.0": "xx-2.0.0.tar.xz",
           "9.9.9": "../evil.tar.xz"}}}


class FakeResp:
    def __init__(self, data: bytes, status=200, length=True):
        self.data, self.status_code = data, status
        self.headers = {"Content-Length": str(len(data) if length else len(data) + 5)}

    def iter_content(self, chunk_size):
        for i in range(0, len(self.data), 7):
            yield self.data[i:i + 7]


def make_tar(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:xz") as tf:
        for name, data in files.items():
            ti = tarfile.TarInfo(name)
            ti.size = len(data)
            tf.addfile(ti, io.BytesIO(data))
    return buf.getvalue()


@pytest.fixture(autouse=True)
def clean(core):
    yield
    shutil.rmtree(gd.root() / "xx", ignore_errors=True)


def test_download_list_delete(core):
    seen = []
    pack = gd.download("xx", "1.0.0", progress=lambda d, t: seen.append((d, t)), meta=META,
                       fetch=lambda u: FakeResp(make_tar({"DataLocal/a.csv": b"1,2\n"})))
    assert pack.version == "1.0.0" and pack.size >= 4 and seen[-1][0] == seen[-1][1]
    assert (gd.root() / "xx" / "1.0.0" / "DataLocal" / "a.csv").read_bytes() == b"1,2\n"
    assert [(p.cc, p.version) for p in gd.downloaded() if p.cc == "xx"] == [("xx", "1.0.0")]
    gd.delete("xx", "1.0.0")
    assert not [p for p in gd.downloaded() if p.cc == "xx"]
    with pytest.raises(StudioError):
        gd.delete("xx", "1.0.0")


def test_bad_downloads_leave_nothing(core):
    tar = make_tar({"a": b"x"})
    with pytest.raises(StudioError) as e:
        gd.download("xx", "1.0.0", meta=META, fetch=lambda u: FakeResp(tar, 404))
    assert e.value.message_key == "gamedata.error.http"
    with pytest.raises(StudioError) as e:
        gd.download("xx", "1.0.0", meta=META, fetch=lambda u: FakeResp(tar, length=False))
    assert e.value.message_key == "gamedata.error.incomplete"
    with pytest.raises(StudioError) as e:
        gd.download("xx", "1.0.0", meta=META, fetch=lambda u: FakeResp(b"not an archive"))
    assert e.value.message_key == "gamedata.error.extract"
    with pytest.raises(StudioError):                      # unknown version / unsafe file name
        gd.download("xx", "9.9.9", meta=META, fetch=lambda u: FakeResp(tar))
    with pytest.raises(StudioError):
        gd.download("xx", "3.0.0", meta=META, fetch=lambda u: FakeResp(tar))
    assert not (gd.root() / "xx").exists() or not list((gd.root() / "xx").iterdir())


def test_path_traversal_archive_rejected(core):
    evil = make_tar({"../escape.txt": b"boom"})
    with pytest.raises(StudioError) as e:
        gd.download("xx", "1.0.0", meta=META, fetch=lambda u: FakeResp(evil))
    assert e.value.message_key == "gamedata.error.extract"
    assert not (gd.root() / "escape.txt").exists()
    assert not (gd.root() / "xx" / "1.0.0").exists()


def test_old_cleanup_and_used_for(core):
    tar = make_tar({"a": b"x"})
    for v in ("1.0.0", "1.1.0", "2.0.0"):
        gd.download("xx", v, meta=META, fetch=lambda u: FakeResp(tar))
    assert gd.used_for("xx", 10100) == ("1.1.0", True)
    assert gd.used_for("xx", 10050) == ("1.1.0", False)       # next higher pack
    assert gd.used_for("xx", 30000) == (None, False)
    assert gd.delete_old(2) == 1
    assert [p.version for p in gd.downloaded() if p.cc == "xx"] == ["1.1.0", "2.0.0"]
    with pytest.raises(StudioError):
        gd.delete_old(0)


def test_available_sorted():
    av = gd.available(META)
    assert av[0].versions[:3] == ["1.0.0", "1.1.0", "2.0.0"] and av[0].latest == "9.9.9"


def test_pack_sizes_are_cached_between_refreshes(tmp_path, monkeypatch):
    """UI refreshes call downloaded() on every edit; the pack must not be re-walked each time."""
    from bcsfe_studio.service import game_data as gd

    pack = tmp_path / "kr" / "16.0.0"
    (pack / "DataLocal").mkdir(parents=True)
    (pack / "DataLocal" / "a.csv").write_bytes(b"x" * 100)
    (pack / "downloaded").write_bytes(b"")
    monkeypatch.setattr(gd, "root", lambda: tmp_path)
    gd._SIZE_CACHE.clear()
    assert [p.size for p in gd.downloaded()] == [100]
    walks = []
    real = gd._size
    monkeypatch.setattr(gd, "_size", lambda p: walks.append(p) or real(p))
    assert [p.size for p in gd.downloaded()] == [100] and walks == []
    assert [p.size for p in gd.downloaded(sizes=False)] == [0]
    # a re-extracted pack (new marker mtime) is measured again
    import os
    st = (pack / "downloaded").stat()
    os.utime(pack / "downloaded", ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))
    (pack / "DataLocal" / "b.csv").write_bytes(b"y" * 50)
    assert [p.size for p in gd.downloaded()] == [150] and len(walks) == 1
