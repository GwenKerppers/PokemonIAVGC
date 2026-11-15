"""Classifica os golpes do catálogo e grava docs/MOVES_COVERAGE.md."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from vgc_ai.config import PROJECT_ROOT  # noqa: E402
from vgc_ai.engine import catalog  # noqa: E402
from vgc_ai.engine.move_coverage import classify_moves, render_markdown  # noqa: E402


def main():
    cls = classify_moves(catalog.load_json("moves"))
    out = PROJECT_ROOT / "docs" / "MOVES_COVERAGE.md"
    out.write_text(render_markdown(cls), encoding="utf-8")
    print(f"Golpes no catálogo: {cls['total']}")
    print(f"  prontos só com os dados: {len(cls['ready_data'])}")
    print(f"  prontos com regra própria: {len(cls['ready_special'])}")
    print(f"  pendentes: {len(cls['pending'])}")
    if cls["by_reason"]:
        print("\nPendências por motivo:")
        for reason, names in sorted(cls["by_reason"].items(), key=lambda kv: -len(kv[1]))[:25]:
            print(f"  {reason}: {len(names)}")
    print(f"\nRelatório completo em {out}")


if __name__ == "__main__":
    main()
