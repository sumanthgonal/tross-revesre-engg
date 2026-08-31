"""Masking detection is the primitive the availability system rests on."""
import pytest

from app.extractors.masking import CLEAN, MASKED, PARTIAL, clean_or_none, is_masked, mask_state


@pytest.mark.parametrize("value", ["********", "******** *** ***", "*", "*** ****"])
def test_fully_masked_values_detected(value):
    assert mask_state(value) == MASKED
    assert is_masked(value)


@pytest.mark.parametrize("value", ["Chief Executive Officer", "Microsoft", "A", "3M"])
def test_real_values_not_flagged(value):
    assert mask_state(value) == CLEAN
    assert not is_masked(value)


def test_embedded_asterisk_run_is_partial():
    # Defensive: not observed live, but must not be emitted as real data.
    assert mask_state("Chief *** Officer") == PARTIAL


def test_single_asterisk_in_text_is_clean():
    # A legitimate asterisk should not poison an otherwise real value.
    assert mask_state("Rating: 5* company") == CLEAN


def test_clean_or_none_never_returns_asterisks():
    assert clean_or_none("****") is None
    assert clean_or_none("Chief *** Officer") is None
    assert clean_or_none("  Microsoft  ") == "Microsoft"
    assert clean_or_none("") is None
    assert clean_or_none(None) is None
    assert clean_or_none(42) is None
