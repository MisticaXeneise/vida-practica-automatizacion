#!/usr/bin/env python3
"""Registra métricas manuales de Instagram y afiliados en la rama persistente."""
import argparse
from datetime import datetime
import json
import os
import sys
from vida_practica_github_state import GitHubState

METRIC_FIELDS = ("reach", "plays", "likes", "comments", "saves", "shares",
                 "follows", "profile_visits", "link_clicks", "sales")

def parse_number(value, field):
    if value is None or str(value).strip() == "":
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field} debe ser un número entero.")
    if number < 0:
        raise ValueError(f"{field} no puede ser negativo.")
    return number

def record_metrics(state, *, date, slot, platform, values, revenue_usd=None):
    if platform not in ("hotmart", "amazon"):
        raise ValueError("La plataforma debe ser hotmart o amazon.")
    key = f"{date}:{slot}"
    publication = next((x for x in state.get("publications", []) if x.get("key") == key), None)
    if not publication:
        raise ValueError(f"No existe una publicación confirmada para {key}.")
    is_amazon = str(publication.get("asset", "")).startswith("amazon:")
    if (platform == "amazon") != is_amazon:
        raise ValueError("La plataforma elegida no coincide con la publicación registrada.")
    clean = {name: parse_number(values.get(name), name) for name in METRIC_FIELDS}
    revenue = None
    if revenue_usd is not None and str(revenue_usd).strip():
        try:
            revenue = round(float(revenue_usd), 2)
        except (TypeError, ValueError):
            raise ValueError("revenue_usd debe ser un importe numérico.")
        if revenue < 0:
            raise ValueError("revenue_usd no puede ser negativo.")
    if not any(value is not None for value in clean.values()) and revenue is None:
        raise ValueError("Ingresá al menos una métrica antes de guardar.")
    state.setdefault("metrics", [])
    entry = {
        "key": key, "platform": platform, "kind": publication.get("kind"),
        "asset": publication.get("asset"), "media_id": publication.get("media_id"),
        "measured_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        **clean, "revenue_usd": revenue,
    }
    state["metrics"] = [x for x in state["metrics"] if x.get("key") != key]
    state["metrics"].append(entry)
    return entry

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True)
    parser.add_argument("--slot", required=True)
    parser.add_argument("--platform", required=True, choices=("hotmart", "amazon"))
    for field in METRIC_FIELDS:
        parser.add_argument(f"--{field.replace('_', '-')}")
    parser.add_argument("--revenue-usd")
    args = parser.parse_args()
    token, repo = os.environ.get("GITHUB_TOKEN", ""), os.environ.get("GITHUB_REPOSITORY", "")
    if not token or not repo:
        raise SystemExit("Falta GITHUB_TOKEN o GITHUB_REPOSITORY.")
    values = {field: getattr(args, field) for field in METRIC_FIELDS}
    store = GitHubState(repo, token)
    state, sha = store.load()
    entry = record_metrics(state, date=args.date, slot=args.slot, platform=args.platform,
                           values=values, revenue_usd=args.revenue_usd)
    store.save(state, sha)
    print("MÉTRICAS GUARDADAS")
    print(json.dumps(entry, ensure_ascii=False, indent=2))
    print("\\nRESUMEN ACUMULADO POR LÍNEA")
    columns = ("reach", "plays", "saves", "shares", "follows", "profile_visits", "link_clicks", "sales")
    print("| Línea | " + " | ".join(columns) + " | Comisión USD |")
    print("|---|" + "---:|" * len(columns) + "---:|")
    for platform in ("hotmart", "amazon"):
        rows = [x for x in state.get("metrics", []) if x.get("platform") == platform]
        totals = [sum(x.get(name) or 0 for x in rows) for name in columns]
        revenue = sum(x.get("revenue_usd") or 0 for x in rows)
        print("| " + platform.title() + " | " + " | ".join(str(x) for x in totals) + f" | {revenue:.2f} |")

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
