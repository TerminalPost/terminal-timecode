import pytest

import terminal_timecode as tc


@pytest.mark.parametrize("rate", ["inf", "-inf", "nan"])
def test_exact_rate_rejects_non_finite_rates(rate):
    with pytest.raises((ValueError, OverflowError)) as error:
        tc.exact_rate(float(rate))

    assert isinstance(error.value, ValueError)
    assert str(error.value) == f"{rate} fps isn't a frame rate timecode knows"
