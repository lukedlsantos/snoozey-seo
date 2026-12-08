#!/usr/bin/env python3
"""Ask buyer questions to Google Gemini and check whether it names the business.

Usage:
  python3 ai_answers.py --question "Who is the best plumber in Springfield, Illinois?"
      [--questions questions.txt] --name "Riverside Plumbing Co" [--alias "Riverside Plumbing"]
      [--domain riversideplumbing.example] [--runs 2] [--search] [--model gemini-2.0-flash]
      [--pause 6] [--out audit/answers] [--dry-run]

Key: GEMINI_API_KEY in the environment (or in a .env.local file in the folder
you run it from). Free from Google AI Studio. The free tier costs nothing but is
rate limited, so the script waits --pause seconds between calls and stops
cleanly on HTTP 429, keeping everything it saved. A rerun reuses saved answers
from raw/, so it picks up where it stopped.

--search turns on Google Search grounding, so answers come with the web pages
they used. Model names change: if the default stops working, pass --model with
a current one from Google AI Studio.

Writes answers.md (every answer in full, with sources), summary.md (per
question and run: named yes or no, where in the answer, any source on the
business's domain) and raw JSON in raw/.
"""
import argparse, datetime, json, os, re, sys, time, urllib.error, urllib.request
from pathlib import Path
from urllib.parse import urlparse

# ---- Prices: check current pricing. These are estimates only. ----------------
FREE_TIER_USD_PER_CALL = 0.0        # Gemini API free tier (rate limited)
DEFAULT_AUTO_APPROVE_USD = 0.50
# ------------------------------------------------------------------------------

DEFAULT_MODEL = "gemini-2.0-flash"  # may be retired; check Google AI Studio for current names
ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
KEY_ENV = "GEMINI_API_KEY"
TIMEOUT = 120


class RateLimited(Exception):
    pass


def read_key(name):
    """Environment first, then a .env.local file in the current folder (parent folders are not searched)."""
    value = os.environ.get(name, "").strip()
    if value:
        return value
    for folder in [Path.cwd().resolve()]:
        env = folder / ".env.local"
        if not env.is_file():
            continue
        for line in env.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line.startswith("export "):
                line = line[7:].strip()
            if "=" in line and not line.startswith("#"):
                k, v = line.split("=", 1)
                if k.strip() == name and v.strip().strip("'\""):
                    return v.strip().strip("'\"")
    return ""


def cost_gate(calls, usd, dry_run, yes, limit):
    print(f"Plan: {calls} Gemini call(s), about US${usd:.2f} on the free tier "
          "(estimate, check current pricing; a key with billing on pays per call).")
    if dry_run:
        print("Dry run: nothing was sent.")
        return False
    if calls == 0 or yes or usd <= limit:
        return True
    print(f"Stopped: the estimate is above --auto-approve-usd {limit:.2f}. Show it to the user, "
          "then rerun with --yes.", file=sys.stderr)
    sys.exit(2)


def ask(question, model, key, search):
    body = {"contents": [{"role": "user", "parts": [{"text": question}]}]}
    if search:
        body["tools"] = [{"google_search": {}}]
    req = urllib.request.Request(
        ENDPOINT.format(model=model), data=json.dumps(body).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        if err.code == 429:
            raise RateLimited()
        detail = ""
        try:
            detail = json.loads(err.read().decode("utf-8")).get("error", {}).get("message", "")
        except Exception:
            pass
        hint = {400: "bad request (check the model name)", 403: "key not allowed",
                404: "model not found, pass a current --model"}.get(err.code, "")
        raise RuntimeError(f"Gemini HTTP {err.code} {hint} {detail[:160]}".strip())


# ------------------------------------------------------------------ reading answers
def answer_text(data):
    cands = data.get("candidates") or []
    if not cands:
        return ""
    parts = (cands[0].get("content") or {}).get("parts") or []
    return "".join(p.get("text", "") for p in parts if isinstance(p, dict)).strip()


def sources(data):
    cands = data.get("candidates") or []
    meta = (cands[0].get("groundingMetadata") or {}) if cands else {}
    out = []
    for chunk in meta.get("groundingChunks") or []:
        web = chunk.get("web") or {}
        if web.get("uri"):
            out.append({"title": web.get("title", ""), "uri": web["uri"]})
    return out


def host_of(text):
    if not text:
        return ""
    if "//" not in text:
        text = "http://" + text
    host = urlparse(text).netloc.lower().split(":")[0]
    return host[4:] if host.startswith("www.") else host


def first_mention(text, names, domains):
    """Index of the first mention of any name or domain, or -1."""
    low = text.lower()
    hits = []
    for n in names:
        n = n.strip().lower()
        if n:
            m = re.search(r"(?<![a-z0-9])" + re.escape(n) + r"(?![a-z0-9])", low)
            if m:
                hits.append(m.start())
    for d in domains:
        d = host_of(d)
        if d and d in low:
            hits.append(low.index(d))
    return min(hits) if hits else -1


def where(index, length):
    if index < 0:
        return ""
    share = index / max(length, 1)
    return "first" if share < 1 / 3 else "middle" if share < 2 / 3 else "late"


def domain_cited(srcs, domains):
    """Grounding links are often redirect URLs, so the title (usually the site's domain) is checked too."""
    wanted = [host_of(d) for d in domains if host_of(d)]
    for s in srcs:
        for candidate in (host_of(s.get("uri", "")), host_of(s.get("title", ""))):
            if any(candidate == d or candidate.endswith("." + d) for d in wanted):
                return True
    return False


def grade(data, names, domains):
    text = answer_text(data)
    srcs = sources(data)
    idx = first_mention(text, names, domains)
    return {"text": text, "sources": srcs, "named": idx >= 0, "where": where(idx, len(text)),
            "domain_cited": domain_cited(srcs, domains)}


# ------------------------------------------------------------------ outputs
def raw_file(out, qi, run):
    return out / "raw" / f"q{qi:02d}-run{run}.json"


def saved(out, qi, run, question):
    """The saved record for this question and run, or None (also None if the question text changed)."""
    path = raw_file(out, qi, run)
    if not path.is_file():
        return None
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
    return record if record.get("question") == question else None


def write_reports(out, questions, runs, names, domains, model):
    answers = [f"# AI answers ({model})", ""]
    summary = [f"# Does Gemini name {names[0] if names else 'the business'}?", "",
               f"Model {model}. Each question asked {runs} time(s); answers change between runs.", "",
               "| Question | Run | Named | Where | Source on their domain |", "|---|---|---|---|---|"]
    named_count = total = 0
    for qi, question in enumerate(questions, 1):
        answers += [f"## {qi}. {question}", ""]
        for run in range(1, runs + 1):
            record = saved(out, qi, run, question)
            if record is None:
                summary.append(f"| {question} | {run} | not asked | | |")
                continue
            g = grade(record.get("response") or {}, names, domains)
            total += 1
            named_count += g["named"]
            answers += [f"### Run {run}", "", g["text"] or "(empty answer)", ""]
            if g["sources"]:
                answers += ["Sources:", ""] + [f"- [{s['title'] or s['uri']}]({s['uri']})" for s in g["sources"]] + [""]
            cited = "yes" if g["domain_cited"] else ("no" if g["sources"] else "no sources")
            summary.append(f"| {question} | {run} | {'yes' if g['named'] else 'no'} | {g['where'] or '-'} | {cited} |")
    summary += ["", f"Named in {named_count} of {total} answer(s)."]
    (out / "answers.md").write_text("\n".join(answers).rstrip() + "\n", encoding="utf-8")
    (out / "summary.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    return out / "answers.md", out / "summary.md"


def read_questions(args):
    qs = list(args.question or [])
    if args.questions:
        path = Path(args.questions)
        if not path.is_file():
            sys.exit(f"--questions file not found: {path}")
        qs += [l.strip() for l in path.read_text(encoding="utf-8").splitlines()
               if l.strip() and not l.strip().startswith("#")]
    return qs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--question", action="append", help="a buyer question (repeatable)")
    ap.add_argument("--questions", help="file with one question per line")
    ap.add_argument("--name", required=True, help="business name")
    ap.add_argument("--alias", action="append", default=[], help="another spelling (repeatable)")
    ap.add_argument("--domain", action="append", default=[], help="business website domain (repeatable)")
    ap.add_argument("--runs", type=int, default=2, help="times to ask each question (default 2)")
    ap.add_argument("--model", default=DEFAULT_MODEL, help=f"Gemini model (default {DEFAULT_MODEL}; names change)")
    ap.add_argument("--search", action="store_true", help="use Google Search grounding so sources come back")
    ap.add_argument("--pause", type=float, default=6.0, help="seconds between calls (free tier limits)")
    ap.add_argument("--out", default="answers")
    ap.add_argument("--dry-run", action="store_true", help="show the number of calls; send nothing")
    ap.add_argument("--yes", action="store_true", help="approve the estimated cost")
    ap.add_argument("--auto-approve-usd", type=float, default=DEFAULT_AUTO_APPROVE_USD)
    ap.add_argument("--refresh", action="store_true", help="ask again even if raw/ has an answer")
    args = ap.parse_args(argv)

    questions = read_questions(args)
    if not questions:
        sys.exit("Give at least one --question or a --questions file.")
    if args.runs < 1:
        sys.exit("--runs must be 1 or more.")
    if not re.fullmatch(r"[A-Za-z0-9.\-]+", args.model):
        sys.exit(f"Not a model name: {args.model}")
    names = [args.name, *args.alias]
    out = Path(args.out)
    jobs = [(qi, q, run) for qi, q in enumerate(questions, 1) for run in range(1, args.runs + 1)]
    todo = [j for j in jobs if args.refresh or saved(out, j[0], j[2], j[1]) is None]
    if len(todo) < len(jobs):
        print(f"{len(jobs) - len(todo)} answer(s) already saved in raw/; reused.")
    if not cost_gate(len(todo), FREE_TIER_USD_PER_CALL * len(todo), args.dry_run, args.yes, args.auto_approve_usd):
        return 0
    key = read_key(KEY_ENV) if todo else ""
    if todo and not key:
        sys.exit(f"{KEY_ENV} is not set. Get a free key in Google AI Studio and put it in the environment.")
    (out / "raw").mkdir(parents=True, exist_ok=True)

    status = 0
    for n, (qi, question, run) in enumerate(todo):
        if n and args.pause > 0:
            time.sleep(args.pause)
        print(f"Asking {qi}.{run}: {question}")
        try:
            data = ask(question, args.model, key, args.search)
        except RateLimited:
            print(f"Stopped: Gemini rate limit (HTTP 429) after {n} new answer(s). Everything so far is saved "
                  f"in {out / 'raw'}. Wait a minute (or a day for the daily limit) and rerun; saved answers are reused.",
                  file=sys.stderr)
            status = 3
            break
        except Exception as err:
            print(f"  failed: {err}", file=sys.stderr)
            status = 1
            continue
        record = {"question": question, "run": run, "model": args.model, "search": args.search,
                  "asked": datetime.datetime.now().isoformat(timespec="seconds"), "response": data}
        raw_file(out, qi, run).write_text(json.dumps(record, indent=1), encoding="utf-8")
    for path in write_reports(out, questions, args.runs, names, args.domain, args.model):
        print(path)
    return status


if __name__ == "__main__":
    sys.exit(main())
