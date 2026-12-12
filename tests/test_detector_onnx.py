"""Model plumbing: needs numpy, Pillow (and onnx for the end-to-end test).
Skipped automatically when the optional packages are not installed."""
import pytest

np = pytest.importorskip("numpy")
Image = pytest.importorskip("PIL.Image")

from nerdant.detector import Detection, OnnxYoloDetector, decode_output, load_detector  # noqa: E402

LABELS = ["can", "plastic_bottle"]
# A 200x100 image letterboxed into 640x640: scale 3.2, no x padding, 160 px y padding.
GEOM = {"scale": 3.2, "pad_x": 0, "pad_y": 160, "orig_w": 200, "orig_h": 100}


def raw(rows):
    """rows: (cx, cy, w, h, score_can, score_bottle) -> YOLOv8-style (1, 4+nc, N) tensor."""
    return np.array(rows, dtype=np.float32).T[None, :, :]


CENTRE_BOTTLE = (320, 320, 64, 64, 0.05, 0.9)  # the middle of the original image
EXPECTED = Detection("plastic_bottle", pytest.approx(0.9, abs=1e-6), pytest.approx((0.45, 0.4, 0.1, 0.2)))


def test_decode_maps_boxes_back_to_the_original_image():
    result = decode_output(raw([CENTRE_BOTTLE, (100, 100, 20, 20, 0.1, 0.1)]), labels=LABELS, **GEOM)
    assert result == [EXPECTED]


def test_decode_accepts_the_transposed_layout_too():
    tensor = raw([CENTRE_BOTTLE]).transpose(0, 2, 1)  # (1, N, 4+nc)
    assert decode_output(tensor, labels=LABELS, **GEOM) == [EXPECTED]


def test_decode_merges_overlapping_boxes_of_the_same_class():
    rows = [CENTRE_BOTTLE, (322, 322, 64, 64, 0.05, 0.6)]
    assert decode_output(raw(rows), labels=LABELS, **GEOM) == [EXPECTED]


def test_decode_keeps_overlapping_boxes_of_different_classes():
    rows = [CENTRE_BOTTLE, (320, 320, 64, 64, 0.8, 0.05)]
    result = decode_output(raw(rows), labels=LABELS, **GEOM)
    assert sorted(d.category for d in result) == ["can", "plastic_bottle"]


def test_decode_clips_boxes_that_leave_the_image():
    result = decode_output(raw([(0, 320, 200, 64, 0.05, 0.9)]), labels=LABELS, **GEOM)
    x, y, w, h = result[0].box
    assert x == 0 and 0 < w <= 1 and 0 <= y and y + h <= 1


def test_decode_rejects_an_unexpected_output_shape():
    with pytest.raises(ValueError):
        decode_output(np.zeros((1, 9, 9), dtype=np.float32), labels=LABELS, **GEOM)


def test_decode_with_nothing_above_threshold_returns_nothing():
    assert decode_output(raw([(320, 320, 64, 64, 0.1, 0.1)]), labels=LABELS, **GEOM) == []


class FakeSession:
    def __init__(self, output):
        self.output = output
        self.fed = None

    def get_inputs(self):
        class Input:
            name = "images"
            shape = [1, 3, 640, 640]

        return [Input()]

    def run(self, _names, feed):
        self.fed = feed["images"]
        return [self.output]


def test_detector_preprocesses_the_image_and_decodes_the_result(tmp_path):
    path = tmp_path / "scene.png"
    Image.new("RGB", (200, 100), (200, 30, 30)).save(path)
    session = FakeSession(raw([CENTRE_BOTTLE]))
    detector = OnnxYoloDetector(session, labels=LABELS)
    assert detector.is_ai is True
    assert detector.detect(str(path)) == [EXPECTED]
    assert session.fed.shape == (1, 3, 640, 640) and session.fed.dtype == np.float32
    assert 0.0 <= session.fed.min() and session.fed.max() <= 1.0


def test_real_onnx_file_end_to_end(tmp_path):
    onnx = pytest.importorskip("onnx")
    pytest.importorskip("onnxruntime")
    from onnx import TensorProto, helper

    output = raw([CENTRE_BOTTLE])
    graph = helper.make_graph(
        [helper.make_node("Constant", [], ["output0"], value=helper.make_tensor("v", TensorProto.FLOAT, output.shape, output.flatten().tolist()))],
        "fake_yolo",
        [helper.make_tensor_value_info("images", TensorProto.FLOAT, [1, 3, 640, 640])],
        [helper.make_tensor_value_info("output0", TensorProto.FLOAT, list(output.shape))],
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 13)])
    model.ir_version = 8
    model_path = tmp_path / "litter.onnx"
    onnx.save(model, str(model_path))
    labels_path = tmp_path / "litter.labels.txt"
    labels_path.write_text("can\nplastic_bottle\n")
    image_path = tmp_path / "scene.png"
    Image.new("RGB", (200, 100), (10, 10, 10)).save(image_path)

    detector = load_detector(str(model_path), str(labels_path))
    assert detector.is_ai is True
    assert detector.detect(str(image_path)) == [EXPECTED]
