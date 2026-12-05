# Evaluation results

## ML baseline

Pending: no labelled real sessions in `recordings/` yet (ML2, #368). Simulated sessions (ML1) are never
reported here. Once the recordings exist, this section is replaced by the numbers from:

```
python tools/ml/baseline.py --empty recordings/<empty>.jsonl \
    --session recordings/<raw>.jsonl recordings/<raw>.labels.jsonl [--session ...] \
    --out docs/eval-results.md --json data/ml/baseline.json
```

Run it after `tools/eval/evaluate.py`: that tool rewrites the whole file, `baseline.py` only replaces this section.
