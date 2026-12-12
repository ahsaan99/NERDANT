"""Clean Camp rules that do not need a database."""

CATEGORIES = {
    "plastic_bottle": "Plastic bottle",
    "plastic_bag": "Plastic bag",
    "paper_wrapper": "Paper / wrapper",
    "can": "Can",
    "other": "Other litter",
}

STAGE_LABELS = {
    "initial_scan": "Initial scan",
    "cleaning": "Cleaning",
    "final_scan": "Final scan",
    "result": "Result",
    "passed": "Clean Camp passed",
    "cleaner_requested": "Cleaner requested",
}

MAX_PHOTOS_PER_SCAN = 12
DEFAULT_THRESHOLD = 90.0  # pass mark, percent. Override with NERDANT_CLEAN_THRESHOLD.


def category_label(category):
    """Friendly name for a category, including names that come from a model."""
    return CATEGORIES.get(category) or category.replace("_", " ").capitalize()


def cleanup_percentage(initial, remaining):
    """((initial - remaining) / initial) x 100, kept between 0 and 100.

    A campsite with nothing found before and after is already clean (100).
    Litter found afterwards when nothing was found before cannot be a pass (0).
    """
    if initial <= 0:
        return 100.0 if remaining <= 0 else 0.0
    return max(0.0, min(100.0, (initial - remaining) / initial * 100))
