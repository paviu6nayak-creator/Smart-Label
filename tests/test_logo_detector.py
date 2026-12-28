from backend.app.services.compliance import check_compliance_panels, combine_panels
from backend.app.services.logo_detector import licence_near_logo

LOGO = [{"box": [100.0, 100.0, 300.0, 180.0], "confidence": 0.9}]


def _line(text, x, y, width=260, height=30):
    return {"text": text, "confidence": 0.95,
            "box": [[x, y], [x + width, y], [x + width, y + height], [x, y + height]]}


def test_number_under_logo_is_the_licence():
    assert licence_near_logo(LOGO, [_line("10012022001217", 90, 190)]) == "10012022001217"


def test_closest_number_wins():
    lines = [_line("22222222222222", 100, 380), _line("11111111111111", 100, 190)]
    assert licence_near_logo(LOGO, lines) == "11111111111111"


def test_far_or_wrong_length_numbers_are_ignored():
    lines = [_line("10012022001217", 100, 900), _line("8901234567890", 100, 190), _line("100120220012175", 100, 230)]
    assert licence_near_logo(LOGO, lines) == ""


def test_licence_is_read_from_the_photo_that_has_the_logo(monkeypatch):
    import backend.app.services.compliance as compliance

    monkeypatch.setattr(compliance, "load_for_ocr", lambda path: path)
    monkeypatch.setattr(compliance, "detect_logos", lambda image: LOGO if image == "back.jpg" else [])
    monkeypatch.setattr(compliance, "detect_food_symbol", lambda path: None)
    front = [_line("Crunchy snack", 100, 190)]
    back = [_line("10012022001217", 100, 190)]
    result = check_compliance_panels(combine_panels([front, back]), {"ocr_quality": "ok"}, None, ["front.jpg", "back.jpg"])
    assert result["fssai"]["fssai_logo"]["present"]
    assert result["fssai"]["fssai_licence_number"]["value"] == "10012022001217"
