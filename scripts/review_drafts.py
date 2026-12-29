"""List draft actions or approve one after reviewing its exact source passage."""

import argparse, json
from liferisk.drafts import approve, drafts, evaluate
from liferisk.register import Action, connection, seed_register

p = argparse.ArgumentParser(description=__doc__)
p.add_argument("--approve", type=int, metavar="DRAFT_INDEX")
p.add_argument("--reviewer")
p.add_argument("--owner")
p.add_argument("--due")
p.add_argument("--action-id")
args = p.parse_args()
records = drafts()
if args.approve is None:
    print(
        json.dumps(
            {"drafts": list(enumerate(records)), "evaluation": evaluate()}, indent=2
        )
    )
else:
    if not 0 <= args.approve < len(records):
        p.error("Unknown draft index")
    if not args.action_id or not args.reviewer:
        p.error("Supply --action-id and --reviewer")
    r = records[args.approve]
    reviewed = Action(
        id=args.action_id,
        risk_id=r["risk_id"],
        owner=args.owner or r["owner"],
        due=args.due or r["due"],
        action=r["action"],
    )
    print(
        r["document"],
        "line",
        r["line"],
        r["passage"],
        reviewed.model_dump_json(),
        sep="\n",
    )
    if input("Type APPROVE to save this reviewed action: ") == "APPROVE":
        seed_register()
        with connection() as c:
            approve(c, r["document"], r["line"], reviewed, args.reviewer, True)
        print("Reviewed action saved with source passage.")
