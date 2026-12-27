
import json

from src.eval import evaluate_indian_labels as evaluator


def write_cache(tmp_path, monkeypatch, image_path, lines):
    cache_path = evaluator.cache_path_for(image_path)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(
        json.dumps({"lines": lines}),
        encoding="utf-8",
    )
    return cache_path


def test_loads_multiple_photo_caches(tmp_path, monkeypatch):
    monkeypatch.setattr(evaluator, "CACHE_DIR", tmp_path)

    front = "front.jpg"
    back = "back.jpg"

    front_lines = [{"text": "Front label", "box": [[1, 2]]}]
    back_lines = [{"text": "Back label", "box": [[3, 4]]}]

    write_cache(tmp_path, monkeypatch, front, front_lines)
    write_cache(tmp_path, monkeypatch, back, back_lines)

    panels, missing = evaluator.load_product_panels(
        "front.jpg | back.jpg"
    )

    assert missing == []
    assert panels == [front_lines, back_lines]


def test_loads_single_photo_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(evaluator, "CACHE_DIR", tmp_path)

    image_path = "single.jpg"
    lines = [{"text": "Product label", "box": [[1, 2]]}]

    write_cache(tmp_path, monkeypatch, image_path, lines)

    panels, missing = evaluator.load_product_panels(image_path)

    assert missing == []
    assert panels == [lines]


def test_skips_product_when_one_photo_cache_is_missing(
    tmp_path,
    monkeypatch,
):
    monkeypatch.setattr(evaluator, "CACHE_DIR", tmp_path)

    front = "front.jpg"
    back = "back.jpg"

    write_cache(
        tmp_path,
        monkeypatch,
        front,
        [{"text": "Front label", "box": [[1, 2]]}],
    )

    panels, missing = evaluator.load_product_panels(
        "front.jpg | back.jpg"
    )

    assert panels is None
    assert missing == ["back.jpg"]


def test_skips_invalid_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(evaluator, "CACHE_DIR", tmp_path)

    image_path = "broken.jpg"
    cache_path = evaluator.cache_path_for(image_path)
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text("{invalid json", encoding="utf-8")

    panels, missing = evaluator.load_product_panels(image_path)

    assert panels is None
    assert missing == [image_path]


def test_combines_photo_lines():
    panels = [
        [{"text": "Front", "box": [[1, 2]]}],
        [{"text": "Back", "box": [[3, 4]]}],
    ]

    combined = evaluator.combine_panels(panels)

    assert len(combined) == 2
    assert combined[0]["text"] == "Front"
    assert combined[1]["text"] == "Back"
    assert combined[0]["box"] == [[1, 2]]
    assert combined[1]["box"] == [[3, 100004]]
