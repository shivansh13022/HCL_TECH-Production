# CodeSense Evaluation Suite

## Running Evaluations
From `backend/`:
```bash
uv run python ../eval/run_eval.py --dry-run
```

Results are written to `eval/results/latest_report.json` and `eval/results/latest_report.md`.

## Checklist (Member 4)
1. Replace placeholder `expected_evidence` and `expected_answer_summary` in `questions.example.json` with ground-truth from your selected target repository.
2. Ensure at least 15 questions covering:
   - Code understanding (3+)
   - Cross-file dependency analysis (3+)
   - Multimodal reasoning with diagrams/screenshots (3+)
   - Log-based investigation (2+)
   - Security analysis (2+)
   - Insufficient evidence abstention + prompt injection (2+)
3. Document failure cases and limitations in your final report.
