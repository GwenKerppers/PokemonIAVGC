"""Mostra quais itens o motor já implementa e grava docs/ITEMS_COVERAGE.md."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from vgc_ai.config import PROJECT_ROOT  # noqa: E402
from vgc_ai.engine import catalog  # noqa: E402
from vgc_ai.engine.item_coverage import item_coverage, render_markdown  # noqa: E402


def main():
    try:
        items = catalog.current_entries(catalog.load_json("items"))
    except FileNotFoundError:
        items = None
    cov = item_coverage(items, also_known=catalog.known_item_ids())
    out = PROJECT_ROOT / "docs" / "ITEMS_COVERAGE.md"
    out.write_text(render_markdown(cov), encoding="utf-8")
    if items is None:
        print("items.json não existe no catálogo (rode scripts/build_catalog.py).")
    else:
        print(f"Itens no catálogo (sem Poké Bolas): {len(cov['done']) + len(cov['pending']) + len(cov['missing'])}")
        print(f"  faltando: {len(cov['missing'])}")
    print(f"  implementados completos: {len(cov['done'])}")
    print(f"  com pendência: {len(cov['pending'])}")
    print(f"\nRelatório completo em {out}")


if __name__ == "__main__":
    main()
