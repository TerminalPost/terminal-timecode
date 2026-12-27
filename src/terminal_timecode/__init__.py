"""Timecode and frame numbers, both ways, strictly: one codebase for Terminal's tools.

Plain Python with no dependencies, checked against OpenTimelineIO's `opentime` in the tests. Two rules:
- timecodes that can't exist are refused, such as 00:01:00;00 at 29.97 drop-frame, a number drop-frame skips;
- drop-frame is always stated, never guessed.

Every function here passes every case in `examples.json` (frames both ways, typed text, refused timecodes). Implementations in
other languages keep a copy of that file and must pass it too.

    >>> to_frames("01:00:00:00", 24)
    86400
    >>> to_timecode(17982, 29.97, drop_frame=True)
    '00:10:00;00'
    >>> problem("00:01:00;00", 29.97, drop_frame=True)
    'drop-frame skips this number'
    >>> typed("1:2:3:99", 24)
    '01:02:03:23'
    >>> to_seconds(1, 23.976)
    Fraction(1001, 24000)
    >>> from_seconds(0.042, 23.976)
    1
    >>> to_clock(86400, 23.976, ",")
    '01:00:03,600'
"""

import json
import math
import re
from fractions import Fraction
from importlib import resources

__version__ = "0.10.0"
__all__ = [
    "at_rate",
    "exact_rate",
    "examples",
    "frame_number",
    "from_clock",
    "from_frame_number",
    "from_seconds",
    "problem",
    "skipped_per_minute",
    "to_clock",
    "to_frames",
    "to_seconds",
    "to_timecode",
    "typed",
]

SHAPE = re.compile(r"^(\d\d):(\d\d):(\d\d)([:;])(\d\d\d?)$")
CLOCK = re.compile(r"^(?:(\d{2,}):)?(\d\d):(\d\d)[.,](\d{1,3})$")
FIELDS = re.compile(r"^\D*(\d{1,3})\D+(\d{1,2})\D+(\d{1,2})\D+(\d{1,3})\D*$")


def exact_rate(fps: float) -> float:
    """The exact rate for a nominal one: 23.976 is 24000/1001, 29.97 is 30000/1001, 59.94 is 60000/1001."""
    if math.isfinite(fps):
        whole = round(fps)
        if whole > 0 and abs(fps - whole) < 1e-6:
            return float(whole)
        if whole > 0 and abs(fps - whole * 1000 / 1001) < 0.01:
            return whole * 1000 / 1001
    raise ValueError(f"{fps} fps isn't a frame rate timecode knows")


def _frame_digits(fps: float) -> int:
    """Digits in the frames field: two, three above 100 fps (as ffmpeg writes them; at 100 the frames end at 99)."""
    return 3 if round(fps) > 100 else 2


def _written(h: int, m: int, s: int, f: int, fps: float, drop_frame: bool) -> str:
    """A timecode as it's written: ';' before the frames for drop-frame, three frame digits above 100 fps."""
    return f"{h:02d}:{m:02d}:{s:02d}{';' if drop_frame else ':'}{f:0{_frame_digits(fps)}d}"


def skipped_per_minute(fps: float, drop_frame: bool) -> int:
    """How many frame numbers drop-frame skips each minute: 2 at 29.97, 4 at 59.94, 8 at 119.88, 0 otherwise."""
    whole = round(fps)
    return whole // 15 if drop_frame and whole in (30, 60, 120) and exact_rate(fps) != whole else 0


def problem(value: str, fps: float, drop_frame: bool = False, *, past_midnight: bool = False) -> str | None:
    """Why a timecode can't exist at this rate, or None if it can. Strict: two digits per field (three for the frames
    above 100 fps), ';' exactly when drop-frame, no number drop-frame skips, below 24 hours (100 with
    `past_midnight`). For lenient typing (1:0:0:0, 01000000), see typed()."""
    digits = _frame_digits(fps)
    match = SHAPE.match(value or "")
    if not match or len(match[5]) != digits:
        return "not HH:MM:SS:" + "F" * digits
    h, m, s, f = (int(match[i]) for i in (1, 2, 3, 5))
    skipped = skipped_per_minute(fps, drop_frame)
    if drop_frame and not skipped:
        return "no drop-frame at this rate"
    if (match[4] == ";") != drop_frame:
        return "drop-frame needs ';'" if drop_frame else "';' means drop-frame"
    if (h > 23 and not past_midnight) or m > 59 or s > 59:
        return "hours, minutes or seconds too high"
    if f >= round(fps):
        return "frames too high for this rate"
    if skipped and s == 0 and m % 10 and f < skipped:
        return "drop-frame skips this number"
    return None


def to_frames(value: str, fps: float, drop_frame: bool = False, *, past_midnight: bool = False) -> int:
    """A timecode to its frame number counted from 00:00:00:00. Refuses one that can't exist (ValueError).
    `past_midnight` takes hours from 24 to 99 too, as a count that went on after 23:59:59."""
    why = problem(value, fps, drop_frame, past_midnight=past_midnight)
    if why:
        raise ValueError(f"{value} at {fps} fps: {why}")
    h, m, s, f = (int(part) for part in re.split("[:;]", value))
    minutes = h * 60 + m
    skipped = skipped_per_minute(fps, drop_frame) * (minutes - minutes // 10)  # every minute but each tenth
    return (minutes * 60 + s) * round(exact_rate(fps)) + f - skipped


def to_timecode(frames: int, fps: float, drop_frame: bool = False, *, past_midnight: bool = False) -> str:
    """A frame number counted from 00:00:00:00 to its timecode. At 24 hours it starts again at 00:00:00:00, or with
    `past_midnight` goes on to 24:00:00:00, up to 99 hours. Refuses negative frames."""
    if drop_frame and not skipped_per_minute(fps, drop_frame):
        raise ValueError(f"{fps} fps has no drop-frame timecode")
    if frames < 0:
        raise ValueError("frame numbers start at 0")
    whole = round(exact_rate(fps))
    skipped = skipped_per_minute(fps, drop_frame)
    # Add the numbers drop-frame skipped so far: in every ten minutes, nine minutes skip. Then count plainly.
    ten_minutes = whole * 600 - 9 * skipped
    if not past_midnight:
        frames %= ten_minutes * 144
    elif frames >= ten_minutes * 600:
        raise ValueError(f"frame {frames} at {fps} fps is past 99 hours, and timecode has two digits for them")
    tens, rest = divmod(frames, ten_minutes)
    minutes_skipped = max(0, rest - skipped) // (whole * 60 - skipped)  # the first of the ten skips nothing
    number = tens * whole * 600 + rest + minutes_skipped * skipped
    seconds, f = divmod(number, whole)
    return _written(seconds // 3600, seconds // 60 % 60, seconds % 60, f, fps, drop_frame)


def typed(text: str, fps: float, drop_frame: bool = False) -> str:
    """What someone typed or pasted, as the nearest timecode that exists at this rate. Four fields with any
    separators (1:0:0:0, 01;00;00;00), or digits alone, filled from the left (0100 is 01:00:00:00; only the first
    eight count, nine above 100 fps, where frames take three). Then clamped: hours to 23, minutes and seconds to
    59, frames below the rate, and a number drop-frame skips moves up to the first that exists. The separator follows
    `drop_frame`, not the text. Refuses text without a digit (ValueError)."""
    skipped = skipped_per_minute(fps, drop_frame)
    if drop_frame and not skipped:
        raise ValueError(f"{fps} fps has no drop-frame timecode")
    width = _frame_digits(fps)
    fields = FIELDS.match(text or "")
    if fields:
        *hms, frames = fields.groups()
        digits = "".join(part.zfill(2)[-2:] for part in hms) + frames.zfill(width)[-width:]
    else:
        digits = re.sub(r"\D", "", text or "")[: 6 + width].ljust(6 + width, "0")
        if not re.search(r"\d", text or ""):
            raise ValueError(f"{text!r} has no digits")
    h, m, s, f = int(digits[0:2]), int(digits[2:4]), int(digits[4:6]), int(digits[6:])
    h, m, s, f = min(h, 23), min(m, 59), min(s, 59), min(f, round(exact_rate(fps)) - 1)
    if skipped and s == 0 and m % 10 and f < skipped:
        f = skipped
    return _written(h, m, s, f, fps, drop_frame)


def frame_number(
    value: str, fps: float, drop_frame: bool = False, start: str | None = None, start_number: int = 0
) -> int:
    """A timecode's frame number, counting `start` as frame `start_number` (VFX: a reel's first frame as 1001). The
    default counts from 00:00:00:00, as Resolve and scanners' DPX numbering do. Refuses a number below 0."""
    start = start or to_timecode(0, fps, drop_frame)
    number = to_frames(value, fps, drop_frame) - to_frames(start, fps, drop_frame) + start_number
    if number < 0:
        raise ValueError(f"{value} comes before frame 0 when {start} is frame {start_number}")
    return number


def from_frame_number(
    number: int, fps: float, drop_frame: bool = False, start: str | None = None, start_number: int = 0
) -> str:
    """The timecode of a frame number, counting `start` as frame `start_number` (the reverse of frame_number)."""
    start = start or to_timecode(0, fps, drop_frame)
    if number < 0:
        raise ValueError("frame numbers start at 0")
    frames = to_frames(start, fps, drop_frame) + number - start_number
    if frames < 0:
        raise ValueError(f"frame {number} comes before 00:00:00:00 when {start} is frame {start_number}")
    return to_timecode(frames, fps, drop_frame)


def _exact_fraction(fps: float) -> Fraction:
    """exact_rate() as an exact fraction: 23.976 is 24000/1001, not the nearest float."""
    rate = exact_rate(fps)
    return Fraction(round(rate)) if rate.is_integer() else Fraction(round(fps) * 1000, 1001)


def to_seconds(frames: int, fps: float) -> Fraction:
    """The exact real time a frame starts at, counted from 00:00:00:00 (frame 1 at 23.976 is 1001/24000 s). Real time
    is the same with or without drop-frame, which only changes how frames are labelled. Refuses negative frames."""
    if frames < 0:
        raise ValueError("frame numbers start at 0")
    return frames / _exact_fraction(fps)


def from_seconds(seconds: Fraction | float, fps: float) -> int:
    """The nearest frame to a real time counted from 00:00:00:00, as formats that store seconds or milliseconds give
    it; exactly half a frame rounds up, to the later frame. Floats are taken at their exact value: pass a Fraction
    (Fraction(1001, 1000) for 1001 ms) where that matters. Refuses a time before 00:00:00:00."""
    if seconds < 0:
        raise ValueError(f"{seconds} s is before 00:00:00:00")
    return math.floor(Fraction(seconds) * _exact_fraction(fps) + Fraction(1, 2))


def at_rate(frames: int, fps: float, other_fps: float) -> Fraction:
    """The exact count that lasts as long at another rate: 100 frames at 24 are 104 1/6 at 25. Not rounded: whether
    part of a frame counts is for the caller to say (`math.floor`, `math.ceil`). Refuses negative frames."""
    return to_seconds(frames, fps) * _exact_fraction(other_fps)


def to_clock(frames: int, fps: float, decimal_mark: str = ".") -> str:
    """The time a frame starts at as a clock time, HH:MM:SS, the decimal mark and milliseconds (`01:00:03,600`), to
    the nearest millisecond; exactly half a millisecond rounds up. Hours past 99 take more digits: no wrapping."""
    ms = math.floor(to_seconds(frames, fps) * 1000 + Fraction(1, 2))
    seconds, ms = divmod(ms, 1000)
    return f"{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}{decimal_mark}{ms:03d}"


def from_clock(text: str) -> Fraction:
    """Clock text as exact seconds: `HH:MM:SS.mmm`, hours optional (`MM:SS.mmm`), `.` or `,` before one to three
    decimal digits (`00:00:01,5` is 1.5 s). Refuses anything else, and minutes or seconds above 59 (ValueError)."""
    match = CLOCK.match(text or "")
    if not match:
        raise ValueError(f"{text!r} isn't a clock time: [HH:]MM:SS.mmm")
    hours, minutes, seconds, decimals = match.groups()
    if int(minutes) > 59 or int(seconds) > 59:
        raise ValueError(f"{text}: minutes or seconds too high")
    return (int(hours or 0) * 60 + int(minutes)) * 60 + int(seconds) + Fraction(int(decimals), 10 ** len(decimals))


def examples() -> dict:
    """The shared examples (`examples.json`): "frames", "typed", "pasted" and "refused" cases, with an "about" text."""
    return json.loads(resources.files(__package__).joinpath("examples.json").read_text(encoding="utf-8"))
