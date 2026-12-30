"""Command line: the integration point for any agent that can run a shell command."""
import argparse
import json
import sys
from importlib.resources import files
from pathlib import Path

from . import exercises, learning, sandbox, store


def read(path):
    try:
        return exercises.parse(sys.stdin.read() if path == "-" else Path(path).read_text())
    except (OSError, UnicodeDecodeError) as e:
        raise store.UserError(f"Cannot read {path}: {e}") from None


def serve(args):
    from .server import serve
    serve(args.port)


def mcp(args):
    from .mcp import main
    main()


def set_agent(args):
    config = read(args.file)
    if not (isinstance(config.get("name"), str) and isinstance(config.get("command"), list) and config["command"]
            and all(isinstance(a, str) for a in config["command"])):
        raise store.UserError('An agent file looks like {"name": "...", "command": ["program", "...", "{prompt}"]}')
    store.write_atomic(store.home() / "agent.json", json.dumps(config, indent=2))
    return {"agent": config["name"]}


def publish(args):
    if len(args.file) == 1:
        return exercises.publish(read(args.file[0]), args.reason, args.unverified, args.replace)
    if args.replace or args.reason:
        raise store.UserError("--replace and --reason work on one exercise at a time")
    return exercises.add_all([read(f) for f in args.file if Path(f).name != "concepts.map.json"], args.unverified)


def export(args):
    ex = store.exercise(args.id)
    if args.output:
        store.write_atomic(Path(args.output), json.dumps(ex, indent=2, ensure_ascii=False))
        return {"exported": args.id, "to": args.output}
    return ex


def schema(args):
    return exercises.CONCEPTS_SCHEMA if args.which == "concepts" else exercises.EXERCISE_SCHEMA


def main():
    p = argparse.ArgumentParser(prog="codeprobe", description="Practice exercises from your own repositories, books, articles and topics. Output is JSON.")
    sub = p.add_subparsers(required=True, metavar="COMMAND")

    def command(name, fn, help, *arguments):
        c = sub.add_parser(name, help=help, description=help)
        for flags, options in arguments:
            c.add_argument(*flags, **options)
        c.set_defaults(fn=fn)

    def arg(*flags, **options):
        return flags, options

    file = arg("file", help="JSON file, or - for stdin")
    unverified = arg("--unverified", action="store_true", help="accept an exercise whose source is not connected here")
    command("serve", serve, "start the web app", arg("--port", type=int, default=8321))
    command("guide", lambda a: files(__package__).joinpath("guide.md").read_text(), "print the instructions for coding agents")
    command("brief", lambda a: learning.brief(), "what to practise next: evidence, recommendations, repositories, exercises")
    command("history", lambda a: learning.history(a.id, a.limit), "attempts and results, newest first",
            arg("id", nargs="?"), arg("--limit", type=int, default=50))
    command("repo", lambda a: {"connected": store.add_repo(a.path)} if a.path else store.repos(),
            "connect a local git repository, or list connected ones", arg("path", nargs="?"))
    command("commits", lambda a: store.commits(a.repo, a.path, a.show), "read a repository's commits, or one commit with its diff",
            arg("repo", help="name from the brief"), arg("--path", help="only commits that changed this file"), arg("--show", metavar="HASH"))
    command("concepts", lambda a: exercises.save_concepts(read(a.file), a.replace), "save the concept map of a repository, book, article or topic; what is saved already and missing from the file stays", file,
            arg("--replace", action="store_true", help="drop what is missing from the file"))
    command("coverage", lambda a: learning.coverage(a.repo), "the library by source and area: concepts, exercises, what is unexplored",
            arg("repo", nargs="?", help="name from the brief; all sources without it"))
    command("topics", lambda a: learning.TOPICS, "the vocabulary of topics by which learners browse")
    command("annotate", lambda a: exercises.annotate(a.id, read(a.file)), "add topics, similar problems, lesson or references to a published exercise; the problem itself does not change",
            arg("id"), arg("file", help="JSON object with any of these four keys, or - for stdin"))
    command("correct", lambda a: exercises.correct(a.id, read(a.file)), "repair a wrong sentence in the explanation, takeaway or abstraction of a published exercise; the old wording is kept",
            arg("id"), arg("file", help='JSON object with field, was, now and why, or - for stdin'))
    command("schema", schema, "print a JSON schema", arg("which", choices=["exercise", "concepts"]))
    command("validate", lambda a: exercises.validate(read(a.file), a.unverified), "check an exercise without publishing it", file, unverified)
    command("publish", publish, "validate exercises and add them to the library; several files only ever add, and never change a published one",
            arg("file", nargs="+", help="JSON file, or - for stdin"), unverified,
            arg("--reason", help="why this exercise now; shown to the user"),
            arg("--replace", action="store_true", help="overwrite the published exercise with this id; its history stays"))
    command("inbox", lambda a: exercises.import_inbox(), "validate and publish every file in the inbox folder")
    command("assign", lambda a: learning.assign(a.id, a.reason), "answer the open session with an existing exercise", arg("id"), arg("--reason", required=True))
    command("no-harder", lambda a: learning.no_harder(a.id, a.reason), "settle that an exercise needs no harder version, and why", arg("id"),
            arg("--reason", required=True, help="why; shown to the user"))
    command("list", lambda a: learning.library(), "list published exercises")
    command("export", export, "print or write a published exercise, including hidden tests", arg("id"), arg("--output", "-o"))
    command("agent", set_agent, "choose the agent the web app starts; see integrations/", arg("file"))
    command("mcp", mcp, "run the optional MCP server on stdio")

    args = p.parse_args()
    try:
        result = args.fn(args)
    except (store.UserError, sandbox.SandboxError) as e:
        sys.exit(f"error: {e}")
    if result is not None:
        print(result if isinstance(result, str) else json.dumps(result, indent=2, ensure_ascii=False))
    if isinstance(result, dict) and result.get("ok") is False:
        sys.exit(1)
