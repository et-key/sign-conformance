"""Validate releases and observations offline. Only the manifest sets expectations."""

import argparse, json, hashlib, graphlib, sys
from pathlib import Path
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parent


def read(path):
    return json.loads(Path(path).read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(obj):
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()


SCHEMA = ROOT / "manifest.schema.json"
schema = read(SCHEMA)
manifest_schema = Draft202012Validator(schema)
result_schema = Draft202012Validator(read(ROOT / "result.schema.json"))
defs = schema["$defs"]
value_schema = manifest_schema.evolve(schema=defs["observation"])
refusal_schema = manifest_schema.evolve(
    schema=defs["rule"]["properties"]["expect"]["properties"]["refusal"]
)
pins = read(ROOT / "excerpts.json")


class Invalid(ValueError):
    def __init__(self, code, where=""):
        self.code = code
        super().__init__(f"{code} {where}".strip())


def require(condition, code, where=""):
    if not condition:
        raise Invalid(code, where)


def structure(validator, obj):
    for e in validator.iter_errors(obj):
        raise Invalid("schema", e.json_path + " " + e.validator)


def check_origin(m, o):
    require(o["ref"] in m["provenance_refs"], "unknown-origin-ref")
    require(
        o["generation"] in defs["origin"]["properties"]["generation"]["enum"],
        "generation-enum",
    )
    if o.get("lines"):
        a, b = o["lines"]
        require(o.get("path"), "origin-path-lines-mismatch")
        require(1 <= a <= b, "origin-lines-order")
        require(o.get("excerpt_sha256"), "excerpt-hash-missing")
        key = f"{o.get('blob_sha')}:{a}:{b}"
        if key in pins:
            require(pins[key] == o["excerpt_sha256"], "excerpt-hash-mismatch", key)


def observation(v):
    for field in ["items", "factors"]:
        if field in v:
            require(len(v[field]) >= 2, "empty-or-singleton-observation")
            for child in v[field]:
                observation(child)


def rule_check(m, c, r, ids, relations):
    scope, item, status, decision = (
        r[k] for k in ["scope", "item", "status", "decision"]
    )
    require(scope in m["scopes"], "unknown-scope")
    require(r["coverage"], "coverage-empty")
    require(
        all(
            a in defs["rule"]["properties"]["authority"]["items"]["enum"]
            for a in r["authority"]
        ),
        "authority-enum",
    )
    require(status != "current" or r["authority"], "authority-empty")
    require(
        not ("ruling" in r["authority"] and c["origin"]["generation"] == "synthesized"),
        "authority-origin-mismatch",
    )
    inherit = r.get("inherit_case_origin", False)
    require(not (inherit and r["origins"]), "rule-origin-double")
    require(inherit or r["origins"], "rule-origin-missing")
    for o in r["origins"]:
        check_origin(m, o)
    require(
        (status != "current" or decision == "decided")
        and (status != "not-assessed" or decision == "undecided"),
        "status-decision-matrix",
    )
    if decision == "undecided":
        require("expect" not in r and "relation" not in r, "undecided-with-expect")
        return
    require(item != "notice", "notice-decided")
    require(
        status == "archived" or "expect" in r or "relation" in r,
        "decided-without-expect-or-relation",
    )
    if "relation" in r:
        require("expect" not in r, "grouping-expect-and-relation")
        rel = r["relation"]
        target = rel["case_id"]
        require(target in ids, "relation-case-missing")
        require(target != c["id"], "relation-self-reference")
        require(rel["items"] == ["value"] and item == "grouping", "relation-items")
        relations.setdefault(scope, graphlib.TopologicalSorter()).add(c["id"], target)
    if "expect" in r:
        e = r["expect"]
        require(
            (item == "value" and set(e) == {"values"})
            or (item == "refusal" and set(e) == {"refusal"}),
            "item-expect-shape",
        )
        if item == "value":
            require(e["values"], "empty-values")
            for v in e["values"]:
                observation(v)
        else:
            require(e["refusal"]["line"] <= 1 + c["source"].count("\n"), "refusal-line")


def acyclic(graph, code):
    try:
        graph.prepare()
    except graphlib.CycleError:
        raise Invalid(code) from None


def manifest(m, previous=()):
    # Preserve specific semantic diagnostics even for overlapping schema errors.
    try:
        return check_manifest(m, previous)
    except (KeyError, TypeError, IndexError, AttributeError, ValueError) as err:
        if isinstance(err, Invalid):
            raise
        structure(manifest_schema, m)
        raise Invalid("malformed-manifest") from err


def check_manifest(m, previous):
    require(m["schema_sha256"] == sha(SCHEMA.read_bytes()), "schema-hash-mismatch")
    cases = {c["id"]: c for c in m["cases"]}
    require(len(cases) == len(m["cases"]), "duplicate-case-id")
    require(
        len({c["source"] for c in cases.values()}) == len(cases), "duplicate-source"
    )
    for name, s in m["scopes"].items():
        require(
            sha(canonical({k: v for k, v in s.items() if k != "definition_sha256"}))
            == s["definition_sha256"],
            "definition-hash-mismatch",
            name,
        )
        for o in s.get("authority_origins", []):
            check_origin(m, o)
    for old in previous:
        for c in old["cases"]:
            if c["id"] in cases:
                require(cases[c["id"]]["source"] == c["source"], "case-id-reused")
        for name, s in old["scopes"].items():
            if name in m["scopes"] and s["version"] == m["scopes"][name]["version"]:
                require(s == m["scopes"][name], "scope-version-reused")
    rules = {}
    relations = {}
    replaced = set()
    history = graphlib.TopologicalSorter()
    for id, c in cases.items():
        src = c["source"]
        require(src, "source-empty")
        require("\r" not in src, "source-cr")
        require(not src.endswith("\n"), "source-trailing-newline")
        require(sha(src.encode()) == c["source_sha256"], "source-hash-mismatch", id)
        check_origin(m, c["origin"])
        allowed = {
            "short-excerpt": [
                "extracted",
                "shortened",
                "verbatim",
                "whitespace-adjusted",
            ],
            "ruling-transcription": ["whitespace-adjusted", "verbatim", "extracted"],
            "synthesized": ["synthesized"],
            "bundled": ["verbatim"],
        }
        require(
            c["origin"]["transform"] in allowed[c["copy_tier"]],
            "copy-tier-transform-mismatch",
        )
        for target in c["supersedes"]:
            require(target in cases, "supersedes-missing")
            require(target != id, "supersedes-self-reference")
            history.add(id, target)
            replaced.add(target)
        for r in c["rules"]:
            key = (id, r["scope"], r["item"])
            require(key not in rules, "duplicate-rule")
            rule_check(m, c, r, cases, relations)
            rules[key] = r
    acyclic(history, "supersedes-cycle")
    for graph in relations.values():
        acyclic(graph, "relation-cycle")
    for scope, items in m["required"].items():
        require(scope in m["scopes"], "required-scope-missing")
        seen = set()
        for item in items:
            id = item["case_id"]
            key = (id, scope, item["item"])
            require(key not in seen, "required-duplicate")
            seen.add(key)
            require(id in cases, "required-case-missing")
            require(id not in replaced, "superseded-required")
            require(key in rules, "required-rule-missing")
            r = rules[key]
            require(r["decision"] == "decided", "required-undecided")
            require(r["status"] != "archived", "required-archived")
            require(r["status"] == "current", "required-not-current")
    for g in m["gates"].values():
        require(g["required_scopes"], "gate-scope-empty")
        for scope in g["required_scopes"]:
            require(m["required"].get(scope), "gate-scope-missing")
    structure(manifest_schema, m)
    return {
        s: [
            id
            for id, c in cases.items()
            if not any(
                r["scope"] == s and r["status"] != "not-assessed" for r in c["rules"]
            )
        ]
        for s in m["scopes"]
    }


def result(m, res):
    structure(result_schema, res)
    require(res["manifest_release"] == m["release"], "release")
    require(res["gate"] in m["gates"], "gate")
    scopes = res["scope_definitions"]
    require(
        scopes and set(m["gates"][res["gate"]]["required_scopes"]) <= scopes.keys(),
        "missing-scope",
    )
    for k, v in scopes.items():
        require(
            k in m["scopes"]
            and all(
                m["scopes"][k][f] == v[f] for f in ["version", "definition_sha256"]
            ),
            "scope-definition",
        )
    rep = res["reproducibility"]
    require(rep["status"] != "verified" or not rep["missing"], "reproducibility")
    cases = {c["id"]: c for c in m["cases"]}
    entries = {}
    for e in res["entries"]:
        id = e["case_id"]
        require(id in cases and id not in entries, "unknown-or-duplicate-entry", id)
        require(
            e["source_sha256"] == cases[id]["source_sha256"], "source-hash-mismatch", id
        )
        require((e["outcome"] == "ok") == (e["values"] is not None), "outcome-values")
        for v in e["values"] or []:
            structure(value_schema, v)
        require(
            (e["outcome"] == "refused") == (e.get("refusal") is not None),
            "outcome-refusal",
        )
        if e.get("refusal") is not None:
            structure(refusal_schema, e["refusal"])
            require(
                e["refusal"]["line"] <= cases[id]["source"].count("\n") + 1,
                "refusal-line",
            )
        for field in ["notices", "diagnostics"]:
            for n in e[field] or []:
                require(
                    isinstance(n, dict)
                    and set(n) <= {"reason", "line", "severity", "stage"}
                    and isinstance(n.get("reason"), str)
                    and all(
                        isinstance(x, str) if k != "line" else type(x) == int and x >= 1
                        for k, x in n.items()
                    ),
                    "message-shape",
                )
        entries[id] = e
    return entries


def compare_item(rule, entry, entries):
    if rule["status"] != "current" or rule["decision"] != "decided":
        return "ignore"
    if not entry or entry["outcome"] in ("missing", "unsupported", "error"):
        return "not-passed"
    if "relation" in rule:
        other = entries.get(rule["relation"]["case_id"])
        if not other or other["outcome"] in ("missing", "unsupported", "error"):
            return "not-passed"
        matches = (
            entry["outcome"] == other["outcome"] == "ok"
            and entry["values"] == other["values"]
        )
    else:
        matches = all(entry.get(k) == v for k, v in rule["expect"].items())
    return "pass" if matches else "fail"


def compare(m, res, gate):
    manifest(m)
    require(res.get("gate") == gate, "gate-claim")
    entries = result(m, res)
    rules = {
        (c["id"], r["scope"], r["item"]): r for c in m["cases"] for r in c["rules"]
    }
    g = m["gates"][gate]
    rows = []
    accepted = True
    for scope in g["required_scopes"]:
        for req in m["required"][scope]:
            id = req["case_id"]
            e = entries.get(id)
            rule = rules[id, scope, req["item"]]
            verdict = compare_item(rule, e, entries)
            outcome = e["outcome"] if e else "absent"
            recorded = outcome not in ("absent", "missing")
            if "relation" in rule:
                recorded &= (
                    entries.get(rule["relation"]["case_id"], {}).get(
                        "outcome", "missing"
                    )
                    != "missing"
                )
            accepted &= recorded if g["mode"] == "record" else verdict == "pass"
            rows.append(dict(scope=scope, **req, outcome=outcome, verdict=verdict))
    return dict(mode=g["mode"], accepted=accepted, items=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest")
    parser.add_argument("--previous", action="append", default=[])
    parser.add_argument("--result")
    parser.add_argument("--gate")
    args = parser.parse_args()
    try:
        m = read(args.manifest)
        report = {"not_assessed": manifest(m, [read(p) for p in args.previous])}
        if args.result or args.gate:
            if not (args.gate and args.result):
                parser.error("supply both --result and --gate")
            report.update(compare(m, read(args.result), args.gate))
        print(json.dumps(report, indent=2))
        if not report.get("accepted", True):
            sys.exit(1)
    except (ValueError, OSError) as err:
        sys.exit(str(err))
