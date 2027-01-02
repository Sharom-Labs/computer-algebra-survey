"""Writes both pages from the problems and the stored results of this edition: index.html (progress) and results.html (every answer).

Each page is one file without outside parts. Needs nothing but Python: no network, and nothing to install.
"""
import json
from collections import Counter
from html import escape

from survey import EDITION, ROOT, SURVEY, edition_hash, load, number as full_number, problems, stored_runs

LABELS = [("right", "Right"), ("partly", "Right in part"), ("wrong", "Wrong"), ("none", "No answer")]
GROUPS = {"right": "right", "wrong": "wrong", **dict.fromkeys(("as asked", "results missing", "condition dropped", "not simplified", "partly answered"), "partly")}
STATES = {"done": "Done", "now": "In work", "next": "Later"}
FIELDS = [("are correct", lambda r: r["correct"] == "yes"), ("are not correct", lambda r: r["correct"] == "no"), ("are not correct, and come without any warning or condition", lambda r: r["correct"] == "no" and not r["claims"]),
          ("leave out results", lambda r: r["complete"] == "some missing"), ("drop a condition", lambda r: r["conditions"] == "dropped"), ("state conditions that are too narrow", lambda r: r["conditions"] == "needlessly narrow"),
          ("say that the system can't do it, or return the question", lambda r: r["outcome"] in ("says it can't", "returned unchanged") and r["correct"] != "yes"), ("stop with an error, a crash, or at a limit", lambda r: r["outcome"] in ("error raised", "crashed", "time limit", "memory limit")),
          ("are about something the system doesn't offer", lambda r: r["outcome"] == "not offered"), ("we can't judge", lambda r: r["correct"] == "undecided")]


def fill(template, out, /, **parts):
    page = (ROOT / "site" / template).read_text()
    for k, v in parts.items():
        page = page.replace("{{" + k + "}}", v)
    (ROOT / "site" / out).write_text(page)


def build():
    sections, records, stored = json.loads((ROOT / "schema/sections.json").read_text()), problems(), []
    for path in stored_runs():
        d = load(path)
        if d["edition_hash"] != edition_hash():
            raise SystemExit(f"{path.name} belongs to other problems, rules, or checker: run it again, or judge it again")
        stored.append(d)
    stored.sort(key=lambda d: (json.loads((ROOT / "systems" / d["system"] / "system.json").read_text())["made_by_us"], d["name"].lower()))
    results_page(sections, records, stored)
    progress_page(sections, records, stored)
    print(f"2 pages: {len(records)} problems, {len(stored)} systems")


def results_page(sections, records, stored):
    answers = {}
    for d in stored:
        for r in d["results"]:
            answers.setdefault(r["id"], {}).setdefault(r["way"], {})[d["system"]] = {**{k: r[k] for k in ("summary", "outcome", "correct", "complete", "conditions", "form", "claims", "notes") if r[k] not in (None, [], {}, "not applicable")}, "group": GROUPS.get(r["summary"], "none"), "answer": r["answer"][:600]}
    systems = [{**{k: d[k] for k in ("system", "name", "version", "build", "machine")}, "dates": sorted({r["date"] for r in d["results"]})} for d in stored]
    kept = ("id", "name", "title", "topic", "secondary_topics", "subtopic", "difficulties", "origin", "origin_kind", "wanted", "text", "approach")
    rows = [{**{k: p[k] for k in kept if k in p}, "number": full_number(p), "reference": p["reference"], "ways": [{"name": w["name"], "text": w["text"], "answers": answers.get(p["id"], {}).get(w["name"], {})} for w in p["ways"]],
             "for": p["source"]["written_for"], "site": p["source"]["site"], "url": p["source"]["url"], "license": p["source"]["license"]} for p in records]
    data = {"edition": EDITION, "trial": SURVEY["trial"], "hash": edition_hash(), "systems": systems, "problems": rows, "sections": sections}
    fill("results.template.html", "results.html", name=SURVEY["name"], data=json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c"))


def progress_page(sections, records, stored):
    plan = json.loads((ROOT / "site/plan.json").read_text())
    counted = {p["id"]: "better" if p["approach"] else p["ways"][0]["name"] for p in records}
    groups = [{r["id"]: GROUPS.get(r["summary"], "none") for r in d["results"] if r["way"] == counted[r["id"]]} for d in stored]
    numbers = {p["id"]: full_number(p) for p in records}
    total, titles, names = len(records), {p["id"]: p["title"] for p in records}, dict(LABELS)

    def cell(group, ids):
        ids = [i for i in ids if i in group]
        if not ids:
            return '<td class="empty">–</td>'
        c = Counter(group[i] for i in ids)
        bar = "".join(f'<i class="{k}" style="flex:{c[k]}"></i>' for k, _ in LABELS if c[k])
        title = ", ".join(f"{label}: {c[k]}" for k, label in LABELS if c[k])
        return f'<td><span class="n">{c["right"]:,} of {len(ids):,} right</span><span class="bar" title="{title}">{bar}</span></td>'

    topics, area = "", None
    for key, t in sections["topics"].items():
        if t["group"] != area:
            area = t["group"]
            inside = [p["id"] for p in records if sections["topics"][p["topic"]]["group"] == area]
            number = f"<td>{len(inside):,}</td>" if inside else '<td class="empty">none yet</td>'
            topics += ("</tbody>" if topics else "") + f'<tbody class="sec"><tr class="area"><th scope="rowgroup"><button aria-expanded="true">{t["number"].split(".")[0]} {area}</button></th><td></td>' + "".join(f'<th>{escape(d["name"])}</th>' for d in stored) + "</tr>"
            topics += f'<tr class="sub"><th scope="row">Subtotal</th>{number}' + "".join(cell(g, inside) for g in groups) + "</tr>"
            if t["number"].startswith("0."):
                topics += "".join(f'<tr class="topic"><th scope="row"><a href="#{k}">{text}</a></th><td class="empty">table</td>' + '<td></td>' * len(stored) + "</tr>" for k, text in (("facts", "Facts about each system"), ("functions", "How many functions there are to choose from")))
        ids = [p["id"] for p in records if p["topic"] == key]
        number = f"<td>{len(ids):,}</td>" if ids else '<td class="empty">none yet</td>'
        if key == "speed" and not ids:
            topics += f'<tr class="topic"><th scope="row" title="{escape(t["meaning"])}">{t["number"]} {t["title"]}</th><td colspan="{1 + len(stored)}" class="empty">empty until every system is timed on a machine that does nothing else</td></tr>'
            continue
        name = f'<button aria-expanded="false" aria-controls="t-{key}">{t["number"]} {t["title"]}</button>' if ids else f'{t["number"]} {t["title"]}'
        topics += f'<tr class="topic"><th scope="row" title="{escape(t["meaning"])}">{name}</th>{number}' + "".join(cell(g, ids) for g in groups) + "</tr>"
        if ids:
            rows = "".join(f'<li><span class="what"><span class="dim">{numbers[i]}</span> <a href="results.html#{numbers[i]}">{escape(titles[i])}</a></span><span>' + "".join(f'<span class="v"><i class="{g[i]}"></i>{escape(d["name"])}: {names[g[i]].lower()}</span>' for d, g in zip(stored, groups) if i in g) + "</span></li>" for i in ids)
            topics += f'<tr id="t-{key}" class="open" hidden><td colspan="{2 + len(stored)}"><ul>{rows}</ul></td></tr>'
    topics += f'</tbody><tbody><tr class="total"><th scope="row">All</th><td>{total:,}</td>' + "".join(cell(g, list(counted)) for g in groups) + "</tr></tbody>"
    fields = "".join(f'<tr><th scope="row">{text}</th>' + "".join(f"<td>{sum(map(test, d['results'])):,} of {len(d['results']):,}</td>" for d in stored) + "</tr>" for text, test in FIELDS)
    origins = ""
    for key, o in sections["origins"].items():
        here = Counter(p.get("origin_kind") for p in records if p["origin"] == key)
        kinds = ", ".join(f"{k}: {here[k]:,}" for k in o["kinds"] if here[k])
        origins += f'<tr><th scope="row">{o["title"]} <span class="dim">{kinds}</span></th><td>{f"{sum(here.values()):,}" if here else "none yet"}</td></tr>'
    kinds = Counter(p["reference"]["kind"] for p in records)
    references = "".join(f'<tr><th scope="row">{text}</th><td>{kinds[k]:,}</td></tr>' for k, text in (("direct", "Checked with the problem itself"), ("derived", "Worked out, or found out where systems differed"), ("Mathematica", "Mathematica\'s answer, and no other system differs")))
    facts = json.loads((ROOT / "site/facts.json").read_text())

    def fact(c):
        return '<td class="empty">–</td>' if c is None else f'<td>{link(c)}</td>'

    def link(c):
        return f'<a href="{escape(c["link"])}">{escape(c["text"])}</a>' if "link" in c else escape(c["text"])

    table = "<thead><tr><th>System</th>" + "".join(f"<th>{c}</th>" for c in facts["columns"]) + "</tr></thead><tbody>" + "".join(f'<tr><th scope="row">{escape(k)}</th>{"".join(map(fact, v))}</tr>' for k, v in facts["systems"].items()) + "</tbody>"
    api = "<thead><tr><th></th>" + "".join(f"<th>{c}</th>" for c in facts["api"]["columns"]) + "</tr></thead><tbody>" + "".join(f'<tr><th scope="row">{k}</th>{"".join(f"<td>{x}</td>" for x in v)}</tr>' for k, v in facts["api"]["rows"]) + "</tbody>"
    by_hand, real = sum(p["converted"] == "by hand" for p in records), sum(p["origin"] == "real-world" for p in records)
    figures = [(f"{total:,}", f"problems of the first {plan['goal']:,}"), (f"{len({p['topic'] for p in records})} of {len(sections['topics'])}", "topics with a problem"), (f"{real:,}", "from questions, messages, notebooks, and scripts"), (f"{total - real:,}", "from tests and textbooks")]
    fill("index.template.html", "index.html", chosen=f"{by_hand:,} problems were picked by hand to try out the method" + (f", and {total - by_hand:,} were drawn at random from collected programs" if total > by_hand else ""),
         figures="".join(f"<div><b>{a}</b><span>{b}</span></div>" for a, b in figures), goal_text=f"{total:,} of {plan['goal']:,} problems", goal_width=f"{min(100, 100 * total / plan['goal']):.1f}",
         legend="".join(f'<span><i class="{k}"></i>{label}</span>' for k, label in LABELS), systems="".join(f'<th scope="col">{escape(d["name"])} <span class="dim">{escape(d["version"])}</span></th>' for d in stored),
         topics=topics, fields=fields, facts=table, facts_read=facts["read"], api=api, api_note=facts["api"]["note"], references=references, origins=origins, milestones="".join(f'<li><span class="s-{s}">{STATES[s]}</span><span>{escape(a)}<small>{escape(b)}</small></span></li>' for s, a, b in plan["milestones"]),
         collections="".join(f'<li style="grid-template-columns:1fr"><span>{escape(a)}<small>{escape(b)}</small></span></li>' for a, b in plan["collections"]), updated=plan["updated"])
