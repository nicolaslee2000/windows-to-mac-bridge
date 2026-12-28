import unittest

from framework.frames import Packet, packets, summary, select, decode


def build(seq, factor=1, split=10, pid=944):
    pairs = [pair for pair in seq for _ in range(factor)]
    return [Packet(pid, (i+split)//factor, tuple(pairs[i:i+split]), 12., 50., "")
            for i in range(0, len(pairs), split)]


class Frames(unittest.TestCase):
    def test_native_frames(self):
        data = [(16.67, 9.0)]*50
        decoded, details = decode(build(data))
        self.assertEqual(decoded, data)
        self.assertEqual(details["samples_per_frame"], 1)

    def test_duplicate_pairs_across_lines_are_not_duplicate_physical_frames(self):
        data = [(16.67, 5.)]*26 + [(183., 6.)] + [(16.67, 5.)]*28
        decoded, details = decode(build(data, 2, split=11))
        self.assertEqual(decoded, data)
        self.assertEqual(details["samples_per_frame"], 2)
        self.assertEqual(summary(decoded)["above_50ms"], 1)

    def test_bad_pair_is_not_silently_counted(self):
        data = build([(i+1, 1.) for i in range(60)], 2)
        p = data[4]
        data[4] = Packet(p.pid, p.counter, p.pairs[:-1] + ((123, 1.),), 1, 2, "")
        with self.assertRaises(ValueError):
            decode(data)

    def test_select_process_and_reject_private_log(self):
        logs = ["2026-12-27 02:10:21.110 wine[124:1] metal-HUD: 10,20,30,16.67,5.75",
                "2026-12-27 02:10:21.120 wine[177:3] metal-HUD: 12,20,30<private>"]
        self.assertEqual(list(packets(logs, 124))[0].pairs, ((16.67, 5.75),))
        with self.assertRaisesRegex(ValueError, "private"):
            list(packets(logs))

    def test_no_blending_multiple_surfaces_or_restarted_counters(self):
        data = [(15., 4.)]*60
        for owner in [944, 217]:
            with self.assertRaises(ValueError):
                decode(build(data) + build(data, pid=owner))

    def test_incomplete_sample_and_nonfinite_data(self):
        for tail in ["10,20,40,7", "10,20,40,nan,4", "10,20,40,0,1", "10,20,40,10,-1"]:
            with self.assertRaises(ValueError):
                list(packets(["metal-HUD: " + tail]))
        data = [(20, 15)]*100
        self.assertEqual(len(select(data, 1, 1)), 50)
        with self.assertRaises(ValueError):
            select(data, 1, 2)

    def test_frame_weighting_and_tail(self):
        record = summary([(10, 4)]*99 + [(100, 8)])
        self.assertAlmostEqual(record["fps"], 100000/1090, 3)
        self.assertEqual(record["low_1pct_fps"], 10)
        self.assertEqual(record["p99_ms"], 10)
        self.assertEqual(record["above_50ms"], 1)


if __name__ == "__main__":
    unittest.main()
