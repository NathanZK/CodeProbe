"""Learning evidence: what the attempts show, and a ranked list of what that suggests practising.

Deliberately rule-based and free of scores. The connected agent makes the final choice.
"""
import time
from collections import Counter

from . import store
from .store import DAY

LEVELS = ["easy", "medium", "hard"]
ORDER = ["struggling", "due_for_review", "assisted", "never_practised", "independent"]


def day(ts):
    return time.strftime("%Y-%m-%d", time.localtime(ts))


def submissions():
    """Graded submissions, oldest first, each marked with whether help was used in the 24 hours before.

    Code that does not load says nothing about the concept, so it does not count."""
    helps = store.help_used()
    rows = [a for a in store.attempts(kind="submit", limit=-1) if a["status"] not in ("running", "interrupted", "load_error")]
    for a in rows:
        a["accepted"] = a["status"] == "accepted"
        a["helped"] = any(h["exercise_id"] == a["exercise_id"] and 0 <= a["created"] - h["at"] < DAY for h in helps)
    return rows[::-1]


def exercise_status(subs):
    if not subs:
        return "new"
    if any(s["accepted"] and not s["helped"] for s in subs):
        return "solved"
    return "solved_with_help" if any(s["accepted"] for s in subs) else "attempted"


def failed_cases(result):
    return [c["name"] for c in (result or {}).get("cases", []) if c["status"] != "pass"]


def evidence(now=None):
    """Per concept of every connected repository: a status and the facts behind it."""
    now = now or time.time()
    exercises = {e["id"]: e for e in store.exercises()}
    subs, helps = submissions(), store.help_used()
    found = []
    for repo in store.repos():
        for c in (repo["concept_map"] or {}).get("concepts", []):
            tagged = [e for e in exercises.values() if c["id"] in e["concepts"]]
            ids = {e["id"] for e in tagged}
            mine = [s for s in subs if s["exercise_id"] in ids]
            accepted = [s for s in mine if s["accepted"]]
            alone = [s for s in accepted if not s["helped"]]
            days = len({day(s["created"]) for s in alone})
            # Review gaps double with every separate day of unaided success: 3, 6, 12 ... 60 days.
            due = alone[-1]["created"] + min(3 * 2 ** (days - 1), 60) * DAY if alone else None
            if not mine:
                status = "never_practised"
            elif not mine[-1]["accepted"]:
                status = "struggling"
            elif mine[-1]["helped"]:
                status = "assisted"
            else:
                status = "due_for_review" if now >= due else "independent"
            last_level = LEVELS.index(exercises[mine[-1]["exercise_id"]]["difficulty"]) if mine else 0
            best = max((LEVELS.index(exercises[s["exercise_id"]]["difficulty"]) for s in alone), default=0)
            level = {"never_practised": 0, "assisted": last_level, "due_for_review": best, "independent": min(best + 1, 2)}.get(
                status, max(last_level - 1, 0) if sum(not s["accepted"] for s in mine[-3:]) == 3 else last_level)
            found.append({
                "concept": c["id"], "name": c["name"], "repo": repo["name"], "status": status,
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
                    "last_practised": day(mine[-1]["created"]) if mine else None,
                    "review_due": day(due) if due else None,
                    "cases_failed_repeatedly": [n for n, k in Counter(n for s in mine for n in failed_cases(s["result"])).most_common(5) if k > 1],
                },
                "unsolved_exercises": [e["id"] for e in tagged if exercise_status([s for s in subs if s["exercise_id"] == e["id"]]) in ("new", "attempted")],
            })
    return found


def recommend(found):
    """Order concepts by what the evidence suggests. Each entry says why it is there."""
    status = {c["concept"]: c["status"] for c in found}
    proven = {c for c, s in status.items() if s in ("independent", "due_for_review")}
    blocked_by = {p: c["concept"] for c in found if c["status"] == "struggling" for p in c["prerequisites"] if p not in proven}
    ranked = []
    for c in found:
        missing = [p for p in c["prerequisites"] if p not in proven]
        rank = ORDER.index(c["status"])
        why = {
            "struggling": f"The last submission failed ({c['facts']['failed_submissions']} failed so far).",
            "due_for_review": f"Solved unaided, but not since {c['facts']['last_practised']}. Check retention.",
            "assisted": "Solved only with hints or the solution, so independent ability is not shown yet.",
            "never_practised": f"Never practised. Importance {c['importance']} of 3, seen in {c['places_in_repo']} place(s).",
            "independent": f"Solved unaided. Next review {c['facts']['review_due']}; a harder variation would stretch it.",
        }[c["status"]]
        if c["concept"] in blocked_by and c["status"] != "struggling":
            rank, why = -1, f"Prerequisite of {blocked_by[c['concept']]}, which is failing. {why}"
        elif missing and c["status"] == "never_practised":
            rank, why = ORDER.index("independent") - 0.5, f"{why} Prerequisites without evidence yet: {', '.join(missing)}."
        ranked.append(((rank, -c["importance"], -c["places_in_repo"]), {**c, "why": why}))
    return [c for _, c in sorted(ranked, key=lambda r: r[0])]


def library():
    subs = submissions()
    return [{
        "id": e["id"], "title": e["title"], "difficulty": e["difficulty"], "concepts": e["concepts"], "repo": e["provenance"]["repo"],
        "variant_of": e.get("variant_of"), "concurrent": e.get("concurrent", False), "generated_by": e.get("generated_by"),
        "status": exercise_status([s for s in subs if s["exercise_id"] == e["id"]]),
    } for e in store.exercises()]


def assign(exercise_id, reason, now=None):
    """Answer the session with an existing exercise, unless the evidence says it teaches nothing now."""
    now = now or time.time()
    ex = store.exercise(exercise_id)
    subs = [s for s in submissions() if s["exercise_id"] == exercise_id]
    write = "Write and publish a new exercise for one of the recommendations instead."
    if any(s["accepted"] for s in subs):
        if not any(c["status"] in ("due_for_review", "assisted") for c in evidence(now) if c["concept"] in ex["concepts"]):
            raise store.UserError(f"{exercise_id} is already solved and none of its concepts is due for review. {write}")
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
            "name": r["name"], "path": r["path"], "head": r.get("head"), "problem": r.get("problem"),
            "needs_analysis": r["concept_map"] is None, "commits_since_analysis": r.get("commits_since_analysis"),
        } for r in repos],
        "recommendations": recommend(evidence())[:10],
        "exercises": library(),
        "recent_attempts": history(limit=15),
        "next_step": (
            "Connect a repository first: codeprobe repo <path>" if not repos else
            "Analyse the repositories marked needs_analysis and save a concept map, then ask for the brief again."
            if any(r["concept_map"] is None for r in repos) else
            "Pick a recommendation. If one of its unsolved_exercises fits, assign it. Otherwise read the source of that concept under the "
            "repository's path, then write, validate and publish a new exercise for it."
        ),
    }
