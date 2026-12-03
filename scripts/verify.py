"""Verificação geral do projeto: roda tudo que dá para checar sem internet nem GPU.

Uso, a partir da raiz do projeto:
    python scripts/verify.py

Checagens:
  1. testes automatizados (unittest);
  2. isolamento do motor: vgc_ai/engine não pode importar o código antigo
     (models, battle, data, ai) nem TensorFlow/Firebase/pokebase;
  3. catálogo: arquivos existem e todos os golpes carregam;
  4. relatórios de cobertura: regenera docs/COVERAGE.md, MOVES_COVERAGE.md e ITEMS_COVERAGE.md
     e avisa se estavam desatualizados;
  5. registros: abilities/golpes/itens registrados que não existem no catálogo;
  6. fuzz rápido: 30 batalhas aleatórias em singles e 30 em duplas (sem exceções).

Sai com código 1 se algo falhar. Avisos (⚠) não derrubam a verificação.
"""
import ast
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FORBIDDEN_PREFIXES = (
    "vgc_ai.models", "vgc_ai.battle", "vgc_ai.data", "vgc_ai.ai",
    "tensorflow", "firebase_admin", "google.cloud", "pokebase",
)
REPORT_DOCS = ("docs/COVERAGE.md", "docs/MOVES_COVERAGE.md", "docs/ITEMS_COVERAGE.md")

failures = []
warnings = []


def ok(msg):
    print(f"  ✔ {msg}")


def fail(msg):
    failures.append(msg)
    print(f"  ✘ {msg}")


def warn(msg):
    warnings.append(msg)
    print(f"  ⚠ {msg}")


def check_tests():
    print("1. Testes automatizados")
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."],
        cwd=ROOT, capture_output=True, text=True)
    tail = [ln for ln in proc.stderr.strip().splitlines() if ln.strip()]
    ran = next((ln for ln in tail if ln.startswith("Ran ")), "")
    if proc.returncode == 0:
        ok(f"{ran} — OK")
    else:
        fail("testes falharam:\n" + "\n".join(tail[-25:]))


def _imports(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield a.name, node.lineno
        elif isinstance(node, ast.ImportFrom) and node.module:
            yield node.module, node.lineno


def check_engine_isolation():
    print("2. Isolamento do motor e da IA (vgc_ai/engine, vgc_ai/rl)")
    bad = []
    for pkg in ("engine", "rl"):
        for path in sorted((ROOT / "vgc_ai" / pkg).rglob("*.py")):
            for mod, line in _imports(path):
                if mod.startswith(FORBIDDEN_PREFIXES):
                    bad.append(f"{path.relative_to(ROOT)}:{line} importa {mod}")
    if bad:
        fail("o motor/IA importa código antigo/pesado:\n    " + "\n    ".join(bad))
    else:
        ok("engine e rl não importam models/battle/data/ai nem TensorFlow/Firebase/pokebase")


def check_catalog():
    print("3. Catálogo")
    try:
        from vgc_ai.engine import catalog
        moves = catalog.load_moves()
        abilities = catalog.load_abilities()
        pokedex = catalog.load_json("pokedex")
        catalog.load_json("learnsets")
        ok(f"{len(moves)} golpes, {len(abilities)} abilities, {len(pokedex)} entradas no pokédex")
        return moves, abilities
    except FileNotFoundError as e:
        fail(str(e))
    except Exception as e:  # noqa: BLE001
        fail(f"erro ao ler o catálogo: {type(e).__name__}: {e}")
    return None, None


def check_champions_catalog():
    """Catálogo do Pokémon Champions (gerado do mod `champions` do Showdown): presente e coerente."""
    print("3b. Catálogo do Pokémon Champions")
    try:
        from vgc_ai.engine import catalog
        with catalog.using_ruleset("champions"):
            meta = catalog.load_meta()
            reg = catalog.load_regulation()
            moves = catalog.load_moves()
            dex = catalog.load_json("pokedex")
            missing = [s for s in reg["species"] + reg["megas"] if s not in dex]
        if missing:
            fail(f"{len(missing)} espécies legais ({reg['id']}) fora do pokédex do Champions, ex.: {missing[:3]}")
            return
        ok(f"regulação {reg['id']}: {len(reg['species'])} espécies e {len(reg['megas'])} Megas legais, {len(moves)} golpes "
           f"(Showdown {meta['showdown_commit'][:10]}, {meta['showdown_commit_date']})")
    except ValueError as e:
        fail(str(e))
    except FileNotFoundError as e:
        warn(f"{e} (catálogo do Champions ausente)")
    except Exception as e:  # noqa: BLE001
        fail(f"erro ao ler o catálogo do Champions: {type(e).__name__}: {e}")


def check_reports():
    print("4. Relatórios de cobertura")
    before = {}
    for rel in REPORT_DOCS:
        p = ROOT / rel
        before[rel] = p.read_text(encoding="utf-8") if p.exists() else None
    for script in ("scripts/coverage_report.py", "scripts/moves_report.py", "scripts/items_report.py"):
        proc = subprocess.run([sys.executable, script], cwd=ROOT, capture_output=True, text=True)
        if proc.returncode != 0:
            fail(f"{script} falhou:\n{proc.stderr[-600:]}")
            return
    for rel in REPORT_DOCS:
        after = (ROOT / rel).read_text(encoding="utf-8")
        if before[rel] is None:
            warn(f"{rel} não existia; foi gerado agora")
        elif before[rel] != after:
            warn(f"{rel} estava desatualizado; foi regenerado (inclua no commit)")
        else:
            ok(f"{rel} em dia")


def check_registries(moves, abilities):
    print("5. Registros x catálogo")
    if moves is None or abilities is None:
        warn("pulado (catálogo não carregou)")
        return
    import vgc_ai.engine.abilities  # noqa: F401
    from vgc_ai.engine.registry import ABILITIES
    from vgc_ai.engine.special_moves import SPECIAL_MOVES
    from vgc_ai.engine.registry import to_id

    ab_ids = {to_id(v.get("name", k)) for k, v in abilities.items()} | set(abilities)
    ghost_ab = sorted(i for i in ABILITIES if i not in ab_ids)
    if ghost_ab:
        warn(f"{len(ghost_ab)} abilities registradas fora do catálogo Gen 9 "
             f"(conferir o nome): {', '.join(ghost_ab[:8])}{'…' if len(ghost_ab) > 8 else ''}")
    else:
        ok("todas as abilities registradas existem no catálogo")

    from vgc_ai.engine.registry import ITEMS
    try:
        from vgc_ai.engine import catalog as _cat
        item_cat = _cat.current_entries(_cat.load_json("items"))
    except FileNotFoundError:
        item_cat = None
        warn("items.json ausente do catálogo: rode `python scripts/build_catalog.py` (internet) "
             "para validar os itens e ver o que falta")
    if item_cat is not None:
        known = {to_id(v.get("name", k)) for k, v in item_cat.items()} | _cat.known_item_ids()
        ghost_it = sorted(i for i in ITEMS if i not in known)
        if ghost_it:
            warn(f"{len(ghost_it)} itens registrados fora do catálogo Gen 9 "
                 f"(conferir o nome): {', '.join(ghost_it[:8])}{'…' if len(ghost_it) > 8 else ''}")
        else:
            ok("todos os itens registrados existem no catálogo")

    ghost_mv = sorted(i for i in SPECIAL_MOVES if i not in moves)
    if ghost_mv:
        warn(f"{len(ghost_mv)} golpes especiais fora do catálogo Gen 9: "
             f"{', '.join(ghost_mv[:8])}{'…' if len(ghost_mv) > 8 else ''}")
    else:
        ok("todos os golpes com regra própria existem no catálogo")


def check_fuzz():
    print("6. Batalhas aleatórias (fuzz rápido)")
    for active in (1, 2):
        proc = subprocess.run([sys.executable, "scripts/fuzz_battles.py", "30", str(active), "900"],
                              cwd=ROOT, capture_output=True, text=True)
        first = (proc.stdout.strip().splitlines() or ["(sem saída)"])[0]
        if proc.returncode == 0:
            ok(first)
        else:
            fail("o motor lançou exceção em batalha aleatória:\n    " + proc.stdout.strip().replace("\n", "\n    ")
                 + proc.stderr[-300:])


def check_fuzz_champions():
    print("6b. Batalhas aleatórias no Pokémon Champions (Mega Evolution, Stat Points)")
    for active in (1, 2):
        proc = subprocess.run([sys.executable, "scripts/fuzz_battles.py", "30", str(active), "900"], cwd=ROOT,
                              capture_output=True, text=True, env={**os.environ, "VGC_RULESET": "champions"})
        first = (proc.stdout.strip().splitlines() or ["(sem saída)"])[0]
        if proc.returncode == 0:
            ok(first)
        else:
            fail("o motor lançou exceção em batalha aleatória do Champions:\n    " + proc.stdout.strip().replace("\n", "\n    ")
                 + proc.stderr[-300:])


def main():
    print(f"Verificando {ROOT.name}\n")
    check_tests()
    check_engine_isolation()
    moves, abilities = check_catalog()
    check_champions_catalog()
    check_reports()
    check_registries(moves, abilities)
    if moves is not None:
        check_fuzz()
        check_fuzz_champions()
    print()
    if failures:
        print(f"FALHOU: {len(failures)} problema(s), {len(warnings)} aviso(s).")
        sys.exit(1)
    print(f"OK — nenhuma falha, {len(warnings)} aviso(s).")


if __name__ == "__main__":
    main()
