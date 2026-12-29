import sqlite3
import pytest
from liferisk.drafts import approve, drafts, evaluate
from liferisk.register import Action, connection, items, seed_register


def test_rules_keep_passage_and_find_uncertain_fields():
    r = drafts()
    assert evaluate()["true_positive"] == 5 and evaluate()["recall"] == 5 / 6
    assert (
        evaluate()["false_positive"] == 0
        and sum(bool(v["needs_review"]) for v in r) == 2
    )
    assert r[0]["passage"].endswith(r[0]["action"])


def test_review_gate_and_duplicate_rollback(tmp_path):
    path = tmp_path / "audit.sqlite"
    seed_register(path)
    r = drafts()[0]
    a = Action(
        id="A77",
        risk_id=r["risk_id"],
        action=r["action"],
        due=r["due"],
        owner=r["owner"],
    )
    with pytest.raises(ValueError), connection(path) as c:
        approve(c, r["document"], r["line"], a, "Reviewer", False)
    with connection(path) as c:
        assert len(items(c, "actions")) == 4
        approve(c, r["document"], r["line"], a, "Reviewer", True)
        assert c.execute(
            "SELECT passage,reviewer FROM approved_passages"
        ).fetchone() == (r["passage"], "Reviewer")
    with pytest.raises(sqlite3.IntegrityError), connection(path) as c:
        approve(
            c,
            r["document"],
            r["line"],
            a.model_copy(update={"id": "A78"}),
            "Reviewer",
            True,
        )
    with connection(path) as c:
        assert len(items(c, "actions")) == 5
