"""Every case in examples.json must hold."""

import doctest
from fractions import Fraction

import opentimelineio.opentime as otio_time
import pytest

import terminal_timecode as tc

EXAMPLES = tc.examples()


def label(case: dict) -> str:
    return f"{case['timecode'] or 'empty'}@{case['fps']}{'df' if case['drop_frame'] else ''}"


@pytest.mark.parametrize("case", EXAMPLES["frames"], ids=label)
def test_frames_and_timecode_both_ways(case):
    assert tc.to_timecode(case["frames"], case["fps"], case["drop_frame"]) == case["timecode"]
    assert tc.problem(case["timecode"], case["fps"], case["drop_frame"]) is None
    assert tc.to_frames(case["timecode"], case["fps"], case["drop_frame"]) == case["frames"]


@pytest.mark.parametrize("case", EXAMPLES["refused"], ids=label)
def test_impossible_timecodes_are_refused(case):
    assert tc.problem(case["timecode"], case["fps"], case["drop_frame"])
    with pytest.raises(ValueError):
        tc.to_frames(case["timecode"], case["fps"], case["drop_frame"])


@pytest.mark.parametrize("case", EXAMPLES["typed"], ids=lambda c: f"{c['digits']}@{c['fps']}")
def test_typed_digits_become_a_timecode_that_exists(case):
    result = tc.typed(case["digits"], case["fps"], case["drop_frame"])
    assert result == case["timecode"]
    assert tc.problem(result, case["fps"], case["drop_frame"]) is None


@pytest.mark.parametrize("case", EXAMPLES["pasted"], ids=lambda c: f"{c['text']!r}@{c['fps']}")
def test_pasted_text_becomes_a_timecode_that_exists(case):
    result = tc.typed(case["text"], case["fps"], case["drop_frame"])
    assert result == case["timecode"]
    assert tc.problem(result, case["fps"], case["drop_frame"]) is None


def test_typed_text_without_a_digit_is_refused():
    for text in ("", "   ", "::", "abc", None):
        with pytest.raises(ValueError):
            tc.typed(text, 24)
    with pytest.raises(ValueError):
        tc.typed("01000000", 24, drop_frame=True)


def test_any_eight_digits_give_a_timecode_that_exists():
    for fps, drop in ((24, False), (23.976, False), (25, False), (29.97, True), (29.97, False), (59.94, True)):
        for n in range(0, 100_000_000, 104_729):
            assert tc.problem(tc.typed(f"{n:08d}", fps, drop), fps, drop) is None


@pytest.mark.parametrize(
    "case", EXAMPLES["numbered"], ids=lambda c: f"{c['timecode']}@{c['start']}={c['start_number']}"
)
def test_frame_numbers_from_a_chosen_start_both_ways(case):
    rate = (case["fps"], case["drop_frame"])
    assert tc.frame_number(case["timecode"], *rate, case["start"], case["start_number"]) == case["number"]
    assert tc.from_frame_number(case["number"], *rate, case["start"], case["start_number"]) == case["timecode"]


@pytest.mark.parametrize("case", EXAMPLES["numbered_refused"], ids=lambda c: c["timecode"])
def test_frame_numbers_below_zero_are_refused(case):
    with pytest.raises(ValueError):
        tc.frame_number(case["timecode"], case["fps"], case["drop_frame"], case["start"], case["start_number"])


def test_every_frame_round_trips_at_drop_frame_rates():
    for fps in (29.97, 59.94, 119.88):
        for frames in range(0, 2 * 3600 * 60, 37):
            assert tc.to_frames(tc.to_timecode(frames, fps, True), fps, True) == frames


@pytest.mark.parametrize("fps", [29.97, 59.94])
def test_drop_frame_counting_agrees_with_opentimelineio(fps):
    rate = tc.exact_rate(fps)
    day = tc.to_frames(f"23:59:59;{round(fps) - 1}", fps, True) + 1
    # The skipping repeats every ten minutes: every frame of the first twenty, then samples of the whole day.
    for n in (*range(round(fps) * 1200), *range(0, day, 97), day - 1):
        value = tc.to_timecode(n, fps, True)
        assert value == otio_time.to_timecode(otio_time.RationalTime(n, rate), rate, True)
        assert tc.to_frames(value, fps, True) == n == otio_time.from_timecode(value, rate).to_frames()
    assert tc.to_timecode(day, fps, True) == "00:00:00;00"


def test_drop_frame_at_11988_is_2997_with_four_frames_for_each():
    # OpenTimelineIO has no drop-frame at 119.88, so this compares with 29.97, which is checked against it above.
    day = tc.to_frames("23:59:59;29", 29.97, True) + 1
    for n in (*range(30 * 1200), *range(0, day, 97), day - 1):
        slow = tc.to_timecode(n, 29.97, True)
        for extra in range(4):
            value = f"{slow[:9]}{int(slow[9:]) * 4 + extra:03d}"
            assert tc.to_timecode(n * 4 + extra, 119.88, True) == value
            assert tc.to_frames(value, 119.88, True) == n * 4 + extra
    assert tc.to_timecode(day * 4, 119.88, True) == "00:00:00;000"


@pytest.mark.parametrize("case", EXAMPLES["past_midnight"], ids=label)
def test_a_count_can_go_on_past_midnight_both_ways(case):
    rate = (case["fps"], case["drop_frame"])
    assert tc.to_timecode(case["frames"], *rate, past_midnight=True) == case["timecode"]
    assert tc.problem(case["timecode"], *rate, past_midnight=True) is None
    assert tc.to_frames(case["timecode"], *rate, past_midnight=True) == case["frames"]


@pytest.mark.parametrize("case", EXAMPLES["past_midnight_refused"], ids=label)
def test_what_is_refused_even_past_midnight(case):
    assert tc.problem(case["timecode"], case["fps"], case["drop_frame"], past_midnight=True)
    with pytest.raises(ValueError):
        tc.to_frames(case["timecode"], case["fps"], case["drop_frame"], past_midnight=True)


@pytest.mark.parametrize(("fps", "drop"), [(24, False), (29.97, True), (59.94, True), (119.88, True), (120, False)])
def test_the_second_day_is_the_first_with_24_more_hours(fps, drop):
    day = tc.to_frames(tc.to_timecode(0, fps, drop).replace("00", "24", 1), fps, drop, past_midnight=True)
    for n in (*range(0, day, 97), day - 1):
        first, second = tc.to_timecode(n, fps, drop), tc.to_timecode(day + n, fps, drop, past_midnight=True)
        assert second == f"{int(first[:2]) + 24}{first[2:]}"
        assert tc.to_frames(second, fps, drop, past_midnight=True) == day + n
        assert tc.to_timecode(n, fps, drop, past_midnight=True) == first
        assert tc.to_timecode(day + n, fps, drop) == first


def test_past_midnight_has_to_be_asked_for_and_ends_at_99_hours():
    assert tc.to_timecode(24 * 86400, 24) == "00:00:00:00"
    assert tc.problem("24:00:00:00", 24) == "hours, minutes or seconds too high"
    with pytest.raises(ValueError):
        tc.to_timecode(24 * 360_000, 24, past_midnight=True)


def test_drop_frame_is_never_guessed():
    # OpenTimelineIO alone would write 00:01:00;02 here: at 29.97 it assumes drop-frame unless told.
    assert tc.to_timecode(1800, 29.97) == "00:01:00:00"


def test_what_timecode_doesnt_know_is_refused():
    for call in (
        lambda: tc.to_timecode(0, 26.5),
        lambda: tc.to_frames("00:00:00:00", 26.5),
        lambda: tc.to_timecode(0, 24, drop_frame=True),
        lambda: tc.to_timecode(-1, 24),
        lambda: tc.exact_rate(0),
    ):
        with pytest.raises(ValueError):
            call()


@pytest.mark.parametrize("case", EXAMPLES["seconds"], ids=lambda case: f"{case['frames']}@{case['fps']}")
def test_frames_and_seconds_both_ways(case):
    assert tc.to_seconds(case["frames"], case["fps"]) == Fraction(case["seconds"])
    assert tc.from_seconds(Fraction(case["seconds"]), case["fps"]) == case["frames"]


@pytest.mark.parametrize("case", EXAMPLES["nearest"], ids=lambda case: f"{case['seconds']}s@{case['fps']}")
def test_a_real_time_goes_to_the_nearest_frame(case):
    assert tc.from_seconds(Fraction(case["seconds"]), case["fps"]) == case["frames"]


@pytest.mark.parametrize("case", EXAMPLES["seconds_refused"], ids=lambda case: f"{case['seconds']}s@{case['fps']}")
def test_a_real_time_before_zero_is_refused(case):
    with pytest.raises(ValueError):
        tc.from_seconds(Fraction(case["seconds"]), case["fps"])


@pytest.mark.parametrize("case", EXAMPLES["clock"], ids=lambda case: f"{case['frames']}@{case['fps']}")
def test_a_frame_as_a_clock_time(case):
    assert tc.to_clock(case["frames"], case["fps"], case["decimal_mark"]) == case["clock"]


@pytest.mark.parametrize("case", EXAMPLES["clock_read"], ids=lambda case: case["clock"])
def test_clock_text_as_seconds(case):
    assert tc.from_clock(case["clock"]) == Fraction(case["seconds"])


@pytest.mark.parametrize("case", EXAMPLES["clock_refused"], ids=lambda case: case["clock"] or "empty")
def test_clock_text_that_cannot_be_a_time_is_refused(case):
    with pytest.raises(ValueError):
        tc.from_clock(case["clock"])


def test_every_frame_survives_a_clock_time_at_every_kind_of_rate():
    for fps in (23.976, 24, 25, 29.97, 30, 50, 59.94, 60, 119.88, 120):
        for frames in range(0, round(fps) * 86400, 997):
            for mark in (".", ","):
                assert tc.from_seconds(tc.from_clock(tc.to_clock(frames, fps, mark)), fps) == frames


def test_seconds_may_be_given_as_a_float_or_a_whole_number():
    assert tc.from_seconds(0.042, 23.976) == 1
    assert tc.from_seconds(3600, 24) == 86400


@pytest.mark.parametrize(
    "case", EXAMPLES["other_rate"], ids=lambda case: f"{case['frames']}@{case['fps']}-{case['other_fps']}"
)
def test_frames_at_another_rate_last_as_long(case):
    assert tc.at_rate(case["frames"], case["fps"], case["other_fps"]) == Fraction(case["other_frames"])


@pytest.mark.parametrize("case", EXAMPLES["other_rate_refused"], ids=lambda case: str(case["frames"]))
def test_a_count_below_zero_is_refused_at_another_rate(case):
    with pytest.raises(ValueError):
        tc.at_rate(case["frames"], case["fps"], case["other_fps"])


def test_frames_at_another_rate_agree_with_opentimelineio():
    for fps in (24, 25, 30, 48, 50, 60):
        for other in (24, 25, 30, 48, 50, 60):
            for frames in (0, 1, 7, 1001, 86399):
                theirs = otio_time.RationalTime(frames, fps).rescaled_to(other).value
                assert float(tc.at_rate(frames, fps, other)) == pytest.approx(theirs)


def test_every_frame_survives_milliseconds_at_every_kind_of_rate():
    """A format that stores milliseconds (SRT, WebVTT) gives every frame back, rounded or cut to the millisecond."""
    for fps in (23.976, 24, 25, 29.97, 30, 50, 59.94, 60, 119.88, 120):
        for frames in range(0, round(fps) * 86400, 997):
            ms = tc.to_seconds(frames, fps) * 1000
            for kept in (round(ms), int(ms)):
                assert tc.from_seconds(Fraction(kept, 1000), fps) == frames


def test_the_examples_in_the_docstring():
    assert doctest.testmod(tc).failed == 0


def test_every_frame_round_trips_at_rates_opentimelineio_does_not_know():
    for fps in (12, 15, 14.985, 100, 119.88, 120, 150):
        for frames in range(0, round(fps) * 86400, 97):  # one day, then it wraps
            assert tc.to_frames(tc.to_timecode(frames, fps), fps) == frames


def test_non_drop_counting_agrees_with_opentimelineio():
    rates = (23.976, 24, 25, 29.97, 30, 47.952, 48, 50, 59.94, 60)
    for fps in rates:
        rate = tc.exact_rate(fps)
        # up to 24 hours of real time: beyond it OpenTimelineIO wraps early at 1000/1001 rates
        for n in range(0, int(rate * 86400), 97):
            value = otio_time.to_timecode(otio_time.RationalTime(n, rate), rate, False)
            assert tc.to_timecode(n, fps) == value
            assert tc.to_frames(value, fps) == n


def test_any_nine_digits_give_a_timecode_that_exists_above_100_fps():
    for fps, drop in ((119.88, False), (119.88, True), (120, False), (150, False)):
        for n in range(0, 1_000_000_000, 104_729):
            assert tc.problem(tc.typed(f"{n:09d}", fps, drop), fps, drop) is None


def test_frame_numbers_count_from_00_00_00_00_by_default_at_every_rate():
    for fps, drop, value in ((24, False, "00:00:01:05"), (29.97, True, "00:01:00;02"), (120, False, "00:00:01:005")):
        number = tc.to_frames(value, fps, drop)
        assert tc.frame_number(value, fps, drop) == number
        assert tc.from_frame_number(number, fps, drop) == value
