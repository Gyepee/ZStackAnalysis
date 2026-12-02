#!/usr/bin/env python3
"""Z-stack 대시보드 카드 쓰기(DataGovernance/contract_dashboard_cards.md).

render_cuboids가 남긴 렌더 폴더(provenance.json)를 읽어 촬영마다 카드 한 장을 만든다.
카드 그림은 그 촬영의 방법 C(depth-compensated) 렌더를 복사하고, 방법 A·묶음 격자·출처는 링크로 둔다.
계산·렌더를 다시 하지 않는다. 같은 촬영이 여러 렌더 폴더에 있으면 가장 최근 렌더를 쓴다.

src/*.py는 자동화 실행기가 Z-stack 분석의 지문으로 쓰므로 이 파일은 scripts/에 둔다.

    python scripts/write_dashboard_cards.py                 # 전체
    python scripts/write_dashboard_cards.py --render <렌더 폴더>
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WORKSPACE = REPO.parent
CARDS = REPO / "outputs" / "dashboard_cards" / "zstack_cuboids"


def relative(path: Path) -> str:
    return str(Path(path).resolve().relative_to(WORKSPACE))


def render_folders() -> list[Path]:
    return sorted({p.parent for p in [*REPO.glob("outputs/render_cuboids/*/provenance.json"),
                                       *REPO.glob("outputs/automation_v1/zstack_median/*/render/provenance.json")]})


def single(value):
    """Some render provenance stores one animal/date as a one-item list."""
    if isinstance(value, list):
        if len(value) != 1:
            raise ValueError(f"render covers several values {value}; one card per scan needs one")
        return value[0]
    return value


def stack_card(render: Path, provenance: dict, stack: dict) -> Path:
    animal, date, scan = single(provenance["animal_id"]), single(provenance["date"]), stack["scan_id"]
    files = {method: render / f"{date}_{scan}__{method}.png" for method in ("A_oblique_mip", "C_depth_compensated")}
    folder = CARDS / f"{animal}_{date}_{scan}"
    folder.mkdir(parents=True, exist_ok=True)
    figure = files["C_depth_compensated"] if files["C_depth_compensated"].is_file() else files["A_oblique_mip"]
    if figure.is_file():
        shutil.copy2(figure, folder / "card.png")
    spacing = stack.get("physical_spacing_zyx_um") or [None, None, None]
    span = stack.get("physical_spans_zyx_um") or [None, None, None]
    band = stack.get("usable_band_um")
    planes = (stack.get("volume_shape_zyx") or [None])[0]
    card = {
        "schema": "dashboard_card/1", "department": "ZStackAnalysis", "tool": "zstack_cuboids",
        "identity": {"animal_id": animal, "date": date, "scan_id": scan},
        "status": "complete", "review": None, "figure": "card.png" if figure.is_file() else None,
        "basics": [single(provenance.get("setup_type")) if single(provenance.get("setup_type")) not in (None, "unknown") else None,
                   stack.get("objective"), f"zoom {stack.get('zoom')}"],
        "summary": [{"label": "평면", "value": planes, "unit": "장"},
                    {"label": "깊이", "value": f"{span[0]:.0f}" if span[0] is not None else None, "unit": "µm"},
                    {"label": "쓸 수 있는 깊이", "value": f"{band[0]:.0f} ~ {band[1]:.0f}" if band else "없음",
                     "unit": "µm" if band else None}],
        "details": [f"평면 간격 {spacing[0]:g} µm · 픽셀 {spacing[1]:.2f} µm · 시야 {span[1]:.0f} µm" if span[1] else "",
                    (f"쓸 수 있는 평면 {stack.get('usable_planes')}장" if stack.get("usable_planes") else "쓸 수 있는 평면 없음")
                    + f" (프레임 상관 {stack.get('frame_corr_threshold')} 이상)",
                    "카드 그림은 방법 C(깊이 보정). 쓸 수 있는 깊이 밖은 잡음이 신호처럼 보일 수 있다."],
        "parameters": {"렌더": provenance.get("pipeline"), "렌더 시각": provenance.get("created_at_utc"),
                       "축 방향 FWHM": f"{stack.get('axial_fwhm_um')} µm", "볼륨": stack.get("volume_path"),
                       "렌더 폴더": relative(render)},
        "links": [{"label": f"{method[0]} {method[2:]}", "path": relative(path)} for method, path in files.items() if path.is_file()]
                 + [{"label": "묶음 격자", "path": relative(render / "cuboid_grid_common_scale.png")}]
                 * (render / "cuboid_grid_common_scale.png").is_file()
                 + [{"label": "provenance.json", "path": relative(render / "provenance.json")}],
        "source": [relative(render)],
    }
    card["details"] = [line for line in card["details"] if line]
    (folder / "card.json").write_text(json.dumps(card, indent=2, ensure_ascii=False))
    return folder


def write_render(render: Path) -> list[Path]:
    provenance = json.loads((render / "provenance.json").read_text())
    return [stack_card(render, provenance, stack) for stack in provenance.get("stacks", [])]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--render", type=Path, help="렌더 폴더 하나만(provenance.json이 있는 곳)")
    args = parser.parse_args()
    if args.render:
        print(write_render(args.render.resolve()))
        return 0
    # 오래된 렌더부터 써서 같은 촬영은 가장 최근 렌더가 남게 한다.
    renders = sorted(render_folders(), key=lambda r: json.loads((r / "provenance.json").read_text()).get("created_at_utc", ""))
    written = {folder for render in renders for folder in write_render(render)}
    print(f"zstack_cuboids {len(written)}장 → {CARDS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
