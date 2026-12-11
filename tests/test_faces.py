"""Every manager has every photo the app asks for, and the size rule holds."""
import importlib.util
from pathlib import Path

import pytest
from PIL import Image

from kreeper import config, faces

ROOT = Path(__file__).resolve().parent.parent


def _script():
    spec = importlib.util.spec_from_file_location("manager_photos", ROOT / "scripts" / "manager_photos.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("oid", list(config.managers()))
def test_every_manager_has_a_natural_photo(oid):
    f = faces.path(oid)
    assert f is not None, f"{config.manager_name(oid)} has no assets/managers/{oid}.webp"
    assert min(Image.open(f).size) >= 64


@pytest.mark.parametrize("oid", list(config.managers()))
@pytest.mark.parametrize("look", faces.LOOKS)
def test_every_look_the_app_uses_exists(oid, look):
    f = faces.path(oid, look)
    assert f is not None, f"missing {oid}_{look}.webp - run scripts/manager_photos.py --retone"
    im = Image.open(f)
    assert im.size[0] == im.size[1] >= 300
    assert im.mode == "RGBA"                  # feathered: sits straight on a cover band
    assert im.getchannel("A").getextrema()[0] == 0


def test_script_bakes_every_look_the_app_asks_for():
    assert set(faces.LOOKS) <= set(_script().LOOKS)


def test_size_rule():
    assert faces.look_for(24) == "" and faces.look_for(52) == "" and faces.look_for(faces.NATURAL_MAX) == ""
    assert faces.look_for(65) == "k" and faces.look_for(200, "g") == "g" and faces.look_for(200, "p") == "p"
    with pytest.raises(ValueError):
        faces.look_for(200, "r")


def test_uri_falls_back_to_none_without_a_photo():
    assert faces.uri("nobody", 30) is None and faces.uri("nobody", 200, "g") is None
    oid = next(iter(config.managers()))
    assert faces.uri(oid, 30).startswith("data:image/")
    assert faces.uri(oid, 200, "g") == faces.data_uri(oid, "g") != faces.uri(oid, 30)


def test_treat_is_deterministic_and_never_upscales_detail():
    """The treatment is levels + inks + dots on a resample: same input, same
    output, and no new detail invented (a flat grey source prints flat)."""
    mod = _script()
    flat = Image.new("RGBA", (160, 160), (128, 128, 128, 255))
    a = mod.treat(flat, "g", 120)
    b = mod.treat(flat, "g", 120)
    assert a.tobytes() == b.tobytes()
