"""Writes both pages from the problems and the stored results of this edition: index.html (progress) and results.html (every answer).

Both hold only counts. The problems and answers are in topics/, one file per topic, which a page loads when a reader opens the topic. These
are scripts and not JSON, because a page opened from a folder may load only those. Needs nothing but Python: no network, and nothing to install.
"""
import hashlib
import json
import re
from collections import Counter
from html import escape

from survey import EDITION, RESULTS, ROOT, SURVEY, edition_hash, load, number as full_number, problems, stored_runs

LABELS = [("right", "Right"), ("partly", "Right in part"), ("wrong", "Wrong"), ("none", "No answer")]
GROUPS = {"right": "right", "wrong": "wrong", **dict.fromkeys(("as asked", "loses accuracy", "results missing", "condition dropped", "not simplified", "partly answered"), "partly")}
GAP, UNCONFIRMED, UNSETTLED = "not supported yet", "not confirmed yet", "not settled"  # by the survey: neither right nor wrong
OPEN = [("wait", "not run yet"), ("gap", GAP), ("check", "perhaps wrong"), ("unsettled", "not settled")]  # ours, not the system's: the part of the bar for what is unknown
SHORT = {"wait": "not run", "gap": "unsupported", "check": "perhaps wrong", "unsettled": "not settled"}
SHOWN = ("mathematica", "sympy", "bela", "verin", "maxima", "fricas")  # the systems that both pages show at first; a reader can choose others
SETS = [("all", "all"), ("random", "drawn at random"), ("chosen", "picked by hand")]  # only the second can say something about success rates
STATES = {"done": "Done", "now": "In work", "next": "Later"}
FIELDS = [("are correct", lambda r: r["correct"] == "yes"), ("are not correct", lambda r: r["correct"] == "no"), ("are not correct, and come without any warning or condition", lambda r: r["correct"] == "no" and not r["claims"] and compiles(r)),
          ("lose accuracy by rounding", lambda r: bool(r["notes"].get("accuracy_why"))), ("leave out results", lambda r: r["complete"] == "some missing"), ("drop a condition", lambda r: r["conditions"] == "dropped"), ("state conditions that are too narrow", lambda r: r["conditions"] == "needlessly narrow"),
          ("say that the system can't do it, or return the question", lambda r: r["outcome"] in ("says it can't", "returned unchanged") and r["correct"] != "yes"), ("stop with an error, a crash, or at a limit", lambda r: r["outcome"] in ("error raised", "crashed", "time limit", "memory limit")),
          ("are about something the system doesn't offer", lambda r: r["outcome"] == "not offered")]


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
    stored.sort(key=lambda d: (json.loads((ROOT / "systems" / d["system"] / "system.json").read_text())["made_by_us"], d["system"] != "mathematica", d["name"].lower()))
    files = topic_files(sections, records, stored)
    results_page(sections, records, stored, files)
    progress_page(sections, records, stored, files)
    print(f"2 pages: {len(records)} problems, {len(stored)} systems")


def shown(stored):
    """What both pages start with: the systems of SHOWN that have results, or all if there are none of them."""
    return [d["system"] for d in stored if d["system"] in SHOWN] or [d["system"] for d in stored]


def state(r):
    """Where a stored answer belongs: one of LABELS or OPEN."""
    return {GAP: "gap", UNCONFIRMED: "check", UNSETTLED: "unsettled"}.get(r["summary"]) or GROUPS.get(r["summary"], "none")


def languages(p):
    """{way: language} if the ways of a problem ask for code in several languages. These are different questions, so that each one counts."""
    asked = {w["name"]: w["steps"][-1].get("language") for w in p["ways"]}
    return asked if len(asked) > 1 and all(asked.values()) else {}


def compiles(r):
    return not r["notes"].get("correct_why", "").startswith("doesn't compile")


def all_languages(rows):
    """(state, the row that decides it) for the answers of one system in several languages; see RULES.md, "Code in several languages"."""
    offered = [r for r in rows if r["outcome"] != "not offered"]
    of = lambda *states: next((r for r in offered if state(r) in states), None)
    if not offered:
        return "none", rows[0]
    if r := next((r for r in offered if state(r) == "wrong" and compiles(r)), None):
        return "wrong", r
    for unknown in ("check", "gap"):
        if r := of(unknown):
            return unknown, r
    if all(state(r) == "right" for r in offered):
        return "right", offered[0]
    return ("partly" if of("right", "partly") else "none"), of("wrong") or of("none") or of("partly")


def language_notes(p, rows):
    """What a reader has to know about the languages that aren't simply right, such as "Rust: doesn't compile"."""
    groups = {}
    for way, name in languages(p).items():
        if r := rows.get((p["id"], way)):
            groups.setdefault(r["summary"] if compiles(r) else "doesn't compile", []).append(name)
    return "; ".join(f"{', '.join(names[:-1]) + (', and ' if len(names) > 2 else ' and ') + names[-1] if len(names) > 1 else names[0]}: {what}" for what, names in groups.items() if what != "right")


def standing(records, d):
    """Each problem once for a system: {id: (state, row)}. The plain question counts, not the author's clumsy way; a second way
    from the documentation counts if it is right. Code is asked for in several languages, and all of them count."""
    rows, out = {(r["id"], r["way"]): r for r in d["results"]}, {}
    for p in records:
        if p["check"]["method"] == "agreement":  # nobody knows the right answer yet, so that it counts for no system
            r = rows.get((p["id"], p["ways"][0]["name"]))
            out[p["id"]] = ("unsettled" if r else "wait", r)
            continue
        if languages(p):
            have = [rows[p["id"], way] for way in languages(p) if (p["id"], way) in rows]
            out[p["id"]] = all_languages(have) if len(have) == len(languages(p)) else ("wait", None)
            continue
        names = [w["name"] for w in p["ways"] if w["name"] != "documented"]
        plain = "better" if "better" in names else names[-1 if p["approach"] else 0]  # the clearer way stands last
        r, other = rows.get((p["id"], plain)), rows.get((p["id"], "documented"))
        r = other if other and state(other) == "right" else r
        out[p["id"]] = (state(r) if r else "wait", r)
    return out


def asked(raw):
    """The exact call, so that a reader can repeat it, and what else was asked."""
    call = "; ".join(s["call"] for s in raw["steps"] if "call" in s)
    return {**({"call": call[:1500]} if call else {}), **({"also": [{**x, "call": x["call"][:1500]} for x in raw["also_asked"]]} if raw.get("also_asked") else {})}


def topic_files(sections, records, stored):
    """Writes topics/TOPIC.js with everything about its problems, and clumsy.js with those asked in two ways. Returns {name: hash}, which the
    pages add to the address, so that a browser keeps what didn't change."""
    folder, files = ROOT / "site/topics", {}
    folder.mkdir(exist_ok=True)
    rows = results(records, stored)
    groups = {key: [r for r in rows if r["topic"] == key] for key in sections["topics"]}
    groups["clumsy"] = [r for r in rows if {"author", "better"} <= {w["name"] for w in r["ways"]}]
    for name, some in groups.items():
        if some:
            text = f"loaded({json.dumps(name)},[\n" + ",\n".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in some) + "\n])\n"
            files[name] = hashlib.sha256(text.encode()).hexdigest()[:10]
            (folder / f"{name}.js").write_text(text)
    for old in folder.glob("*.js"):
        if old.stem not in files:
            old.unlink()
    return files


def counted(records, stands):
    """[[topic, origin, "random" or "chosen", number of problems, {system: {state: number}}], ...]"""
    table = {}
    for p in records:
        table.setdefault((p["topic"], p["origin"], "chosen" if p["drawn"] == "chosen" else "random"), []).append(p["id"])
    return [[*k, len(ids), {s: dict(Counter(x[i][0] for i in ids)) for s, x in stands.items()}] for k, ids in table.items()]


def ranges(records):
    """{topic: [[first id, how many follow each other], ...]}, to find the topic of a number."""
    out = {}
    for p in records:
        some = out.setdefault(p["topic"], [])
        if some and sum(some[-1]) == p["id"]:
            some[-1][1] += 1
        else:
            some.append([p["id"], 1])
    return out


def repeated(confirmed, key):
    """The call and numbers of an answer that was repeated by hand, or those of the one with the same cause."""
    entry = confirmed.get(key)
    return {**confirmed[entry["like"]], "like": entry["like"].split()[0]} if entry and "like" in entry else entry


def about_the_symbols(p):
    """What every system is told about the symbols, for a reader: "n: positive, integer"."""
    words = {}
    for name, facts in p["symbols"].items():
        domain = facts.get("domain", "complex")
        said = [x for x in (facts.get("sign"), {"natural": "integer, at least 0", "complex": None}.get(domain, domain)) if x]
        said = ["positive"] if said == ["positive", "real"] else ["negative"] if said == ["negative", "real"] else said
        if said:
            words.setdefault(", ".join(said), []).append(name)
    return "; ".join(f"{', '.join(names)}: {said}" for said, names in words.items())


def results(records, stored):
    answers, confirmed = {}, json.loads((RESULTS / "confirmed.json").read_text())
    for d in stored:
        for r in d["results"]:
            answers.setdefault(r["id"], {}).setdefault(r["way"], {})[d["system"]] = {**{k: r[k] for k in ("summary", "outcome", "correct", "complete", "conditions", "form", "claims", "notes") if r[k] not in (None, [], {}, "not applicable")}, "group": state(r), "answer": r["answer"][:600], **asked(r["raw"]), **({"confirmed": c} if r["summary"] in ("wrong", "loses accuracy") and (c := repeated(confirmed.get(d["system"], {}), f"{r['id']} {r['way']}")) else {})}
    stands = {d["system"]: standing(records, d) for d in stored}
    each = {d["system"]: {(r["id"], r["way"]): r for r in d["results"]} for d in stored}
    kept = ("id", "name", "title", "topic", "secondary_topics", "subtopic", "difficulties", "origin", "origin_kind", "wanted", "text", "approach", "drawn", "author_answer")
    return [{**{k: p[k] for k in kept if k in p}, "number": full_number(p), **({"symbols": about} if (about := about_the_symbols(p)) else {}), **({"notes": n} if (n := re.sub(r" *Level: \w+\.", "", p.get("notes", "")).strip()) else {}), "reference": p["reference"], "stands": {s: x[p["id"]][0] for s, x in stands.items()}, **({"languages": {s: language_notes(p, x) for s, x in each.items()}} if languages(p) else {}), "ways": [{"name": w["name"], "text": w["text"], "answers": answers.get(p["id"], {}).get(w["name"], {})} for w in p["ways"]],
             "for": p["source"]["written_for"], "site": p["source"]["site"], "url": p["source"]["url"], "license": p["source"]["license"]} for p in records]


def results_page(sections, records, stored, files):
    systems = [{**{k: d[k] for k in ("system", "name", "version", "build", "machine")}, "dates": sorted({r["date"] for r in d["results"]})} for d in stored]
    stands = {d["system"]: standing(records, d) for d in stored}
    two = [p["id"] for p in records if {"author", "better"} <= {w["name"] for w in p["ways"]}]
    ways = {}
    for d in stored:
        rows = {(r["id"], r["way"]): r for r in d["results"]}
        for name in ("author", "better"):
            ways.setdefault(name, {})[d["system"]] = dict(Counter(state(rows[i, name]) if (i, name) in rows else "wait" for i in two))
    data = {"edition": EDITION, "trial": SURVEY["trial"], "hash": edition_hash(), "systems": systems, "shown": shown(stored), "total": len(records), "counts": counted(records, stands), "clumsy": {"n": len(two), "ways": ways},
            "ranges": ranges(records), "files": files, "sets": SETS, "sections": sections}
    fill("results.template.html", "results.html", name=SURVEY["name"], data=json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c"))


def gap_of(r):
    """What we would have to build, without the details of the one problem."""
    why = r["notes"].get("outcome_why", "") if r["outcome"] == GAP else r["notes"].get("correct_why", "")
    why = why.removeprefix("not supported yet: ").removeprefix("not offered: ")
    if "can't read the answer" in why or why.startswith("Unreadable"):
        return "An answer that we can't read: its text"
    if r["outcome"] == GAP:
        return ("No call in our adapter: " if not why.startswith("can't read") else "An answer that we can't read: ") + why.removeprefix("can't read ")
    why = why.split(": ")[0] + ": " + why.split(": ")[1].split("(")[0] if why.startswith(("checker: ", "can't evaluate")) and ": " in why else re.sub(r" at \w+ = .*| at .*=.*", "", why)
    return "The checker can't decide: " + why[:110]


def progress_page(sections, records, stored, files):
    plan = json.loads((ROOT / "site/plan.json").read_text())
    stands = [standing(records, d) for d in stored]
    numbers = {p["id"]: full_number(p) for p in records}
    quick = json.loads((ROOT / "site/assessments.json").read_text())
    questions = {t["topic"]: t for t in quick["topics"]}
    points = [p for p in records if p["topic"] not in questions]  # the problems of the others are the evidence for the answers in words
    total = len(records)

    def each(make, tag="td"):
        """One cell for each system, marked with it, so that the page can show some systems and hide others."""
        return "".join(f'<{tag} data-s="{d["system"]}"' + make(d, s) + f"</{tag}>" for d, s in zip(stored, stands))

    def cell(stand, ids):
        """Every system's number is out of all problems of the row, so that the numbers of a row can be compared."""
        if not ids:
            return ' class="empty">–'
        c = Counter(stand[i][0] for i in ids)
        title = ", ".join(f"{label.lower()}: {c[k]}" for k, label in LABELS + OPEN if c[k])
        bar = "".join(f'<i class="{k}" style="flex:{c[k]}"></i>' for k, _ in LABELS if c[k])
        unknown = sum(c[k] for k, _ in OPEN)
        bar += f'<i class="unknown" style="flex:{unknown}"></i>' if unknown else ""
        rest = ", ".join(f"{c[k]:,} {SHORT[k]}" for k, _ in OPEN if c[k])
        return f'><span class="n">{c["right"]:,} of {len(ids):,} right</span><span class="bar" title="{title}">{bar}</span>{f'<small class="dim">({rest})</small>' if rest else ""}'

    def assessed(key, system):
        """(the answer in words, or None; the entry)"""
        q, a = questions[key], quick["systems"].get(system, {}).get(key) or {}
        return next((x for x in q["answers"] if x["key"] == a.get("answer")), None), a

    def words(key, system):
        x, a = assessed(key, system)
        text = x["text"] if x else questions[key].get("not_yet", "Not assessed yet")
        line = a.get("line") or ""
        return f' class="{"say" if x else "say empty"}"><span>{escape(text)}</span>' + (f'<small class="dim">{escape(line)}</small>' if line.rstrip(".") != text else "")

    def behind(key):
        """The question, the possible answers with their rules, and what each answer rests on."""
        q = questions[key]
        given = {x["key"]: [d for d in stored if (assessed(key, d["system"])[0] or {}).get("key") == x["key"]] for x in q["answers"]}
        rules = "".join(f'<li class="rule"><span><strong>{escape(x["text"])}</strong>{"".join(f' <span class="dim" data-s="{d["system"]}">({escape(d["name"])})</span>' for d in given[x["key"]])}</span><span>{escape(x["rule"])} <span class="dim">{escape(x["why"])}</span></span></li>' for x in q["answers"])
        out = f'<p class="ask">{escape(q["question"])}</p><p class="dim">The answer comes from this list, by these rules. The highest one whose rule is met applies.' + (f' {escape(q["measured"])}' if "measured" in q else "") + (f' {escape(q["counts"])}' if "counts" in q else "") + (f' The kinds: {escape(", ".join(q["kinds"]))}.' if "kinds" in q else "") + f"</p><ul>{rules}</ul>"
        for d in stored:
            x, a = assessed(key, d["system"])
            if not a.get("link") and not a.get("problems") and not a.get("measured"):
                continue
            seen = ", ".join(f'<a href="results.html#{numbers[i]}">{numbers[i]}</a>' for i in a.get("problems", []))
            out += f'<p data-s="{d["system"]}"><strong>{escape(d["name"])}</strong>: ' + (f'{escape(a["measured"])} ' if a.get("measured") else "") + (f'<a href="{escape(a["link"])}">Documentation</a>' if a.get("link") else "") + (f'{"; problems" if a.get("link") else "Problems"} {seen}' if seen else "") + ".</p>"
        return out

    topics, area = "", None
    for key, t in sections["topics"].items():
        if t["group"] != area:
            area = t["group"]
            inside = [p["id"] for p in points if sections["topics"][p["topic"]]["group"] == area]
            apart = [v["number"] for k, v in sections["topics"].items() if v["group"] == area and k in questions]
            number = f"<td>{len(inside):,}</td>" if inside else '<td class="empty">none yet</td>'
            topics += ("</tbody>" if topics else "") + f'<tbody class="sec"><tr class="area"><th scope="rowgroup"><button aria-expanded="true">{t["number"].split(".")[0]} {area}</button></th><td></td>' + each(lambda d, s: f'>{escape(d["name"])}', "th") + "</tr>"
            topics += f'<tr class="sub" data-row="area {t["number"].split(".")[0]}"><th scope="row">Subtotal{f'<small class="dim">without {apart[0]} to {apart[-1]}, which are assessed in words</small>' if apart else ""}</th>{number}' + each(lambda d, s: cell(s, inside)) + "</tr>"
            if t["number"].startswith("0."):
                topics += "".join(f'<tr class="topic"><th scope="row"><a href="#{k}">{text}</a></th><td class="empty">table</td>' + each(lambda d, s: ">") + "</tr>" for k, text in (("facts", "Facts about each system"), ("functions", "How many functions there are to choose from")))
        ids = [p["id"] for p in records if p["topic"] == key]
        number = f"<td>{len(ids):,}</td>" if ids else '<td class="empty">none yet</td>'
        name = f'<button aria-expanded="false" aria-controls="t-{key}">{t["number"]} {t["title"]}</button>' if ids else f'{t["number"]} {t["title"]}'
        if key in questions:
            number = '<td class="empty">in words</td>'
        topics += f'<tr class="topic" data-row="{key}"><th scope="row" title="{escape(t["meaning"])}">{name}</th>{number}' + each(lambda d, s: words(key, d["system"]) if key in questions else cell(s, ids)) + "</tr>"
        if ids:
            topics += f'<tr id="t-{key}" class="open" hidden><td colspan="{2 + len(shown(stored))}">{behind(key) + "<p>The problems behind it:</p>" if key in questions else ""}<ul data-topic="{key}"></ul></td></tr>'
    topics += "</tbody><tbody>"
    for key, label in (("random", "All drawn at random"), ("chosen", "All picked by hand"), ("all", "All")):
        ids = [p["id"] for p in points if key == "all" or (p["drawn"] == "chosen") == (key == "chosen")]
        if ids:
            topics += f'<tr class="total" data-set="{key}"><th scope="row">{label}{f'<small class="dim">without the topics in words</small>' if questions else ""}</th><td>{len(ids):,}</td>' + each(lambda d, s: cell(s, ids)) + "</tr>"
    topics += "</tbody>"
    judged = {d["system"]: [s[p["id"]][1] for p in points if s[p["id"]][0] in dict(LABELS)] for d, s in zip(stored, stands)}
    fields = "".join(f'<tr><th scope="row">{text}</th>' + each(lambda d, s: f">{sum(map(test, judged[d["system"]])):,} of {len(points):,}") + "</tr>" for text, test in FIELDS)
    fields += '<tr><th scope="row" class="dim">(unknown: not run yet, or the survey can\'t test them yet)</th>' + each(lambda d, s: f' class="dim">({len(points) - len(judged[d["system"]]):,} of {len(points):,})') + "</tr>"
    origins = ""
    for key, o in sections["origins"].items():
        here = Counter(p.get("origin_kind") for p in records if p["origin"] == key)
        kinds = ", ".join(f"{k}: {here[k]:,}" for k in o["kinds"] if here[k])
        origins += f'<tr><th scope="row">{o["title"]} <span class="dim">{kinds}</span></th><td>{f"{sum(here.values()):,}" if here else "none yet"}</td></tr>'
    compared = next(({i for i, (k, _) in s.items() if k in dict(LABELS)} for d, s in zip(stored, stands) if d["system"] == "mathematica"), set())
    kinds = Counter("to be run" if p["reference"]["kind"] == "Mathematica" and p["id"] not in compared else p["reference"]["kind"] for p in records)
    references = "".join(f'<tr><th scope="row">{text}</th><td>{kinds[k]:,}</td></tr>' for k, text in (("direct", "Checked with the problem itself"), ("derived", "Worked out, or found out where systems differed"), ("Mathematica", "Mathematica\'s answer, and no other system differs"), ("agreement", "Independent systems agree, and no system differs"), ("open", "Not settled: nobody knows the right answer yet"), ("to be run", "To be compared with Mathematica, which has not run yet; until then, our own expectation")))
    doubtful = {d["name"]: sum(r["summary"] == UNCONFIRMED for r in d["results"]) for d in stored}
    n_doubtful = sum(doubtful.values())
    unconfirmed = f'<p><strong>{n_doubtful:,} more {'answer' if n_doubtful == 1 else 'answers'} may be wrong</strong> ({", ".join(f"{escape(k)}: {n:,}" for k, n in doubtful.items() if n)}). Our checker says so, but nobody has repeated {'it' if n_doubtful == 1 else 'them'} by hand yet. In the table it says "perhaps wrong", in the purple part.</p>' if any(doubtful.values()) else ""
    reasons = {}
    for d in stored:
        for r in d["results"]:
            if r["summary"] == GAP:
                reasons.setdefault((d["system"], d["name"], gap_of(r)), []).append(numbers[r["id"]])
    several = sorted(reasons.items(), key=lambda x: (-len(set(x[1])), x[0]))
    gap_rows = "".join(f'<tr data-s="{system}"><th scope="row">{escape(name)}</th><td>{escape(why)}</td><td>{len(set(ids)):,}</td><td>' + ", ".join(f'<a href="results.html#{i}">{i}</a>' for i in sorted(set(ids))[:6]) + (" and more" if len(set(ids)) > 6 else "") + "</td></tr>"
                       for (system, name, why), ids in several[:40])
    if len(several) > 40:
        gap_rows += f'<tr><th scope="row" class="dim">all systems</th><td class="dim">{len(several) - 40:,} further gaps, each with fewer problems</td><td>{len({i for _, ids in several[40:] for i in ids}):,}</td><td></td></tr>'
    facts = json.loads((ROOT / "site/facts.json").read_text())

    for d in stored:  # said once: where a topic has an answer in words, the table of facts points to it
        for column, key in (("Uses several cores", "parallelism"), ("Larger than memory", "expression-size")):
            if d["name"] in facts["systems"] and key in questions:
                facts["systems"][d["name"]][facts["columns"].index(column)] = {"text": f'see {sections["topics"][key]["number"]}', "link": "#topics"}

    def fact(c):
        return '<td class="empty">–</td>' if c is None else f'<td>{link(c)}</td>'

    def link(c):
        return f'<a href="{escape(c["link"])}">{escape(c["text"])}</a>' if "link" in c else escape(c["text"])

    table = "<thead><tr><th>System</th>" + "".join(f"<th>{c}</th>" for c in facts["columns"]) + "</tr></thead><tbody>" + "".join(f'<tr><th scope="row">{escape(k)}</th>{"".join(map(fact, v))}</tr>' for k, v in facts["systems"].items()) + "</tbody>"
    api = "<thead><tr><th></th>" + "".join(f"<th>{c}</th>" for c in facts["api"]["columns"]) + "</tr></thead><tbody>" + "".join(f'<tr><th scope="row">{k}</th>{"".join(f"<td>{x}</td>" for x in v)}</tr>' for k, v in facts["api"]["rows"]) + "</tbody>"
    real = sum(p["origin"] == "real-world" for p in records)
    filled = Counter(p["topic"] for p in records)
    dozen, topics_all = sum(n >= 12 for n in filled.values()), len(sections["topics"])
    drawn = sum(p["drawn"] != "chosen" for p in records)
    figures = [(f"{total:,}", "problems so far"), (f"{drawn:,}", "of them drawn at random"), (f"{dozen} of {topics_all}", f"topics with at least a dozen problems; {len(filled)} have one or more"), (f"{real:,}", "from questions, messages, notebooks, and scripts"), (f"{total - real:,}", "from tests and textbooks")]
    easy = sum(10000 <= p["id"] <= 10480 for p in records)
    fill("index.template.html", "index.html", chosen=f"{total - drawn:,} problems were picked by hand, often because they are hard or instructive, and {drawn:,} were drawn at random from collected programs. Only the drawn ones can say something about success rates. {easy:,} of them (10000 to 10480) are easier than what people bring, because they were drawn only from problems whose answer our converter could work out",
         data=json.dumps({"counts": counted(records, {d["system"]: s for d, s in zip(stored, stands)}), "files": files, "words": sorted(questions), "labels": LABELS + OPEN, "short": SHORT, "names": {d["system"]: d["name"] for d in stored}}, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c"),
         sets="".join(f'<label><input type="radio" name="set" value="{k}"{" checked" if k == "all" else ""}> {label}</label>' for k, label in SETS),
         figures="".join(f"<div><b>{a}</b><span>{b}</span></div>" for a, b in figures), goal_text=f"{dozen} of {topics_all} topics have at least a dozen problems", goal_width=f"{100 * dozen / topics_all:.1f}",
         legend="".join(f'<span><i class="{k}"></i>{label}</span>' for k, label in [*LABELS, ("unknown", "Unknown: not run yet, the survey can't test it yet, or not settled")]), systems=each(lambda d, s: f' scope="col">{escape(d["name"])} <span class="dim">{escape(d["version"])}</span>', "th"),
         choose="".join(f'<label><input type="checkbox" value="{d["system"]}"{" checked" if d["system"] in shown(stored) else ""}> {escape(d["name"])}</label>' for d in stored), columns=str(len(shown(stored))), hide=",".join(f'[data-s="{d["system"]}"]' for d in stored if d["system"] not in shown(stored)) or "[data-s='']",
         topics=topics, unconfirmed=unconfirmed, fields=fields, gaps=gap_rows or '<tr><td colspan="4">none</td></tr>', facts=table, facts_read=facts["read"], api=api, api_note=facts["api"]["note"], references=references, origins=origins, milestones="".join(f'<li><span class="s-{s}">{STATES[s]}</span><span>{escape(a)}<small>{escape(b)}</small></span></li>' for s, a, b in plan["milestones"]),
         collections="".join(f'<li style="grid-template-columns:1fr"><span>{escape(a)}<small>{escape(b)}</small></span></li>' for a, b in plan["collections"]), updated=plan["updated"])
