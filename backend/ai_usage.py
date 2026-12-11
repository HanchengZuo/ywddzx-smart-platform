import re
from decimal import Decimal
from zoneinfo import ZoneInfo

from ai_routing import MODELS, model_info, canonical_model


AI_USAGE_BASE_URL = "https://api.deepseek.com"
PRICING_SOURCE = "https://api-docs.deepseek.com/zh-cn/quick_start/pricing/"
SHANGHAI = ZoneInfo("Asia/Shanghai")

AI_USAGE_PRICING = {
    "deepseek-flash": {
        "label": "DeepSeek-Flash",
        "input_cache_hit": 0.02,
        "input_cache_miss": 1.0,
        "output": 4.0,
        "concurrency": 2500,
    },
    "deepseek-v4-pro": {
        "label": "DeepSeek-V4-Pro",
        "input_cache_hit": 0.15,
        "input_cache_miss": 4.5,
        "output": 13.5,
        "concurrency": 500,
    },
}

CJK_PATTERN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")


def count_cjk_chars(text):
    return len(CJK_PATTERN.findall(str(text or "")))


def estimate_text_tokens(text):
    value = str(text or "")
    chinese_chars = count_cjk_chars(value)
    other_chars = max(0, len(value) - chinese_chars)
    return {
        "chars": len(value),
        "chinese_chars": chinese_chars,
        "other_chars": other_chars,
        "tokens": round(chinese_chars * 0.6 + other_chars * 0.3, 2),
    }


def estimate_ai_usage(model, prompt_text="", completion_text="", cache_hit=False):
    normalized_model = canonical_model(str(model or "deepseek-v4-pro").strip() or "deepseek-v4-pro")
    pricing_known = normalized_model in AI_USAGE_PRICING
    pricing = AI_USAGE_PRICING.get(normalized_model, {"input_cache_hit": 0, "input_cache_miss": 0, "output": 0})
    input_metrics = estimate_text_tokens(prompt_text)
    output_metrics = estimate_text_tokens(completion_text)
    input_price = pricing["input_cache_hit"] if cache_hit else pricing["input_cache_miss"]
    output_price = pricing["output"]
    input_cost = input_metrics["tokens"] / 1_000_000 * input_price
    output_cost = output_metrics["tokens"] / 1_000_000 * output_price

    return {
        "model": normalized_model,
        "base_url": model_info(normalized_model)['base_url'] if normalized_model in MODELS else AI_USAGE_BASE_URL,
        "pricing_known": pricing_known,
        "cache_hit_estimated": bool(cache_hit),
        "prompt_chars": input_metrics["chars"],
        "prompt_chinese_chars": input_metrics["chinese_chars"],
        "prompt_other_chars": input_metrics["other_chars"],
        "completion_chars": output_metrics["chars"],
        "completion_chinese_chars": output_metrics["chinese_chars"],
        "completion_other_chars": output_metrics["other_chars"],
        "total_chars": input_metrics["chars"] + output_metrics["chars"],
        "input_tokens_est": input_metrics["tokens"],
        "output_tokens_est": output_metrics["tokens"],
        "total_tokens_est": round(input_metrics["tokens"] + output_metrics["tokens"], 2),
        "input_cost_est": round(input_cost, 6),
        "output_cost_est": round(output_cost, 6),
        "total_cost_est": round(input_cost + output_cost, 6),
        "input_price_per_million": input_price,
        "output_price_per_million": output_price,
    }


def build_ai_usage_meta(
    model,
    prompt_text="",
    completion_text="",
    ai_called=False,
    success=False,
    fallback_used=False,
    status_code=None,
):
    usage = estimate_ai_usage(model, prompt_text, completion_text) if ai_called else estimate_ai_usage(model, "", "")
    usage.update(
        {
            "ai_called": bool(ai_called),
            "success": bool(success),
            "fallback_used": bool(fallback_used),
            "status_code": status_code,
        }
    )
    return usage


def get_ai_pricing_table():
    return [
        {
            "model": model,
            **pricing,
            "peak_input_cache_hit": round(pricing["input_cache_hit"] * 2, 2),
            "peak_input_cache_miss": pricing["input_cache_miss"] * 2,
            "peak_output": pricing["output"] * 2,
        }
        for model, pricing in AI_USAGE_PRICING.items()
    ]


def deepseek_price_band(started_at):
    from chinese_calendar import holidays

    local = started_at.astimezone(SHANGHAI)
    if local.weekday() >= 5 or local.hour not in (9, 10, 11, 14, 15, 16, 17):
        return "off_peak"
    if local.date() in holidays:
        return "off_peak"
    if min(holidays).year <= local.year <= max(holidays).year:
        return "peak"
    return None


def _usage_field(obj, key):
    return obj.get(key) if isinstance(obj, dict) else getattr(obj, key, None)


def _tokens(obj, key):
    value = _usage_field(obj, key)
    return value if type(value) is int and value >= 0 else None


def measure_provider_usage(model, response, started_at):
    """Store counts only. Missing billing evidence never implies a zero-cost call."""
    usage = _usage_field(response, "usage")
    prompt = _tokens(usage, "prompt_tokens")
    output = _tokens(usage, "completion_tokens")
    if prompt is None or output is None:
        return {"measured": False, "priced": False}, Decimal(0), Decimal(0)

    details = _usage_field(usage, "prompt_tokens_details")
    hit = _tokens(usage, "prompt_cache_hit_tokens")
    miss = _tokens(usage, "prompt_cache_miss_tokens")
    if hit is None:
        hit = _tokens(details, "cached_tokens")
    if hit is None and miss is not None:
        hit = prompt - miss
    if hit is not None and miss is None:
        miss = prompt - hit
    if prompt == 0 and hit is None and miss is None:
        hit = miss = 0
    if hit is None or miss is None or min(hit, miss) < 0 or hit + miss != prompt:
        hit = miss = None
    reasoning = _tokens(_usage_field(usage, "completion_tokens_details"), "reasoning_tokens")
    if reasoning is not None and reasoning > output:
        reasoning = None
    model = canonical_model(model)
    pricing = AI_USAGE_PRICING.get(model)
    band = deepseek_price_band(started_at) if pricing else None
    measured = {
        "measured": True,
        "priced": bool(band and hit is not None),
        "prompt_tokens": prompt,
        "completion_tokens": output,
        "cache_hit_tokens": hit,
        "cache_miss_tokens": miss,
        "reasoning_tokens": reasoning,
        "price_band": band,
    }
    if not measured["priced"]:
        return measured, Decimal(0), Decimal(0)

    multiplier = Decimal(2 if band == "peak" else 1)
    rates = {key: Decimal(str(pricing[key])) * multiplier for key in ("input_cache_hit", "input_cache_miss", "output")}
    measured["rates_per_million_cny"] = {key: str(value) for key, value in rates.items()}
    return measured, (hit * rates["input_cache_hit"] + miss * rates["input_cache_miss"]) / 1_000_000, (
        output * rates["output"] / 1_000_000
    )
