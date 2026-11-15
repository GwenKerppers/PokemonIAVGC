"""Mostra quais abilities do catálogo o motor já implementa e grava docs/COVERAGE.md."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from vgc_ai.config import PROJECT_ROOT  # noqa: E402
from vgc_ai.engine import catalog  # noqa: E402
from vgc_ai.engine.coverage import ability_coverage, render_markdown  # noqa: E402


def main():
    abilities = catalog.load_abilities()
    cov = ability_coverage(abilities)
    total_moves = None
    try:
        moves = catalog.load_moves()          # também valida a leitura dos dados reais
        total_moves = len(moves)
    except FileNotFoundError:
        pass
    md = render_markdown(cov, total_moves)
    out = PROJECT_ROOT / "docs" / "COVERAGE.md"
    out.write_text(md, encoding="utf-8")
    print(f"Abilities no catálogo: {len(abilities)}")
    print(f"  completas: {len(cov['done'])}")
    print(f"  com pendência: {len(cov['pending'])}")
    print(f"  faltando: {len(cov['missing'])}")
    if total_moves is not None:
        print(f"Golpes carregados sem erro: {total_moves}")
    print(f"\nRelatório completo em {out}")


if __name__ == "__main__":
    main()
