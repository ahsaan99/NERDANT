from nerdant import create_app
from nerdant.detector import ManualDetector, load_detector


def test_manual_detector_finds_nothing_and_is_not_ai():
    detector = ManualDetector()
    assert detector.detect("anything.jpg") == []
    assert detector.is_ai is False


def test_load_detector_falls_back_to_manual_when_model_file_is_missing(tmp_path):
    detector = load_detector(str(tmp_path / "missing.onnx"))
    assert isinstance(detector, ManualDetector)
    assert "missing.onnx" in detector.reason


def test_create_app_uses_manual_mode_when_no_model_is_configured(tmp_path, monkeypatch):
    monkeypatch.setenv("NERDANT_MODEL", str(tmp_path / "nope.onnx"))
    app = create_app(db_path=str(tmp_path / "t.db"))
    assert isinstance(app.extensions["detector"], ManualDetector)
