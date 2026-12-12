import pytest

from nerdant.cleanup import CATEGORIES, category_label, cleanup_percentage


@pytest.mark.parametrize(
    "initial,remaining,expected",
    [
        (4, 1, 75.0),
        (4, 0, 100.0),
        (4, 4, 0.0),
        (10, 9, 10.0),
        (4, 6, 0.0),  # more found afterwards: clamp, never negative
        (0, 0, 100.0),  # campsite was already clean
        (0, 3, 0.0),  # nothing before, litter after: cannot be a pass
    ],
)
def test_cleanup_percentage(initial, remaining, expected):
    assert cleanup_percentage(initial, remaining) == pytest.approx(expected)


def test_categories_cover_the_spec_list():
    assert set(CATEGORIES) == {"plastic_bottle", "plastic_bag", "paper_wrapper", "can", "other"}


def test_category_label_handles_known_and_model_specific_names():
    assert category_label("plastic_bottle") == "Plastic bottle"
    assert category_label("cigarette_butt") == "Cigarette butt"
