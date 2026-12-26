import unittest
from copy import deepcopy
from conformance import (
    ROOT,
    Invalid,
    read,
    sha,
    manifest,
    result,
    compare,
    compare_item,
)

TEST = ROOT / "tests"
suite = read(TEST / "mutation-cases.json")
base = ROOT / suite["base"]
example = read(base)
release = read(ROOT / "releases/2026-12-26-cross-v1.json")


def mutate(case):
    m = deepcopy(example)
    for op in case["operations"]:
        node = m
        for k in op["path"][:-1]:
            node = node[k]
        k = op["path"][-1]
        if op["op"] == "remove":
            del node[k]
        elif isinstance(node, list) and k == len(node):
            node.append(op["value"])
        else:
            node[k] = op["value"]
    return m


def fixture(m):
    return dict(
        kind="result",
        run_id="fixture",
        manifest_release=m["release"],
        gate="sign-c-cross-v1",
        scope_definitions={
            k: {f: s[f] for f in ("version", "definition_sha256")}
            for k, s in m["scopes"].items()
        },
        runner=dict(name="fixture", revision="test", adapter_revision="test"),
        environment={},
        reproducibility=dict(status="unverified", missing=["runtime"]),
        entries=[
            dict(
                case_id=c["id"],
                source_sha256=c["source_sha256"],
                outcome="ok",
                values=deepcopy(c["rules"][0]["expect"]["values"]),
                notices=[],
                diagnostics=[],
            )
            for c in m["cases"]
            if "expect" in c["rules"][0]
        ],
    )


class Validation(unittest.TestCase):
    def test_releases(self):
        manifest(example)
        manifest(release, [example])
        self.assertEqual(len(release["required"]["cross-v1"]), 16)
        self.assertEqual(len(release["cases"]), 24)
        self.assertTrue(
            compare(release, fixture(release), "sign-c-cross-v1")["accepted"]
        )

    def test_manifest_mutations(self):
        self.assertEqual(sha(base.read_bytes()), suite["base_sha256"])
        self.assertEqual((len(suite["cases"]), len(suite["positive_cases"])), (49, 4))
        for case in suite["cases"]:
            with self.subTest(id=case["id"]):
                with self.assertRaises(Invalid) as ctx:
                    manifest(mutate(case))
                self.assertIn(ctx.exception.code, case["allowed_error_codes"])
        for case in suite["positive_cases"]:
            with self.subTest(id=case["id"]):
                manifest(mutate(case))

    def test_result_and_comparator(self):
        for kind, n in [("result", 7), ("comparator", 8)]:
            cases = read(TEST / (kind + "-mutation-cases.json"))["cases"]
            self.assertEqual(len(cases), n)
            for case in cases:
                with self.subTest(id=case["id"]):
                    try:
                        actual = self.trial(case["id"])
                    except Invalid:
                        actual = "reject"
                    self.assertEqual(actual, case["expected"].split("-or-")[0])

    def trial(self, id):
        m = deepcopy(example)
        r = fixture(m)
        e = r["entries"][0]
        rule = m["cases"][0]["rules"][0]
        if id == "R01":
            r["gate"] = "unknown"
        elif id == "R02":
            r["scope_definitions"] = {}
        elif id == "R03":
            r["reproducibility"]["status"] = "verified"
        elif id in ["R04", "CMP07"]:
            e["values"] = None
        elif id == "R05":
            e["notices"] = [123, {}]
        elif id == "R06":
            e.update(outcome="refused", values=None, refusal={"arbitrary": 1})
        elif id in ["R07", "CMP06"]:
            e["case_id"] = "unknown"
        elif id == "CMP05":
            r["scope_definitions"]["cross-v1"]["definition_sha256"] = "0" * 64
        elif id == "CMP01":
            rule["expect"]["values"].append({"type": "unit"})
            e["values"] = list(reversed(rule["expect"]["values"]))
        elif id == "CMP02":
            c = m["cases"][-1]
            rule = c["rules"][0]
            rule.update(
                status="current",
                decision="decided",
                expect=dict(refusal=dict(stage="read", reason="void-written", line=2)),
            )
            m["required"]["cross-v1"][0] = dict(case_id=c["id"], item="refusal")
            e.update(
                case_id=c["id"],
                source_sha256=c["source_sha256"],
                values=None,
                outcome="refused",
                refusal=dict(stage="read", reason="void-written", line=1),
            )
        elif id == "CMP03":
            r["entries"].pop(0)
        elif id == "CMP04":
            rule["status"] = "archived"
            e["values"] = []
            return compare_item(rule, e, {})
        elif id == "CMP08":
            e.update(values=None, outcome="missing")
            a = compare(m, r, r["gate"])["items"][0]["verdict"]
            e.update(values=[], outcome="ok")
            b = compare(m, r, r["gate"])["items"][0]["verdict"]
            self.assertEqual((a, b), ("not-passed", "fail"))
            return "distinct"
        else:
            self.fail(id)
        return compare(m, r, r["gate"])["items"][0]["verdict"]

    def test_gate(self):
        r = fixture(example)
        for outcome in ("unsupported", "error", "missing"):
            r["entries"][0].update(outcome=outcome, values=None)
            r["gate"] = "alpha1-gate"
            self.assertEqual(
                compare(example, r, r["gate"])["accepted"], outcome != "missing"
            )
            with self.assertRaises(Invalid):
                compare(example, r, "sign-c-cross-v1")
            r["gate"] = "sign-c-cross-v1"
            self.assertFalse(compare(example, r, r["gate"])["accepted"])

    def test_history(self):
        for field in ["source", "scope"]:
            old = deepcopy(example)
            if field == "source":
                old["cases"][0]["source"] = "changed"
            else:
                old["scopes"]["cross-v1"]["definition"] = "changed"
            with self.assertRaises(Invalid):
                manifest(release, [old])
