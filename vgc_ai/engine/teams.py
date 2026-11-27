"""Gerador de times aleatórios a partir do catálogo local (sem internet, sem PokéAPI/Firestore).

Cada Pokémon sai legal para a Gen 9: espécie atual, ability da espécie, até 4 golpes de um
learnset Gen 9 (incluindo as pré-evoluções), item único no time, tipo Tera, IV 31, EV no padrão
do projeto (252/252 + resto), natureza aleatória e nível 50. Só motor: o catálogo é lido pelos
dados do próprio motor e o RNG é injetável (`random.Random`).
"""
import random

from vgc_ai.engine import catalog
from vgc_ai.engine import items as _items  # noqa: F401  (registra os itens)
from vgc_ai.engine.pokemon import BattlePokemon
from vgc_ai.engine.registry import ABILITIES, ITEMS, ItemBase, to_id
from vgc_ai.engine.stats import BATTLE_STATS, NATURES, STAT_IDS, compute_stats

TYPES = ("Normal", "Fire", "Water", "Electric", "Grass", "Ice", "Fighting", "Poison", "Ground",
         "Flying", "Psychic", "Bug", "Rock", "Ghost", "Dragon", "Dark", "Steel", "Fairy")
DEFAULT_BANNED_TAGS = ("Restricted Legendary", "Mythical")


def random_evs(rng):
    """Mesmo padrão do código antigo: dois stats com 252 e os 6 EV restantes espalhados."""
    evs = {s: 0 for s in STAT_IDS}
    first, second = rng.sample(STAT_IDS, 2)
    evs[first] = evs[second] = 252
    others = [s for s in STAT_IDS if s not in (first, second)]
    remaining = 6
    while remaining > 0:
        step = min(remaining, 4)
        evs[rng.choice(others)] += step
        remaining -= step
    return evs


def _item_is_bound_to_species(item):
    """Itens que só funcionam (ou só ficam) em certas espécies não entram no sorteio comum."""
    return item.species_bound or type(item).can_take is not ItemBase.can_take


class TeamGenerator:
    def __init__(self, rng=None, *, pokedex=None, learnsets=None, moves=None,
                 banned_tags=DEFAULT_BANNED_TAGS, banned_ids=(), only_implemented=True,
                 unsupported_moves=None, include_nfe=False, level=50):
        self.rng = rng or random.Random()
        self.level = level
        self.only_implemented = only_implemented
        self.include_nfe = include_nfe
        raw_dex = pokedex if pokedex is not None else catalog.load_json("pokedex")
        self.pokedex = catalog.current_entries(raw_dex) if pokedex is None else dict(pokedex)
        self.learnsets = learnsets if learnsets is not None else catalog.load_json("learnsets")
        self.moves = moves if moves is not None else catalog.load_moves()
        if unsupported_moves is None:
            unsupported_moves = self._pending_moves() if only_implemented and moves is None else set()
        self.unsupported_moves = set(unsupported_moves)
        self.banned_tags = set(banned_tags)
        self.banned_ids = {to_id(b) for b in banned_ids}
        self._legal_cache = {}
        self.pool = [sid for sid, e in self.pokedex.items() if self._usable_species(sid, e)]

    # ------------------------------------------------------------------ dados
    @staticmethod
    def _pending_moves():
        from vgc_ai.engine.move_coverage import classify_moves
        cls = classify_moves(catalog.load_json("moves"))
        return {to_id(n) for names in cls["by_reason"].values() for n in names}

    def _required_items(self, entry):
        req = entry.get("requiredItems") or ([entry["requiredItem"]] if entry.get("requiredItem") else [])
        return [to_id(r) for r in req]

    def _learnset_of(self, sid, entry):
        if sid in self.learnsets:
            return sid
        base = to_id(entry.get("baseSpecies") or "")
        return base if base in self.learnsets else None

    def _usable_species(self, sid, e):
        if "baseStats" not in e or e.get("battleOnly") or e.get("isCosmeticForme"):
            return False
        if sid in self.banned_ids or self.banned_tags & set(e.get("tags", [])):
            return False
        if not self.include_nfe and e.get("evos"):         # só espécies que não evoluem mais
            return False
        if self._learnset_of(sid, e) is None:
            return False
        req = self._required_items(e)
        if req and not any(r in ITEMS for r in req):
            return False                                  # forma presa a um item que o motor não tem
        return bool(self.legal_moves(sid))

    def legal_moves(self, sid):
        """Ids de golpes Gen 9 que a espécie (e suas pré-evoluções) podem ter e o motor entende."""
        if sid in self._legal_cache:
            return self._legal_cache[sid]
        found, seen, stack = set(), set(), [sid]
        while stack:
            cur = stack.pop()
            if cur in seen or cur not in self.pokedex and cur not in self.learnsets:
                continue
            seen.add(cur)
            entry = self.pokedex.get(cur, {})
            src = self._learnset_of(cur, entry) if entry else cur
            for mid, sources in (self.learnsets.get(src, {}).get("learnset", {}) or {}).items():
                if any(s.startswith("9") for s in sources):
                    found.add(mid)
            prevo = entry.get("prevo")
            if prevo:
                stack.append(to_id(prevo))
        legal = sorted(m for m in found if m in self.moves and m not in self.unsupported_moves)
        self._legal_cache[sid] = legal
        return legal

    def abilities_of(self, entry):
        names = [n for slot, n in entry.get("abilities", {}).items() if slot != "S"]
        if self.only_implemented:
            ok = [n for n in names if to_id(n) in ABILITIES]
            names = ok or names
        return names

    # --------------------------------------------------------------- sorteio
    def _pick_moves(self, sid):
        legal = self.legal_moves(sid)
        picked = self.rng.sample(legal, min(4, len(legal)))
        damaging = [m for m in legal if self.moves[m].category != "Status"]
        if damaging and not any(self.moves[m].category != "Status" for m in picked):
            picked[self.rng.randrange(len(picked))] = self.rng.choice(damaging)
        return [self.moves[m].copy() for m in dict.fromkeys(picked)]

    def _item_pool(self, taken):
        return [name for iid, it in ITEMS.items()
                if iid not in taken and not _item_is_bound_to_species(it) for name in [it.name]]

    def pokemon(self, species_id=None, *, taken_items=()):
        sid = species_id or self.rng.choice(self.pool)
        entry = self.pokedex[sid]
        taken = {to_id(i) for i in taken_items}
        required = [r for r in self._required_items(entry) if r in ITEMS and r not in taken]
        item = ITEMS[self.rng.choice(required)].name if required else self.rng.choice(self._item_pool(taken))
        ability = self.rng.choice(self.abilities_of(entry))
        nature = self.rng.choice(sorted(NATURES))
        evs = random_evs(self.rng)
        ivs = {s: 31 for s in STAT_IDS}
        base = dict(entry["baseStats"])
        stats = compute_stats(base, ivs, evs, nature, self.level)
        p = BattlePokemon(entry["name"], entry["types"], stats, level=self.level, ability=ability,
                          item=item, moves=self._pick_moves(sid), species=entry["name"],
                          weight=int(round(entry.get("weightkg", 10) * 10)), base_stats=base,
                          ivs=ivs, evs=evs, nature=nature)
        p.tera_type = self.rng.choice(TYPES)
        return p

    def team(self, size=6):
        """`size` Pokémon sem espécie nem item repetidos."""
        team, species, items = [], set(), set()
        guard = 0
        while len(team) < size:
            guard += 1
            if guard > 500:
                raise RuntimeError("não consegui montar o time (pool pequeno demais?)")
            sid = self.rng.choice(self.pool)
            dex = self.pokedex[sid].get("num")
            if (dex or sid) in species:
                continue
            p = self.pokemon(sid, taken_items=items)
            species.add(dex or sid)
            items.add(p.item)
            team.append(p)
        return team
