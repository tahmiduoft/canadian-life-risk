"""Optional rules-based action extraction from three fictional review memos."""

import json, re
from datetime import date
from .paths import ROOT
from .register import save

MEMOS = ROOT / "data/fixtures/review_memos.json"


def drafts():
    result = []
    for memo in json.loads(MEMOS.read_text()):
        for n, line in enumerate(memo["lines"], 1):
            match = re.fullmatch(r"Action \| (.+?) \| (.+?) \| (.+)", line)
            if match is None:
                continue
            owner, due, action = match.groups()
            try:
                date.fromisoformat(due)
            except ValueError:
                due = None
            result.append(
                dict(
                    document=memo["document"],
                    line=n,
                    passage=line,
                    risk_id=memo["risk_id"],
                    owner=None if owner == "TBD" else owner,
                    due=due,
                    action=action,
                    needs_review=["owner"] * (owner == "TBD") + ["due"] * (due is None),
                )
            )
    return result


def evaluate():
    labels = {
        (m["document"], line)
        for m in json.loads(MEMOS.read_text())
        for line in m["action_lines"]
    }
    predicted = {(r["document"], r["line"]) for r in drafts()}
    tp = len(labels & predicted)
    return dict(
        true_positive=tp,
        false_positive=len(predicted - labels),
        false_negative=len(labels - predicted),
        precision=tp / len(predicted),
        recall=tp / len(labels),
        missed=sorted(labels - predicted),
    )


def approve(c, document, line, action, reviewer, confirmed):
    if not confirmed or not reviewer.strip():
        raise ValueError("A named reviewer must approve the draft")
    draft = next(
        (r for r in drafts() if r["document"] == document and r["line"] == line), None
    )
    if draft is None:
        raise ValueError("Unknown source passage")
    if action.risk_id != draft["risk_id"]:
        raise ValueError("The reviewed action must reference the source risk")
    c.execute(
        """CREATE TABLE IF NOT EXISTS approved_passages (
        document TEXT NOT NULL,line INTEGER NOT NULL,passage TEXT NOT NULL,
        action_id TEXT NOT NULL REFERENCES actions(id),reviewer TEXT NOT NULL,
        approved_at TEXT DEFAULT CURRENT_TIMESTAMP,PRIMARY KEY(document,line))"""
    )
    saved = save(c, "actions", action.model_dump(mode="json"))
    c.execute(
        "INSERT INTO approved_passages(document,line,passage,action_id,reviewer) VALUES(?,?,?,?,?)",
        (document, line, draft["passage"], action.id, reviewer),
    )
    return saved
