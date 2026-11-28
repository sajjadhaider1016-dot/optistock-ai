# CDAO 2027 competition package

**Live app:** https://optistock-ai-pearl.vercel.app · **Code:** https://github.com/sajjadhaider1016-dot/optistock-ai

1. [Problem statement, validation plan, measurable value](01_problem_and_validation.md)
2. [Mathematical formulation, methodology, results, limitations](02_formulation_methodology_results.md)
3. [Artifact description, judging-dimension map, pitch, 5-minute demo script, judge FAQ, poster outline](03_pitch_demo_faq_poster.md)
4. [Shopkeeper interview kit](04_interview_kit.md) + [response sheet (CSV)](interview_responses_template.csv)
5. [Judge Q&A cheat sheet](05_judge_qa_cheatsheet.md)

Presentation material (private until shared from each page's Share menu; both export to PDF):
- Pitch deck, 14 slides with speaker notes: https://claude.ai/artifact/AZCzXS7eJ1NGp9J5ri3kaW
- A1 poster with QR codes: https://claude.ai/artifact/6MiurBfNvKnSDPfi5Bnjfu
- Backup demo video (2.4 min, recorded on the live site): `OptiStock-demo-backup.webm` in this folder on the presenter's laptop (not in git; regenerate with `CAPTURE=1 E2E_BASE_URL=https://optistock-ai-pearl.vercel.app npx playwright test tests/e2e/demo-video.capture.ts --project desktop` from `frontend/`).

Supporting evidence: `docs/EXPERIMENTS.md`, `research/experiments/benchmark_uci_top50_v3.json`, `research/notebooks/reproduce_findings.ipynb`.
