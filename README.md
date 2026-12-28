# DeepSeek V4.1 Flash 1214 — OpenRouter Provider Comparison

Live snapshot of OpenRouter providers for **DeepSeek V4.1 Flash 1214**, ranked by how many tokens your budget buys (default **$100** at a **96% cache-hit** coding-agent mix) or by median throughput.

**Live page:** https://smonev.github.io/deepseek-providers/

## Features

- **FP8 / FP4 / Best Speed / Subscriptions / All** view toggles (Top 10 per pay-as-you-go view)
- **ZDR (Zero Data Retention)** filter (on by default) and **Exclude Spot** toggle
- Editable budget (`$100` default) and cache-hit percentage (`96%` default)
- One-click **OpenCode config** snippet for the top 3 providers in the current view

## Refreshing weekly

```bash
python3 update.py
git add data.json
git commit -m "Refresh DeepSeek V4.1 Flash provider data"
git push
```
