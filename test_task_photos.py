import io
import os

import pytest
from PIL import Image

import budget_data_manager as bdm


def _jpeg(size=(3200, 2000), color=(200, 30, 30)):
    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, "JPEG")
    return out.getvalue()


@pytest.fixture
def m(tmp_path):
    return bdm.BudgetDataManager(base_dir=str(tmp_path))


def test_phone_build_installs_pillow():
    """The APK installs from requirements.txt alone; without Pillow the phone keeps photos at full size."""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "requirements.txt"), encoding="utf-8") as f:
        assert any(line.strip().lower().startswith("pillow") for line in f)


def _files(m):
    return sorted(os.listdir(m.photo_dir)) if os.path.isdir(m.photo_dir) else []


def test_a_picked_picture_is_shrunk_to_1600_pixels(m):
    name = m.save_task_photo(_jpeg())
    with Image.open(m.photo_path(name)) as im:
        assert max(im.size) == 1600 and im.size == (1600, 1000)  # same proportions
    small = m.save_task_photo(_jpeg((400, 300)))
    with Image.open(m.photo_path(small)) as im:
        assert im.size == (400, 300)  # never enlarged


def test_something_that_is_not_a_picture_is_refused(m):
    assert m.save_task_photo(b"not an image") is None
    assert _files(m) == []


def test_removing_a_picture_from_a_task_deletes_its_file(m):
    a, b = m.save_task_photo(_jpeg()), m.save_task_photo(_jpeg())
    task = m.add_todo({"title": "Fix tap", "photos": [a, b]})
    assert task["photos"] == [a, b] and len(_files(m)) == 2
    m.update_todo(task["id"], {"title": "Fix tap", "photos": [b]})
    assert _files(m) == [b]
    m.update_todo(task["id"], {"title": "Fix tap again"})  # photos not mentioned: untouched
    assert _files(m) == [b]


def test_deleting_a_task_deletes_its_pictures(m):
    a = m.save_task_photo(_jpeg())
    task = m.add_todo({"title": "Fix tap", "photos": [a]})
    other = m.add_todo({"title": "Other", "photos": [m.save_task_photo(_jpeg())]})
    m.delete_todo(task["id"])
    assert _files(m) == sorted(other["photos"])


def test_the_sweep_removes_only_pictures_no_task_uses(m):
    keep = m.save_task_photo(_jpeg())
    m.add_todo({"title": "Fix tap", "photos": [keep]})
    stray = m.save_task_photo(_jpeg())  # picked in a sheet that was closed without saving
    with open(os.path.join(m.photo_dir, "x.tmp"), "wb") as f:
        f.write(b"half")
    assert m.sweep_task_photos() == 1
    assert _files(m) == [keep] and stray not in _files(m)


def test_names_that_point_elsewhere_are_ignored(m):
    assert bdm.clean_photos(["../secret.jpg", "a/b.png", "ok_1.jpg", "ok_1.jpg", "x.exe", 5]) == ["ok_1.jpg"]
    assert m.photo_path("../x.jpg") == ""
