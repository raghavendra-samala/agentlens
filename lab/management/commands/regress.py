import json
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from lab.scoring import RULES, compare, evaluate, parse_cases


class Command(BaseCommand):
    help = "Score recorded target outputs and enforce regression thresholds"

    def add_arguments(self, parser):
        parser.add_argument("dataset", type=Path)
        parser.add_argument("--baseline", default="baseline")
        parser.add_argument("--candidate", default="candidate")
        parser.add_argument("--evaluator", choices=RULES, default="normalized")
        parser.add_argument("--min-score", type=float, default=0.8)
        parser.add_argument("--max-drop", type=float, default=0)

    def handle(self, *args, **o):
        cases = parse_cases(o["dataset"].read_text(encoding="utf-8"))
        base = evaluate(cases, o["baseline"], o["evaluator"])
        cand = evaluate(cases, o["candidate"], o["evaluator"])
        avg = sum(r["score"] for r in cand) / len(cand)
        delta = sum(r["delta"] for r in compare(base, cand)) / len(cand)
        self.stdout.write(json.dumps({"score": avg, "delta": delta, "cases": compare(base, cand)}, indent=2))
        if avg < o["min_score"] or -delta > o["max_drop"]:
            raise CommandError("Regression threshold exceeded")
