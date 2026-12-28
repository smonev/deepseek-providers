#!/usr/bin/env python3
"""Fetch live DeepSeek V4.1 Flash 1214 endpoints, ZDR status, and p50 speed stats from OpenRouter."""

import datetime
import json
import re
import urllib.request
from pathlib import Path

MODEL_ID = "deepseek/deepseek-v4.1-flash-1214"
UA = {"User-Agent": "Mozilla/5.0 (compatible; deepseek-providers/1.0)"}


def fetch_text(url: str, timeout: int = 25) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def fetch_json(url: str, timeout: int = 25):
    return json.loads(fetch_text(url, timeout=timeout))


def extract_ssr_stats(html: str) -> dict:
    chunks = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', html, re.S)
    full = ""
    for c in chunks:
        try:
            full += json.loads('"' + c + '"')
        except Exception:
            pass

    decoder = json.JSONDecoder()
    id_to_slug = {}
    for m in re.finditer(r'"endpoints":\[', full):
        try:
            arr, _ = decoder.raw_decode(full, m.end() - 1)
            if (
                isinstance(arr, list)
                and len(arr) > 20
                and isinstance(arr[0], dict)
                and "provider_slug" in arr[0]
            ):
                for ep in arr:
                    if ep.get("id") and ep.get("provider_slug"):
                        id_to_slug[ep["id"]] = ep["provider_slug"]
        except Exception:
            pass

    stats_by_slug = {}
    for m in re.finditer(r'"stats":\{"endpoint_id":', full):
        try:
            st, _ = decoder.raw_decode(full, m.start() + len('"stats":'))
            eid = st.get("endpoint_id")
            slug = id_to_slug.get(eid)
            if slug and (
                st.get("p50_throughput") is not None or st.get("p50_latency") is not None
            ):
                stats_by_slug[slug] = {
                    "p50_tps": round(float(st["p50_throughput"]), 1)
                    if st.get("p50_throughput") is not None
                    else None,
                    "p50_latency_ms": round(float(st["p50_latency"]))
                    if st.get("p50_latency") is not None
                    else None,
                    "p95_tps": round(float(st["p95_throughput"]), 1)
                    if st.get("p95_throughput") is not None
                    else None,
                    "p95_latency_ms": round(float(st["p95_latency"]))
                    if st.get("p95_latency") is not None
                    else None,
                    "samples": int(st["latency_request_count"])
                    if st.get("latency_request_count") is not None
                    else None,
                }
        except Exception:
            pass
    return stats_by_slug


def main() -> None:
    endpoints_data = fetch_json(
        f"https://openrouter.ai/api/v1/models/{MODEL_ID}/endpoints"
    )["data"]
    zdr_data = fetch_json("https://openrouter.ai/api/v1/endpoints/zdr")["data"]
    zdr_tags = {
        e.get("tag")
        for e in zdr_data
        if e.get("model_id") == MODEL_ID
    }

    html = fetch_text(f"https://openrouter.ai/{MODEL_ID}")
    stats_by_slug = extract_ssr_stats(html)

    endpoints = []
    for ep in endpoints_data.get("endpoints", []):
        tag = ep.get("tag") or ""
        p = ep.get("pricing") or {}
        in_m = round(float(p.get("prompt") or 0) * 1e6, 6)
        out_m = round(float(p.get("completion") or 0) * 1e6, 6)
        cr_raw = p.get("input_cache_read")
        cr_m = round(float(cr_raw) * 1e6, 6) if cr_raw is not None else None
        cw_raw = p.get("input_cache_write")
        cw_m = round(float(cw_raw) * 1e6, 6) if cw_raw is not None else None
        q = (ep.get("quantization") or "unknown").lower()
        st = stats_by_slug.get(tag) or {}

        endpoints.append(
            {
                "provider": ep.get("provider_name") or tag,
                "slug": tag,
                "quantization": q,
                "zdr": tag in zdr_tags,
                "spot": "spot" in tag.lower(),
                "tier": ep.get("service_tier") or None,
                "has_peak_pricing": "overrides" in p,
                "implicit_caching": bool(ep.get("supports_implicit_caching")),
                "uptime_1d": ep.get("uptime_last_1d"),
                "context_length": ep.get("context_length"),
                "pricing_per_m": {
                    "input": in_m,
                    "cache_read": cr_m,
                    "cache_write": cw_m,
                    "output": out_m,
                },
                "p50_tps": st.get("p50_tps"),
                "p50_latency_ms": st.get("p50_latency_ms"),
                "samples": st.get("samples"),
            }
        )

    # Load subscription plans and refresh OpenCode Go allowances live when available
    subs_path = Path(__file__).resolve().parent / "subscriptions.json"
    subscriptions = (
        json.loads(subs_path.read_text(encoding="utf-8")) if subs_path.exists() else []
    )
    try:
        go_models = fetch_json("https://opencode.ai/inference/go/v1/models").get(
            "data", []
        )
        ds_go = next(
            (
                m
                for m in go_models
                if m.get("canonical_id") == MODEL_ID
                and m.get("id") == "deepseek-v4.1-flash"
            ),
            None,
        )
        if ds_go:
            monthly = (ds_go.get("go") or {}).get("monthly_usage") or {}
            for sub in subscriptions:
                tier = sub.get("opencode_go_tier")
                if tier and tier in monthly:
                    sub["allowance_usd"] = monthly[tier]
    except Exception:
        pass

    payload = {
        "model_id": MODEL_ID,
        "model_name": endpoints_data.get("name") or "DeepSeek V4.1 Flash 1214",
        "updated_at": datetime.datetime.now(datetime.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "source": f"https://openrouter.ai/{MODEL_ID}#providers",
        "default_budget_usd": 100,
        "default_mix": {
            "cache_read_pct": 96,
            "output_pct": 0.43,
        },
        "deepseek_list_pricing_per_m": {
            "input": 0.15,
            "cache_read": 0.003,
            "output": 0.60,
            "peak_24x7_factor": round((133 + 35 * 2) / 168, 4),
        },
        "total_endpoints": len(endpoints),
        "zdr_endpoints": sum(1 for e in endpoints if e["zdr"]),
        "endpoints": endpoints,
        "subscriptions": subscriptions,
    }

    out_path = Path(__file__).resolve().parent / "data.json"
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(
        f"Wrote {out_path.name}: {len(endpoints)} endpoints "
        f"({payload['zdr_endpoints']} ZDR, "
        f"{sum(1 for e in endpoints if e['p50_tps'] is not None)} with p50 speed)"
    )


if __name__ == "__main__":
    main()
