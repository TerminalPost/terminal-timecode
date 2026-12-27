# terminal-timecode

Timecode and frame numbers, both ways, strictly. Plain Python with no dependencies, and two rules:

- **Timecodes that can't exist are refused.** `00:01:00;00` at 29.97 drop-frame (a number drop-frame skips), frame
  24 at 24 fps, `;` at a non-drop rate, 24 hours or more: `problem()` says why, `to_frames()` raises `ValueError`.
- **Drop-frame is always stated, never guessed.**

The tests check the counting against [OpenTimelineIO](https://opentimeline.io)'s `opentime`, which isn't needed
to use the package.

```python
from fractions import Fraction

import terminal_timecode as tc

tc.to_frames("01:00:00:00", 23.976)  # 86400 (23.976 counts as 24)
tc.to_timecode(17982, 29.97, drop_frame=True)  # '00:10:00;00'
tc.problem("00:01:00;00", 29.97, drop_frame=True)  # 'drop-frame skips this number'
tc.frame_number("01:00:01:00", 24, start="01:00:00:00", start_number=1001)  # 1025 (VFX numbering)
tc.typed("1:2:3:99", 24)  # '01:02:03:23' (typed or pasted text, clamped to a timecode that exists)
tc.to_seconds(1, 23.976)  # Fraction(1001, 24000), the exact real time a frame starts at
tc.from_seconds(Fraction(42, 1000), 23.976)  # 1, the nearest frame to 42 ms (exactly half a frame rounds up)
tc.at_rate(100, 24, 25)  # Fraction(625, 6), the count that lasts as long at 25, not rounded
tc.to_clock(86400, 23.976, ",")  # '01:00:03,600', a frame as a clock time (SRT, WebVTT)
tc.from_clock("00:03.600")  # Fraction(18, 5), clock text as seconds
```

Frame numbers count from 00:00:00:00. Rates: any whole number, and its 1000/1001 variant (23.976, 29.97, 59.94,
119.88...). Timecode counts at the whole rate (12, 15, 100, 120, 150 too), and drop-frame skips numbers. Frames take
two digits, three above 100 fps, as ffmpeg writes them (`00:00:00:005` at 120 fps). Drop-frame exists at
29.97, 59.94 and 119.88 only.

After `23:59:59:23` the count starts again at `00:00:00:00`. With `past_midnight=True`, `to_timecode()`, `to_frames()` and
`problem()` go on to `24:00:00:00` instead, up to 99 hours: `to_timecode(2073840, 24, past_midnight=True)` is `24:00:10:00`.

## The shared examples

`src/terminal_timecode/examples.json` (also `terminal_timecode.examples()`) lists worked cases: frames ↔ timecode,
seconds and clock times, counts at another rate, typed and pasted text and what it becomes, and timecodes that must be
refused. It's the contract for every timecode implementation in Terminal's tools: this package and the ones in other
languages each run it, and their copies are checked against this one.

## Install and test

```
pip install "terminal-timecode @ https://github.com/TerminalPost/terminal-timecode/archive/refs/tags/v0.10.0.tar.gz"
pip install -e ".[test]" && pytest
```

MIT licence. Made at [Terminal](https://terminalmx.com), Mexico City.
