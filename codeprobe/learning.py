"""Learning evidence: what the attempts show, and a ranked list of what that suggests practising.

Deliberately rule-based and free of scores. The connected agent makes the final choice.
"""
import json
import time
from collections import Counter
from importlib.resources import files

from . import store
from .store import DAY

TOPICS = json.loads(files(__package__).joinpath("topics.json").read_text())

LEVELS = ["easy", "medium", "hard"]
REPEAT = ("struggling", "due_for_review", "assisted")  # solved before, and worth solving again
ROMAN = dict(enumerate(("II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"), 2))
ORDER = ["struggling", "due_for_review", "assisted", "never_practised", "independent"]


def day(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def originals(ex, exercises):
    """Ids of what a harder version grew out of, nearest first. Ends where an original was deleted."""
    found = []
    while ex.get("harder") and ex["variant_of"] in exercises and ex["variant_of"] not in found:
        found.append(ex["variant_of"])
        ex = exercises[ex["variant_of"]]
    return found


def family(exercise_id, exercises):
    """Ids of one problem in all its worlds: where it began and every harder version from there."""
    def root(i):
        return [i, *originals(exercises[i], exercises)][-1]
    return {i for i in exercises if root(i) == root(exercise_id)}


def numbered(ex, exercises):
    """"Title II" for a harder version of Title, "Title III" for a harder version of that. None for every other exercise.

    It is worked out, not stored: it cannot be wrong, and it never changes because another exercise is added."""
    before = originals(ex, exercises)
    return f"{exercises[before[-1]]['title']} {ROMAN.get(len(before) + 1, len(before) + 1)}" if before else None


def submissions():
    """Graded submissions, oldest first, each marked with whether help was used in the 24 hours before.

    Code that does not load says nothing about the concept, so it does not count."""
    helps = store.help_used()
    rows = [a for a in store.attempts(kind="submit", limit=-1) if a["status"] not in ("running", "interrupted", "load_error")]
    for a in rows:
        a["accepted"] = a["status"] == "accepted"
        a["helped"] = any(h["exercise_id"] == a["exercise_id"] and 0 <= a["created"] - h["at"] < DAY for h in helps)
    return rows[::-1]


def worth(submission):
    return 0 if not submission["accepted"] else 1 if submission["helped"] else 2


def exercise_status(subs):
    if not subs:
        return "new"
    if any(s["accepted"] and not s["helped"] for s in subs):
        return "solved"
    return "solved_with_help" if any(s["accepted"] for s in subs) else "attempted"


def failed_cases(result):
    return [c["name"] for c in (result or {}).get("cases", []) if c["status"] != "pass"]


def evidence(now=None):
    """Per concept of every connected repository and of every published exercise: a status and the facts behind it."""
    now = now or time.time()
    exercises = {e["id"]: e for e in store.exercises()}
    subs, helps = submissions(), store.help_used()
    found, concepts = [], {(r["name"], c["id"]): c for r in store.repos() for c in (r["concept_map"] or {}).get("concepts", [])}
    for e in exercises.values():  # an exercise imported without its repository counts too
        i = e["concepts"][0]
        concepts.setdefault((e["provenance"]["repo"], i), {"id": i, "name": i.replace("-", " ").capitalize(), "importance": 1, "sources": [], "prerequisites": []})
    for (repo, _), c in concepts.items():
        # Only the main concept: a failure does not say which of several ideas was missing.
        tagged = [e for e in exercises.values() if e["concepts"][0] == c["id"] and e["provenance"]["repo"] == repo]
        ids = {e["id"] for e in tagged}
        mine = [s for s in subs if s["exercise_id"] in ids]
        accepted = [s for s in mine if s["accepted"]]
        alone = [s for s in accepted if not s["helped"]]
        # A harder version can add to what the original showed, never take it away: it counts if it went at least as well.
        best_solve = {s["exercise_id"]: worth(s) for s in sorted(accepted, key=worth)}
        counted = [s for s in mine if worth(s) >= max((best_solve.get(i, 0) for i in originals(exercises[s["exercise_id"]], exercises)), default=0)]
        days = len({day(s["created"]) for s in alone})
        # Review gaps double with every separate day of unaided success: 3, 6, 12 ... 60 days.
        due = alone[-1]["created"] + min(3 * 2 ** (days - 1), 60) * DAY if alone else None
        if not mine:
            status = "never_practised"
        elif not counted[-1]["accepted"]:
            status = "struggling"
        elif counted[-1]["helped"]:
            status = "assisted"
        else:
            status = "due_for_review" if now >= due else "independent"
        last_level = LEVELS.index(exercises[counted[-1]["exercise_id"]]["difficulty"]) if mine else 0
        best = max((LEVELS.index(exercises[s["exercise_id"]]["difficulty"]) for s in alone), default=0)
        level = {"never_practised": 0, "assisted": max(last_level - 1, 0), "due_for_review": best, "independent": min(best + 1, 2)}.get(
            status, max(last_level - 1, 0) if sum(not s["accepted"] for s in counted[-3:]) == 3 else last_level)
        found.append({
            "concept": c["id"], "name": c["name"], "repo": repo, "status": status, "no_exercise": c.get("no_exercise"),
            "importance": c["importance"], "places_in_repo": len(c["sources"]), "prerequisites": c["prerequisites"],
            "suggested_difficulty": LEVELS[level],
            "facts": {
                "exercises_available": len(tagged),
                "exercises_tried": len({s["exercise_id"] for s in mine}),
                "submissions": len(mine), "failed_submissions": len(mine) - len(accepted),
                "solved_unaided_on_days": days,
                "hints_used": sum(h["exercise_id"] in ids and h["kind"] == "hint" for h in helps),
                "solutions_revealed": sum(h["exercise_id"] in ids and h["kind"] == "solution" for h in helps),
                "minutes_spent": round(sum(max((s["elapsed_s"] or 0 for s in mine if s["exercise_id"] == i), default=0) for i in ids) / 60),
                "last_practised": day(counted[-1]["created"]) if mine else None,
                "review_due": day(due) if due else None,
                "cases_failed_repeatedly": [n for n, k in Counter(n for s in mine for n in failed_cases(s["result"])).most_common(5) if k > 1],
            },
            "unsolved_exercises": [e["id"] for e in tagged if exercise_status([s for s in subs if s["exercise_id"] == e["id"]]) in ("new", "attempted")],
        })
    return found


def recommend(found):
    """Order concepts by what the evidence suggests. Each entry says why it is there."""
    proven = {(c["repo"], c["concept"]) for c in found if c["status"] in ("independent", "due_for_review")}
    practised = proven | {(c["repo"], c["concept"]) for c in found if c["status"] == "assisted"}
    blocked_by = {(c["repo"], p): c["concept"] for c in found if c["status"] == "struggling" for p in c["prerequisites"] if (c["repo"], p) not in proven}
    ranked = []
    for c in found:
        if c["no_exercise"] and not c["facts"]["exercises_available"]:
            continue
        key, missing = (c["repo"], c["concept"]), [p for p in c["prerequisites"] if (c["repo"], p) not in practised]
        rank = ORDER.index(c["status"])
        why = {
            "struggling": f"The last submission failed ({c['facts']['failed_submissions']} failed so far).",
            "due_for_review": f"Solved unaided, but not since {c['facts']['last_practised']}. Check retention.",
            "assisted": "Solved only with hints or the solution, so independent ability is not shown yet.",
            "never_practised": f"Never practised. Importance {c['importance']} of 3, seen in {c['places_in_repo']} place(s).",
            "independent": f"Solved unaided. Next review {c['facts']['review_due']}.",
        }[c["status"]]
        if key in blocked_by and c["status"] != "struggling":
            rank, why = -1, f"Prerequisite of {blocked_by[key]}, which is failing. {why}"
        elif missing and c["status"] == "never_practised":
            rank, why = ORDER.index("independent") - 0.5, f"{why} Prerequisites without evidence yet: {', '.join(missing)}."
        ranked.append(((rank, -c["importance"], -c["places_in_repo"]), {**c, "why": why}))
    return [c for _, c in sorted(ranked, key=lambda r: r[0])]


def library():
    subs, scores, everything = submissions(), store.mutation_scores(), store.exercises()
    by_id = {e["id"]: e for e in everything}
    names = {t["id"]: t["name"] for t in TOPICS}
    return [{
        "id": e["id"], "title": e["title"], "difficulty": e["difficulty"], "concepts": e["concepts"], "repo": e["provenance"]["repo"],
        "variant_of": e.get("variant_of"), "concurrent": e.get("concurrent", False), "generated_by": e.get("generated_by"),
        "harder": e.get("harder", False), "numbered": numbered(e, by_id), "no_harder": "no_harder" in e, "adds": e.get("adds"), "requirements": len(e.get("requirements", [])), "hidden_cases": len(e["tests"]["hidden"]), "mutants_rejected": scores.get(e["id"]),
        "topics": [{"id": t["id"], "name": names[t["id"]]} for t in e.get("topics", []) if t["id"] in names],
        "task": e.get("task", "write"), "status": exercise_status([s for s in subs if s["exercise_id"] == e["id"]]),
    } for e in everything]


def next_up(exclude=(), now=None):
    """The published exercise to do next, with the reason in words for the learner. None when nothing is new, open or due.

    Concepts come in the order of `recommend`, but levels build on each other: medium after two easy exercises solved,
    hard after two medium ones, and within a topic the easier ones come first. Help makes no difference to that. It is an order, not a gate: nothing is left out."""
    now = now or time.time()
    found, exercises = recommend(evidence(now)), library()
    # A pass now would still count as assisted, and would only test memory.
    just_helped = {s["exercise_id"] for s in submissions() if s["accepted"] and s["helped"] and now - s["created"] < DAY}
    by_id = {e["id"]: e for e in exercises}
    untried = {e["id"] for e in exercises if e["status"] == "new"}
    solved = Counter(e["difficulty"] for e in exercises if e["status"].startswith("solved"))
    earned = 2 if solved["medium"] + solved["hard"] >= 2 else 1 if sum(solved.values()) >= 2 else 0
    options = []

    def topic(e):
        return e["topics"][0]["id"] if e["topics"] else None

    for place, c in enumerate(found):
        repeat = c["status"] in REPEAT
        for e in exercises:
            if e["concepts"][0] != c["concept"] or e["repo"] != c["repo"] or e["id"] in exclude or e["id"] in just_helped:
                continue
            before = by_id.get(e["variant_of"]) if e.get("harder") else None
            if e["status"] in ("new", "attempted") or repeat:
                level = LEVELS.index(e["difficulty"])
                new, too_hard = e["status"] == "new", e["status"] == "new" and level > earned
                # The very first exercise has no overlapping calls and nothing to debug. A variation comes
                # after its original, which it may give away. Within a topic the easier ones come first.
                # Trying the original again, or reviewing it, comes before its harder version.
                later = new and (before and (repeat or not before["status"].startswith("solved")) or not solved and (e["concurrent"] or e["task"] == "fix") or e["variant_of"] in untried
                                 or topic(e) is not None and any(topic(o) == topic(e) and o["id"] in untried and LEVELS.index(o["difficulty"]) < level for o in exercises))
                options.append(((too_hard, bool(later), level if too_hard else place, e["status"] == "solved", level, place), e, c))
    if not options:
        return None
    _, e, c = min(options, key=lambda o: o[0])
    why = {
        "struggling": "Your last submission on this did not pass. Try again, or read a hint first.",
        "due_for_review": f"You last solved this alone on {c['facts']['last_practised']}. See whether it is still there.",
        "assisted": "You got there with help. Now see whether you can do it alone.",
        "never_practised": "New for you.",
        "independent": "You solved a related one alone. This one asks for something more.",
    }[c["status"]]
    if e["status"] == "new" and e.get("harder") and e["variant_of"] in by_id:
        why = f"It continues {by_id[e['variant_of']]['title']}, in a harder world."
    return {"exercise": e, "status": c["status"], "why": why}


def further(ex):
    """Where an exercise can continue: its harder versions, or why an agent found none."""
    return {"harder": [e for e in library() if e["harder"] and e["variant_of"] == ex["id"]], "none": ex.get("no_harder")}


def similar(exercise_id, exercises):
    """Problems with related reasoning. A pair is stored in one of the two exercises and shown at both; `incoming` says that this is the other one."""
    entries, found = {e["id"]: e for e in library()}, {}
    same_problem = family(exercise_id, exercises)
    for e in exercises.values():
        for s in e.get("similar", []):
            other = s["id"] if e["id"] == exercise_id else e["id"] if s["id"] == exercise_id else None
            if other in exercises and other not in same_problem:
                found[other] = {**entries[other], "kind": s["kind"], "why": s["why"], "incoming": other == e["id"]}
    return list(found.values())


def no_harder(exercise_id, reason):
    """Settle that an exercise needs no harder version. Also answers the open request for one, if there is one."""
    if not reason.strip():
        raise store.UserError("Say why: the user reads the reason")
    return {"no_harder_version": exercise_id, "answered_session": store.save_no_harder(exercise_id, reason)}


def coverage(name=None):
    """What each analysed source offers by area, what is still thin, and which code no area claims."""
    found, exercises = [], library()
    for repo in [store.repo(name)] if name else store.repos():
        concept_map = repo["concept_map"]
        if not concept_map:
            continue
        try:
            files = store.code_files(repo["path"], concept_map["commit"]) if repo["path"] else []
        except (store.UserError, OSError):
            files = []  # the repository moved; its library still works
        mine, claimed, topics = [e for e in exercises if e["repo"] == repo["name"]], set(), []
        for t in concept_map.get("topics") or [{"id": None, "name": "All concepts", "domain": "Not sorted into areas", "explored": None, "paths": []}]:
            concepts = [c for c in concept_map["concepts"] if c.get("topic") == t["id"]]
            inside = {f for f in files if any(f == p.rstrip("/") or f.startswith(p.rstrip("/") + "/") for p in t.get("paths", []))}
            claimed |= inside
            topics.append({**t, "code_files": len(inside), "files_cited": len({s["file"] for c in concepts for s in c["sources"] if "file" in s}), "concepts": [
                {**c, "exercises": [e for e in mine if e["concepts"][0] == c["id"]],
                 "also_in": [{"id": e["id"], "title": e["title"]} for e in mine if c["id"] in e["concepts"][1:]]} for c in concepts]})
        unclaimed = Counter("/".join(f.split("/")[:-1][:2]) or "." for f in files if f not in claimed)
        found.append({"repo": repo["name"], "kind": repo["kind"], "commit": concept_map.get("commit"), "references": concept_map.get("references", []), "code_files": len(files), "topics": topics,
                      "unclaimed": dict(unclaimed.most_common()) if concept_map.get("topics") else {}})
    return found


def assign(exercise_id, reason, now=None):
    """Answer the session with an existing exercise, unless the evidence says it teaches nothing now."""
    now = now or time.time()
    ex = store.exercise(exercise_id)
    subs = [s for s in submissions() if s["exercise_id"] == exercise_id]
    write = "Write and publish a new exercise for one of the recommendations instead."
    if any(s["accepted"] for s in subs):
        if not any(c["status"] in REPEAT for c in evidence(now) if (c["repo"], c["concept"]) == (ex["provenance"]["repo"], ex["concepts"][0])):
            raise store.UserError(f"{exercise_id} is already solved and its concept is not due for review. {write}")
    if subs and subs[-1]["helped"] and now - subs[-1]["created"] < DAY:
        raise store.UserError(f"{exercise_id} was solved or tried with help within the last day, so it would only test memory. {write}")
    if subs and not subs[-1]["accepted"] and now - subs[-1]["created"] < DAY:
        raise store.UserError(f"{exercise_id} was failed within the last day, and the user knows that. {write} An easier variation that isolates the failed rule fits well.")
    return {"assigned": exercise_id, "answered_session": store.answer_session(exercise_id, reason)}


def history(exercise_id=None, limit=50):
    return [{
        "id": a["id"], "exercise": a["exercise_id"], "kind": a["kind"], "status": a["status"], "at": time.strftime("%Y-%m-%d %H:%M", time.localtime(a["created"])),
        "minutes": round((a["elapsed_s"] or 0) / 60, 1), "passed": (a["result"] or {}).get("passed"), "total": (a["result"] or {}).get("total"),
        "failed_cases": failed_cases(a["result"]),
    } for a in store.attempts(exercise_id, kind="submit", limit=limit)]


def brief():
    """Everything an agent needs to decide what comes next."""
    repos = store.repos()
    return {
        "session": store.session(),
        "repositories": [{
            "name": r["name"], "kind": r["kind"], "path": r["path"], "head": r.get("head"), "problem": r.get("problem"),
            "needs_analysis": r["concept_map"] is None, "commits_since_analysis": r.get("commits_since_analysis"),
            "areas_not_read_fully": {t["id"]: t["explored"] for t in (r["concept_map"] or {}).get("topics", []) if t["explored"] != "yes"},
        } for r in repos],
        "recommendations": recommend(evidence())[:10],
        "exercises": library(),
        "recent_attempts": history(limit=15),
        "next_step": (
            "Connect a repository first: codeprobe repo <path>" if not repos else
            "Analyse the repositories marked needs_analysis and save a concept map, then ask for the brief again."
            if any(r["concept_map"] is None for r in repos) else
            "Pick a recommendation. If one of its unsolved_exercises fits, assign it. Otherwise read the source of that concept under the "
            "repository's path, then write, validate and publish a new exercise for it. Recommendations come only from concepts somebody has "
            "written down; areas_not_read_fully says where nobody has looked, or not everywhere."
        ),
    }
