import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace

from apps.amesim.runtime import Pilot, verified_products
from framework.core import BridgeError

START = "    Message: Running Verify in batch mode."
END = "    Message: End batch Verify mode"


def header(i):
    return f"VERIFYING: C:\\Siemens\\AME2604 - Product: Product {i}"


def block(i):
    return [header(i), "Progress: 10%", "...", "PASSED"]


def make(count=88, nl="\n", start=True, end=True, blocks=None):
    lines = ["Siemens Install 9.0-014"]
    lines += [START] if start else []
    for item in blocks if blocks is not None else [block(i) for i in range(count)]:
        lines += item
    lines += [END] if end else []
    return nl.join(lines) + nl


class VerifiedProductsTest(unittest.TestCase):
    def test_valid_logs_return_88(self):
        for nl in ("\n", "\r\n"):
            with self.subTest(nl=repr(nl)):
                self.assertEqual(verified_products(make(nl=nl)), 88)

    def test_malformed_logs_raise(self):
        dup = [block(i) for i in range(87)] + [block(0)]
        extra = [block(i) for i in range(88)]
        extra[5] = extra[5] + ["PASSED"]
        missing = [block(i) for i in range(88)]
        missing[5] = missing[5][:-1]
        failed = [block(i) for i in range(88)]
        failed[7][-1] = "FAILED"
        two_pass = [block(i) for i in range(87)] + [block(87) + ["PASSED"]]
        paired = [block(i) for i in range(86)] + [[header(86), header(87), "PASSED", "PASSED"]]
        early = [block(i) for i in range(88)]
        cases = {
            "no start": make(start=False),
            "no end": make(end=False),
            "early end": make(blocks=early[:40]) + "\n".join(sum(early[40:], [])) + "\n",
            "failed": make(blocks=failed),
            "duplicate": make(blocks=dup),
            "partial 87": make(87),
            "extra passed": make(blocks=extra),
            "missing passed": make(blocks=missing),
            "two pass one product": make(blocks=two_pass),
            "two headers two passes": make(blocks=paired),
            "empty": "",
        }
        for name, text in cases.items():
            with self.subTest(name):
                with self.assertRaises(BridgeError):
                    verified_products(text)


class PilotVerifyTest(unittest.TestCase):
    def run_verify(self, status, text):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "run").mkdir()
            (root / "run/output.txt").write_text(text, encoding="utf-8")
            (root / "AMESim.bat").write_text("", encoding="utf-8")
            result = SimpleNamespace(path=root / "run", exit_code=status,
                                     ok=lambda: status == 0, tail=lambda n: "")
            calls = []
            pilot = Pilot.__new__(Pilot)
            pilot.ame = root
            pilot._installer = lambda action, inputs=None: calls.append(action) or result
            with redirect_stdout(StringIO()):
                pilot.verify()
            return calls

    def test_zero_status_and_valid_log_pass(self):
        self.assertEqual(len(self.run_verify(0, make())), 1)

    def test_nonzero_status_with_valid_log_fails(self):
        with self.assertRaises(BridgeError):
            self.run_verify(1, make())

    def test_zero_status_with_invalid_logs_fail(self):
        for text in (make(87), make(end=False), make(start=False), ""):
            with self.subTest(text=text[:20]):
                with self.assertRaises(BridgeError):
                    self.run_verify(0, text)


if __name__ == "__main__":
    unittest.main()
