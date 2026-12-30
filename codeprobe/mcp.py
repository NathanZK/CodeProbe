"""Optional MCP server: the CLI's operations for agents that prefer tools or have no shell.

MCP over stdio is newline-delimited JSON-RPC; these few methods are all that a tools-only server needs.
"""
import json
import sys
from importlib.resources import files

from . import exercises, learning, sandbox, store

TEXT, EXERCISE = {"type": "string"}, {"type": "object", "description": "An exercise in the format of get_schema."}


def schema(which):
    return exercises.CONCEPTS_SCHEMA if which == "concepts" else exercises.EXERCISE_SCHEMA


# name: (description, properties, required, function)
TOOLS = {
    "get_guide": ("Instructions for analysing a source and writing exercises. Read this first.", {}, [],
                  lambda: files(__package__).joinpath("guide.md").read_text()),
    "get_brief": ("Learning evidence, ranked recommendations, connected repositories and existing exercises.", {}, [], learning.brief),
    "get_history": ("Attempts and results, newest first.", {"exercise_id": TEXT}, [], learning.history),
    "get_schema": ("JSON schema of an exercise or a concept map.", {"which": {"enum": ["exercise", "concepts"]}}, ["which"], schema),
    "get_topics": ("The vocabulary of topics by which learners browse. Exercises name one to four of them.", {}, [], lambda: learning.TOPICS),
    "annotate_exercise": ("Add topics, similar problems, lesson or references to a published exercise. The problem itself does not change.",
                          {"id": TEXT, "notes": {"type": "object", "description": "Any of the keys topics, similar, lesson, references, as in get_schema."}}, ["id", "notes"],
                          lambda id, notes: exercises.annotate(id, notes)),
    "correct_exercise": ("Repair a wrong sentence in a text that opens with the solution. The old wording and the reason stay with the exercise.",
                         {"id": TEXT, "corrections": {"type": "array", "items": {"type": "object", "description": "field (explanation, takeaway or abstraction), was (exact and unique), now, why"}}},
                         ["id", "corrections"], lambda id, corrections: exercises.correct(id, corrections)),
    "get_coverage": ("The library by source and area: concepts, their exercises, unexplored areas and code that no area claims. Includes the concept map.",
                     {"repo": TEXT}, [], lambda repo=None: learning.coverage(repo)),
    "get_commits": ("Commits of a repository, of one file (path), or one commit with its diff (show = hash).",
                    {"repo": TEXT, "path": TEXT, "show": TEXT}, ["repo"], lambda repo, path=None, show=None: store.commits(repo, path, show)),
    "save_concepts": ("Save the concept map of a repository, book, article or topic. Saved concepts that are missing from it stay.", {"concept_map": {"type": "object"}}, ["concept_map"], exercises.save_concepts),
    "validate_exercise": ("Run every check on an exercise without publishing it.", {"exercise": EXERCISE}, ["exercise"],
                          lambda exercise: exercises.validate(exercise)),
    "publish_exercise": ("Validate an exercise and add it to the library. Answers the open practice session.",
                         {"exercise": EXERCISE, "reason": {**TEXT, "description": "Why this exercise now; shown to the user."}},
                         ["exercise", "reason"], lambda exercise, reason: exercises.publish(exercise, reason)),
    "assign_exercise": ("Answer the open practice session with an existing exercise.", {"id": TEXT, "reason": TEXT}, ["id", "reason"],
                        lambda id, reason: learning.assign(id, reason)),
    "no_harder_version": ("Settle that a published exercise needs no harder version, and why. Also answers a request for one.",
                          {"id": TEXT, "reason": {**TEXT, "description": "Why; shown to the user."}}, ["id", "reason"], lambda id, reason: learning.no_harder(id, reason)),
    "export_exercise": ("A published exercise in full, as a model or for a variation.", {"id": TEXT}, ["id"], lambda id: store.exercise(id)),
}


def call(name, arguments):
    if name not in TOOLS:
        raise store.UserError(f"Unknown tool {name!r}")
    _, properties, required, fn = TOOLS[name]
    missing, unknown = set(required) - set(arguments), set(arguments) - set(properties)
    if missing or unknown:
        raise store.UserError(f"Bad arguments. Missing: {sorted(missing)}. Unknown: {sorted(unknown)}")
    return fn(**arguments)


def handle(message):
    method, params = message.get("method"), message.get("params") or {}
    if method == "initialize":
        return {"protocolVersion": params.get("protocolVersion", "2025-06-18"), "capabilities": {"tools": {}},
                "serverInfo": {"name": "codeprobe", "version": "0.1.0"}, "instructions": "Call get_guide first."}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [{"name": n, "description": d, "inputSchema": {"type": "object", "properties": p, "required": r}}
                          for n, (d, p, r, _) in TOOLS.items()]}
    if method == "tools/call":
        try:
            result = call(params.get("name"), params.get("arguments") or {})
        except (store.UserError, sandbox.SandboxError) as e:
            return {"content": [{"type": "text", "text": str(e)}], "isError": True}
        text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)
        return {"content": [{"type": "text", "text": text}]}
    return None


def main():
    for line in sys.stdin:
        reply = {"jsonrpc": "2.0", "id": None}
        try:
            message = json.loads(line)
            if "id" not in message:
                continue  # a notification
            reply["id"] = message["id"]
            result = handle(message)
            reply |= {"result": result} if result is not None else {"error": {"code": -32601, "message": "Method not found"}}
        except (ValueError, TypeError, AttributeError, RecursionError) as e:
            reply["error"] = {"code": -32600, "message": f"Invalid request: {e}"}
        except Exception as e:  # keep serving: one bad call must not disconnect the agent
            reply["error"] = {"code": -32603, "message": f"{type(e).__name__}: {e}"}
        sys.stdout.write(json.dumps(reply) + "\n")
        sys.stdout.flush()
