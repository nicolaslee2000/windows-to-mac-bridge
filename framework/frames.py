"""Parse process-scoped Metal HUD output and measure display intervals in ms."""
from dataclasses import dataclass
import math
import re
import statistics


@dataclass(frozen=True)
class Packet:
    pid: int
    counter: int
    pairs: tuple
    graphics_mb: float
    process_mb: float
    timestamp: str


def packets(lines, pid=None):
    """Only keep numeric fields from Apple's individual frame log messages."""
    for line in lines:
        if "metal-HUD:" not in line:
            continue
        prefix, _, values = line.partition("metal-HUD:")
        match = re.search(r"\[(\d+):\d+\]\s*$", prefix)
        owner = int(match[1]) if match else 0
        if pid is not None and owner != pid:
            continue
        if "<private>" in values:
            raise ValueError("Individual samples are private in the unified log. Use the app's own output.")
        values = values.strip().split(",")
        if len(values) < 5 or len(values) % 2 == 0:
            raise ValueError("Incomplete HUD packet. Close the game or copy a complete line.")
        nums = list(map(float, values[1:]))
        if not all(math.isfinite(x) and x >= 0 for x in nums):
            raise ValueError("Invalid HUD value.")
        pairs = tuple(zip(nums[2::2], nums[3::2]))
        if any(ms <= 0 for ms, _ in pairs):
            raise ValueError("A zero presentation interval makes this sample ambiguous.")
        yield Packet(owner, int(values[0]), pairs, nums[0], nums[1], prefix[:23].strip())


def decode(batch, *, presentation_only=False):
    """Detect the duplicate-pair layout observed on macOS 26.6.2.

    Compare samples across packet boundaries. Each physical entry has two
    identical (present, GPU) tuples on this host. Adjacent *real* equal frames
    are common, so general deduplication (e.g. groupby) would bias results.
    """
    batch = list(batch)
    if len(batch) < 3 or len({p.pid for p in batch}) != 1:
        raise ValueError("Need three or more complete packets from exactly one process. Select --pid.")
    if any(b.counter <= a.counter for a, b in zip(batch, batch[1:])):
        raise ValueError("Counter restarted or multiple surfaces interleave. Select one contiguous segment.")
    raw = [pair for p in batch for pair in p.pairs]
    span = batch[-1].counter - batch[0].counter
    ratio = (len(raw) - len(batch[0].pairs)) / span
    factor = 1
    offset = 0
    if 1.80 < ratio < 2.20:
        factor = 2
        for offset in (0, 1):
            if all(raw[i] == raw[i+1] for i in range(offset, len(raw)-1, 2)):
                break
        else:
            raise ValueError("Two samples per counter but inconsistent pairing. No FPS inferred.")
    elif not 0.9 < ratio < 1.1:
        raise ValueError("Incomplete or unexpected Metal HUD layout. No FPS inferred.")
    errors = [abs((b.counter - a.counter) - len(b.pairs) / factor)
              for a, b in zip(batch, batch[1:])]
    deficit = span - (len(raw)-len(batch[0].pairs))/factor
    diverged = max(errors) > 5 or abs(deficit) > max(5, span*0.015)
    if diverged and not (presentation_only and factor == 2 and 0 <= deficit <= span*.095):
        raise ValueError("Sample count and frame counters diverged. Inspect possible logging gaps.")
    end = len(raw) - (len(raw)-offset) % factor
    frames = raw[offset:end:factor]
    meta = {"pid": batch[0].pid, "first_log": batch[0].timestamp, "last_log": batch[-1].timestamp,
            "packets": len(batch), "samples_per_frame": factor,
            "trimmed_boundary_samples": len(raw) - len(frames)*factor,
            "counter_delta": span, "counter_surplus": deficit,
            "counter_check": "diagnostic only" if diverged else "passed",
            "max_counter_discrepancy": max(errors),
            "peak_graphics_mb": max(p.graphics_mb for p in batch),
            "peak_process_mb": max(p.process_mb for p in batch)}
    return frames, meta


def select(frames, start=0, duration=None):
    """Include whole frames whose endpoints fall within a requested interval."""
    if start < 0 or not math.isfinite(start) or (duration is not None and
                                                 (duration <= 0 or not math.isfinite(duration))):
        raise ValueError("Choose a nonnegative start and positive duration.")
    end = start + duration if duration is not None else math.inf
    time_ms = 0
    segment = []
    for interval, gpu in frames:
        time_ms += interval
        if start * 1000 < time_ms <= end * 1000:
            segment.append((interval, gpu))
    if duration is not None and time_ms + 0.001 < end*1000:
        raise ValueError(f"Only {time_ms/1000:.3f}s captured. The selected interval is incomplete.")
    if not segment:
        raise ValueError("No complete frames in the selected interval.")
    return segment


def summary(frames):
    if not frames:
        raise ValueError("No frames.")
    times = sorted(x for x, _ in frames)
    n = len(times)
    worst = times[-math.ceil(n/100):]
    r = lambda x: round(x, 3)
    return {"frames": n, "seconds": r(math.fsum(times)/1000),
            "fps": r(1000/statistics.fmean(times)),
            "low_1pct_fps": r(1000/statistics.fmean(worst)),
            "median_ms": r(statistics.median(times)), "p99_ms": times[math.ceil(0.99*n)-1],
            "worst_ms": times[-1], "above_33_33ms": sum(x>1000/30 for x in times),
            "above_50ms": sum(x>50 for x in times),
            "median_gpu_ms": r(statistics.median(g for _, g in frames))}


def calibration(frames):
    # Trim startup and the cadence switch. Only the controlled presentation
    # test has this pattern. Never apply this calibration as a game score.
    slow = summary(select(frames, 1, 3))
    fast = summary(select(frames, 6, 3))
    transition = summary(select(frames, 4, 2))
    ok = (28.5 <= slow["fps"] <= 31.5 and 57 <= fast["fps"] <= 63 and
          140 < transition["worst_ms"] < 280 and
          sum(t > 120 for t, _ in select(frames, 4, 2)) == 1)
    return {"target_30_fps": slow["fps"], "target_60_fps": fast["fps"],
            "intentional_pause_ms": transition["worst_ms"], "passed": ok}
