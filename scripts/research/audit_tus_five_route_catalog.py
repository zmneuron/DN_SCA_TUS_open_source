"""Independent audit for the five-route TUS engineering catalog."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from dn_sca_tus.full_network import audit_route_catalog, build_default_manifest
from scripts.research.network_artifacts import context, fresh, index, save


def run(folder: Path) -> int:
    folder = fresh(folder)
    audit = audit_route_catalog(build_default_manifest())
    payload = {
        "schema": "tus-five-route-catalog-independent-audit/1",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        **context(Path(__file__)),
        **audit,
        "engineering_only": True,
        "real_samples": 0,
        "animal_count": 0,
        "biological_validation": False,
    }
    save(folder / "receipt.json", payload)
    (folder / "REPORT_zh.md").write_text(
        "# TUS 五路线目录独立审计\n\n"
        "目录显式登记 sham、direct-LCN、sensory-auditory、off-focus 和 thermal 五条竞争路线。"
        "manifest 只注册前四条可运行工程路线，thermal 保持独立 blocked 合同，不进入 runner，"
        "也不把温度映射为电流或电导。该收据不支持细胞作用、SCA 机制或疗效结论。\n",
        encoding="utf-8",
    )
    index(folder)
    print(json.dumps({"passed": payload["passed"], "checks": payload["checks"]}, ensure_ascii=False))
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    raise SystemExit(run(parser.parse_args().output))
