"""Writes site/index.html, one file without any outside parts, from the problems and the stored results of this edition."""
import json

from survey import EDITION, ROOT, SURVEY, edition_hash, problems, result_files


def build():
    systems, answers = [], {}
    for path in result_files():
        d = json.loads(path.read_text())
        if d["edition_hash"] != edition_hash():
            raise SystemExit(f"{path.name} belongs to other problems, rules, or checker: run it again, or judge it again")
        systems.append({k: d[k] for k in ("system", "name", "version", "build", "machine", "date")})
        for r in d["results"]:
            steps = r["raw"]["steps"]
            seconds = round(sum(s["seconds"] for s in steps), 2) if d["build"] == "release" and "stopped" not in r["raw"] else None
            answers.setdefault(r["id"], {}).setdefault(r["way"], {})[d["system"]] = [r["verdict"], r["answer"][:600], r["why"], seconds]
    kept = ("id", "name", "title", "topic", "subtopic", "difficulties", "asked_by", "origin", "wanted", "text", "approach")
    rows = [{**{k: p[k] for k in kept}, "ways": [{"name": w["name"], "text": w["text"], "answers": answers.get(p["id"], {}).get(w["name"], {})} for w in p["ways"]],
             "for": p["source"]["written_for"], "site": p["source"]["site"], "url": p["source"]["url"], "license": p["source"]["license"]} for p in problems()]
    sections = json.loads((ROOT / "schema/sections.json").read_text())
    data = {"edition": EDITION, "trial": SURVEY["trial"], "hash": edition_hash(), "systems": systems, "problems": rows, "sections": sections}
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    page = (ROOT / "site/template.html").read_text().replace("{{name}}", SURVEY["name"]).replace("{{data}}", text)
    (ROOT / "site/index.html").write_text(page)
    print(f"site/index.html: {len(rows)} problems, {len(systems)} systems")
