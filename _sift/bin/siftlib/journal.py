"""`log`, `bug` and `decide` - the only writers to journal.jsonl and decisions.jsonl.

One writer means one format, which is what makes `merge=union` safe and
`bug find` reliable. Both files are append-only; a decision is superseded by a
later one rather than edited or deleted (Ruling 5).

Decisions were markdown until D-20260915-10. Union merge is only safe when
every line is unique, and a decision block was mostly identical boilerplate --
two people deciding on the same day silently shredded each other's records. One
record per line fixes that, and `sift decisions` renders the markdown back.
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Sequence

from . import gitutil, util
from .paths import Ctx

KINDS = ("bug", "gotcha", "session", "ingest", "decision-ref", "migrate", "note")


def make_id(ts: str, who: str, detail: str) -> str:
    stamp = ts.replace("-", "").replace(":", "").replace("Z", "")
    stamp = stamp.replace("T", "-")
    return "j-{}-{}".format(stamp, util.short_id(ts, who, detail))


def append(ctx: Ctx, kind: str, detail: str,
           files: Sequence[str] = (),
           tags: Sequence[str] = (), extra: Optional[Dict[str, Any]] = None) -> dict:
    ts = util.now_iso()
    who = gitutil.user_email(ctx.root)
    entry: Dict[str, Any] = {
        "id": make_id(ts, who, detail),
        "ts": ts,
        "who": who,
        "commit": gitutil.head(ctx.root),
        "kind": kind,
        "detail": detail,
    }
    if files:
        entry["files"] = list(files)
    if tags:
        entry["tags"] = list(tags)
    if extra:
        entry.update(extra)
    util.append_line(ctx.journal, util.jdump(entry))
    return entry


def entries(ctx: Ctx) -> List[dict]:
    return util.read_jsonl(ctx.journal)


def add_bug(ctx: Ctx, error: str, root_cause: str, fix: str,
            files: Sequence[str] = (), tags: Sequence[str] = (),
            follows: str = "") -> dict:
    detail = error.strip() or "bug"
    extra = {"error": error, "root_cause": root_cause, "fix": fix}
    if follows:
        extra["follows"] = follows
    return append(ctx, "bug", detail, files=files, tags=tags, extra=extra)


# How alike a new bug must be to a known one, as the Jaccard overlap of the
# words in their error and root cause, before `bug add` asks which it is.
# Measured on the fleet's journals: at 0.25 about 7% of new bugs are stopped,
# and nearly all of those were the same bug again, reworded, or a follow-up
# logged without saying so -- `cargo test --lib` exiting 0xc0000139 on Windows
# was logged twice, eleven days apart, at 0.29.
SIMILAR_BUG = 0.25


def similar_bugs(ctx: Ctx, error: str, root_cause: str, top: int = 3) -> List[dict]:
    """Known bugs alike enough to `error` and `root_cause` to be the same one.

    Symmetric, unlike `find_bugs`: a pasted error is a query, but a new record
    is a document, and a short generic one ("Wrong return value") would match
    every long entry that happens to contain its three words.
    """
    from .search import tokenize
    new = set(tokenize(error + " " + root_cause))
    if len(new) < 4:
        return []
    scored: List["tuple"] = []
    for entry in entries(ctx):
        if entry.get("kind") != "bug":
            continue
        old = set(tokenize(str(entry.get("error", "")) + " "
                           + str(entry.get("root_cause", ""))))
        if not old:
            continue
        score = len(new & old) / float(len(new | old))
        if score >= SIMILAR_BUG:
            scored.append((score, entry))
    scored.sort(key=lambda x: (-x[0], str(x[1].get("ts", ""))))
    return [dict(entry, score=round(score, 2)) for score, entry in scored[:top]]


def _quarantined(ctx: Ctx) -> List[dict]:
    """Bugs an import held back from the journal, kept searchable.

    A migration quarantines an entry when it carries a secret or a path outside
    the repo, and writes it to `local/` rather than dropping it. Leaving it out
    of `bug find` meant the one question the journal exists to answer - has this
    been debugged before? - was answered "no" by a repo holding the answer.
    They are marked `local`, so nothing copies one into a commit by reflex.
    """
    out: List[dict] = []
    if not ctx.local.is_dir():
        return out
    for path in sorted(ctx.local.glob("*quarantine*.jsonl")):
        for rec in util.read_jsonl(path):
            if isinstance(rec, dict):
                out.append(dict(rec, local=True, kind=rec.get("kind") or "bug"))
    return out


def find_bugs(ctx: Ctx, query: str, top: int = 5) -> List[dict]:
    """Token-overlap ranking over bug entries. Deliberately not BM25: the
    corpus is tiny and the query is usually a pasted error string."""
    from .search import tokenize
    terms = set(tokenize(query))
    if not terms:
        return []
    scored: List["tuple"] = []
    for entry in entries(ctx) + _quarantined(ctx):
        if entry.get("kind") != "bug":
            continue
        blob = " ".join(str(entry.get(k, "")) for k in
                        ("detail", "error", "root_cause", "fix"))
        blob += " " + " ".join(entry.get("files", []) or [])
        doc = set(tokenize(blob))
        if not doc:
            continue
        overlap = len(terms & doc)
        if not overlap:
            continue
        scored.append((overlap / float(len(terms)), entry))
    scored.sort(key=lambda x: (-x[0], str(x[1].get("ts", ""))))
    return [dict(entry, score=round(score, 3)) for score, entry in scored[:top]]


# ---------------------------------------------------------------------------
# decisions.jsonl
# ---------------------------------------------------------------------------

FIELDS = ("context", "decision", "consequences")

_DECISION_ID = re.compile(r"^D-(\d{8})-(\d{2})$")


def decisions(ctx: Ctx) -> List[dict]:
    """Every decision, oldest first. Order is the file's, not the id's: a union
    merge can interleave two clones' appends, and the id carries the date."""
    return [r for r in util.read_jsonl(ctx.decisions) if isinstance(r, dict) and r.get("id")]


def next_decision_id(ctx: Ctx, day: Optional[str] = None) -> str:
    """The next free `D-<day>-NN`.

    Sequential and readable because decisions get cited in prose and commit
    messages. Two clones deciding on the same day still pick the same number --
    union merge keeps both records now rather than merging them into one, so
    nothing is lost, lint W21 reports the clash, and `sift decisions
    --renumber` gives the later records numbers of their own.
    """
    day = day or util.today_utc().replace("-", "")
    used = set()
    for rec in decisions(ctx):
        m = _DECISION_ID.match(str(rec.get("id", "")))
        if m and m.group(1) == day:
            used.add(int(m.group(2)))
    n = 1
    while n in used:
        n += 1
    return "D-{}-{:02d}".format(day, n)


def renumber_decisions(ctx: Ctx, dry_run: bool = False) -> Dict[str, Any]:
    """Give every duplicate decision id but one a number of its own.

    Two clones deciding on the same day both take the next number, and the
    union merge keeps both records (lint W21). Of each set sharing an id, the
    earliest by `ts` keeps it (file order breaks a tie); the rest take that
    day's next free numbers, and the `decision-ref` journal entry each one wrote
    follows it. A citation elsewhere -- a comment, a doc, another decision's
    text -- could mean either record, so it is listed for a person to read,
    never rewritten.

    Returns {"moved": [{old, new, title}], "citations": [{id, where, text}]}.
    """
    lines = util.read_text(ctx.decisions).split("\n") if ctx.decisions.exists() else []
    recs: List[Optional[dict]] = []
    for line in lines:
        try:
            rec = json.loads(line) if line.strip() else None
        except ValueError:
            rec = None
        recs.append(rec if isinstance(rec, dict) and rec.get("id") else None)
    groups: Dict[str, List[int]] = {}
    for i, rec in enumerate(recs):
        if rec:
            groups.setdefault(str(rec["id"]), []).append(i)
    used: Dict[str, set] = {}
    for did in groups:
        m = _DECISION_ID.match(did)
        if m:
            used.setdefault(m.group(1), set()).add(int(m.group(2)))
    moved: List[Dict[str, str]] = []
    for did, idxs in sorted(groups.items()):
        m = _DECISION_ID.match(did)
        if len(idxs) < 2 or not m:
            continue
        day = m.group(1)
        idxs = sorted(idxs, key=lambda i: (str(recs[i].get("ts", "")), i))
        for i in idxs[1:]:
            n = 1
            while n in used[day]:
                n += 1
            used[day].add(n)
            new = "D-{}-{:02d}".format(day, n)
            rec = dict(recs[i])
            rec["id"] = new
            lines[i] = util.jdump(rec)
            moved.append({"old": did, "new": new, "title": str(rec.get("title", "")), "line": i})
    if not moved:
        return {"moved": [], "citations": []}

    # Each moved record's journal entry, matched by its id and title.
    jlines = util.read_text(ctx.journal).split("\n") if ctx.journal.exists() else []
    taken = set()
    for mv in moved:
        want = "{} - {}".format(mv["old"], mv["title"])
        for k, line in enumerate(jlines):
            if k in taken or want not in line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if entry.get("kind") == "decision-ref" and entry.get("detail") == want:
                entry["detail"] = "{} - {}".format(mv["new"], mv["title"])
                jlines[k] = util.jdump(entry)
                taken.add(k)
                break

    # Citations of a moved id, which only a person can attribute.
    citations: List[Dict[str, str]] = []
    moved_lines = {mv["line"] for mv in moved}
    for old in sorted({mv["old"] for mv in moved}):
        exclude = [ctx.rel(ctx.decisions), ctx.rel(ctx.journal)]
        for path, number, text in gitutil.grep(ctx.root, re.escape(old), exclude=exclude,
                                               ignore_case=False):
            citations.append({"id": old, "where": "{}:{}".format(path, number), "text": text})
        for i, rec in enumerate(recs):
            if not rec or rec.get("id") == old or i in moved_lines:
                continue
            for field in FIELDS + ("supersedes",):
                if old in str(rec.get(field, "")):
                    citations.append({"id": old, "where": "{} ({})".format(rec["id"], field),
                                      "text": str(rec.get("title", ""))})
    if not dry_run:
        util.atomic_write(ctx.decisions, "\n".join(lines))
        if taken:
            util.atomic_write(ctx.journal, "\n".join(jlines))
    for mv in moved:
        mv.pop("line")
    return {"moved": moved, "citations": citations}


def add_decision(ctx: Ctx, title: str, context: str = "", decision: str = "",
                 consequences: str = "", files: Sequence[str] = (),
                 supersedes: str = "", status: str = "accepted") -> dict:
    """Write one complete decision.

    Complete at the call, like `bug add` and unlike the stub this used to
    append: a record finished by a later hand-edit cannot be one line, and one
    line per record is what makes the file safe to merge.
    """
    did = next_decision_id(ctx)
    ts = util.now_iso()
    rec: Dict[str, Any] = {
        "id": did,
        "ts": ts,
        "who": gitutil.user_email(ctx.root),
        "commit": gitutil.head(ctx.root),
        "title": title.strip(),
        "status": status,
        "context": context.strip(),
        "decision": decision.strip(),
        "consequences": consequences.strip(),
    }
    if files:
        rec["files"] = list(files)
    if supersedes:
        rec["supersedes"] = supersedes
    util.append_line(ctx.decisions, util.jdump(rec))
    heading = "{} - {}".format(did, rec["title"])
    append(ctx, "decision-ref", heading)
    return dict(rec, anchor=_anchor(heading), heading=heading)


def render_decision(rec: dict) -> str:
    """One record as the markdown it used to be stored as."""
    out = ["## {} - {}".format(rec.get("id", ""), rec.get("title", "")), ""]
    out.append("- **Date:** " + str(rec.get("ts", ""))[:10])
    out.append("- **By:** " + str(rec.get("who", "")))
    if rec.get("files"):
        out.append("- **Files:** " + ", ".join(rec["files"]))
    if rec.get("supersedes"):
        out.append("- **Supersedes:** " + str(rec["supersedes"]))
    out.append("- **Status:** " + str(rec.get("status", "accepted")))
    for field in FIELDS:
        body = str(rec.get(field, "")).strip()
        if body:
            out += ["", "**{}.** {}".format(field.capitalize(), body)]
    return "\n".join(out)


def render_decisions(recs: Sequence[dict]) -> str:
    head = ("# Decisions\n\nDated records of *why*, newest last, never deleted - "
            "superseded instead.\nRendered from `decisions.jsonl` by `sift decisions "
            "--markdown`; edit that, not this.\n")
    return head + "".join("\n" + render_decision(r) + "\n" for r in recs)


def _anchor(heading: str) -> str:
    """The GitHub anchor for a decision heading, for links into a rendered view."""
    slug = heading.lower()
    slug = re.sub(r"[^\w\s-]", "", slug)
    return re.sub(r"[\s_]+", "-", slug).strip("-")
