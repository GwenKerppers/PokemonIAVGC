"""Gera o catálogo do Pokémon Champions (data/catalog/champions/) a partir do Pokémon Showdown.

O Showdown tem os mods `champions` (regulação atual) e `championsregmb` (a anterior): dados, regras e
mecânicas do Champions já com as heranças aplicadas. Este script baixa o Showdown, compila o simulador
e roda `scripts/export_showdown_catalog.js`, que exporta os dados e calcula, com o validador do próprio
Showdown, quais espécies e Megas são legais em cada regulação.

    python scripts/build_champions_catalog.py                  # o commit mais recente do Showdown
    python scripts/build_champions_catalog.py --commit HASH    # fixa um commit (reprodutível)
    python scripts/build_champions_catalog.py --skip-build     # reaproveita o Showdown já compilado

Precisa de internet (primeira vez), `git`, `node` (22 ou mais novo) e `npm`. O Showdown fica em
`.cache/showdown` (fora do git). O commit usado é gravado em `data/catalog/champions/meta.json`.
"""
import argparse
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPO_URL = "https://github.com/smogon/pokemon-showdown.git"
OUT = PROJECT_ROOT / "data" / "catalog" / "champions"
FROZEN = PROJECT_ROOT / "scripts" / "champions_frozen_pools.json"
CACHE = PROJECT_ROOT / ".cache" / "showdown"


def run(cmd, cwd=None, capture=False):
    print("  $", " ".join(map(str, cmd)))
    result = subprocess.run(cmd, cwd=cwd, check=True, text=True, capture_output=capture)
    return result.stdout.strip() if capture else None


def need(tool):
    if shutil.which(tool) is None:
        sys.exit(f"'{tool}' não encontrado no PATH (precisa de git, node 22+ e npm).")


def fetch_showdown(directory, commit):
    """Deixa `directory` com o Showdown no `commit` (ou no mais recente) e devolve (hash, data)."""
    if not (directory / ".git").exists():
        directory.parent.mkdir(parents=True, exist_ok=True)
        run(["git", "clone", "--depth", "1", REPO_URL, str(directory)])
    if commit:
        run(["git", "fetch", "--depth", "1", "origin", commit], cwd=directory)
        run(["git", "checkout", "-q", "FETCH_HEAD"], cwd=directory)
    else:
        run(["git", "fetch", "--depth", "1", "origin", "master"], cwd=directory)
        run(["git", "checkout", "-q", "FETCH_HEAD"], cwd=directory)
    head = run(["git", "rev-parse", "HEAD"], cwd=directory, capture=True)
    date = run(["git", "log", "-1", "--format=%cs"], cwd=directory, capture=True)
    return head, date


def compile_showdown(directory):
    if not (directory / "node_modules").exists():
        run(["npm", "install", "--no-audit", "--no-fund", "--loglevel=error"], cwd=directory)
    run(["node", "build"], cwd=directory)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--showdown-dir", default=str(CACHE), help="onde fica (ou ficará) o checkout do Showdown")
    ap.add_argument("--commit", help="commit do Showdown a usar (padrão: o mais recente)")
    ap.add_argument("--skip-build", action="store_true", help="não baixa nem compila: usa o checkout como está")
    ap.add_argument("--out", default=str(OUT), help="pasta de saída do catálogo")
    args = ap.parse_args(argv)

    for tool in ("git", "node", "npm"):
        need(tool)
    directory = Path(args.showdown_dir)
    if args.skip_build:
        if not (directory / "dist" / "sim").exists():
            sys.exit(f"{directory}/dist/sim não existe: rode sem --skip-build para baixar e compilar.")
        head = run(["git", "rev-parse", "HEAD"], cwd=directory, capture=True)
        date = run(["git", "log", "-1", "--format=%cs"], cwd=directory, capture=True)
    else:
        print("Baixando e compilando o Pokémon Showdown...")
        head, date = fetch_showdown(directory, args.commit)
        compile_showdown(directory)

    print(f"Exportando o catálogo (Showdown {head[:10]}, {date})...")
    out = Path(args.out)
    tmp = out.with_name(out.name + ".tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    run(["node", str(PROJECT_ROOT / "scripts" / "export_showdown_catalog.js"), str(directory), str(tmp),
         "--commit", head, "--date", date, "--frozen", str(FROZEN)])
    if out.exists():
        shutil.rmtree(out)
    tmp.rename(out)
    print(f"Catálogo do Champions salvo em {out}")


if __name__ == "__main__":
    main()
