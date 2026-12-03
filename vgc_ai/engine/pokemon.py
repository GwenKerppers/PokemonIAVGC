"""Pokémon dentro do motor de batalha."""
from vgc_ai.engine.registry import to_id

STATS = ("atk", "def", "spa", "spd", "spe")
BOOSTS = STATS + ("accuracy", "evasion")


class BattlePokemon:
    def __init__(self, name, types, stats, *, level=50, ability="", item="",
                 moves=None, gender="N", species=None, weight=100, base_stats=None,
                 ivs=None, evs=None, nature=None):
        self.name = name
        self.species = species or name
        self.weight = weight                  # em hectogramas
        self.base_stats = dict(base_stats or {})   # stats base da espécie (Beat Up usa o Atk)
        self.ivs = dict(ivs) if ivs else None      # usados por recalc_stats (mudança de forma)
        self.evs = dict(evs) if evs else None
        self.nature = nature
        self.stat_points = None               # Stat Points (Champions); None = EV/IV do jogo base
        self.pending_carry = None             # o que Baton Pass/Shed Tail passam ao reserva
        self.types = [t.capitalize() for t in types]
        self.base_types = list(self.types)    # tipos originais (voltam ao sair de campo)
        self.base_moves = None                # golpes originais enquanto Mimic mudou algum slot
        self.tera_type = None                 # tipo Tera escolhido no time (None = sem Tera)
        self.terastallized = None             # tipo Tera ativo (None = ainda não terastalizou)
        self.mega = None                      # `MegaForme` que a Mega Stone segurada habilita (None = sem Mega)
        self.mega_evolved = False             # já fez a Mega Evolution (permanente, não reverte nem ao desmaiar)
        self.transform_backup = None          # estado original enquanto está sob Transform
        self.stats = dict(stats)              # hp, atk, def, spa, spd, spe (finais)
        self.max_hp = self.stats["hp"]
        self.hp = self.max_hp
        self.level = level
        self.ability = to_id(ability)
        self.item = to_id(item)
        self.item_state = {}                  # estado do item (zerado ao perder/gastar)
        self.last_item = ""                   # último item gasto (Recycle, Harvest...)
        self.ate_berry = False                # comeu berry desde que entrou (Belch)
        self.used_item_this_turn = False      # gastou o item neste turno (Pickup)
        self.moves = list(moves or [])
        self.gender = gender
        self.boosts = {b: 0 for b in BOOSTS}
        self.status = None                    # brn par slp frz psn tox
        self.status_state = {}
        self.volatiles = {}
        self.ability_state = {}               # persiste durante a batalha inteira
        self.side = None
        self.fainted = False
        self.active_turns = 0
        self.pp = {}                          # id do golpe -> PP restante (preenchido ao usar)
        self.last_move = None
        self.move_actions = 0                 # golpes usados desde que entrou em campo
        self.moved_this_turn = False
        self.hurt_this_turn = 0               # HP perdido por golpes neste turno
        self.attacked_by = []                 # (atacante, categoria, dano, golpe) neste turno
        self.times_attacked = 0               # golpes que o atingiram na batalha (Rage Fist)
        self.last_move_failed = False

    def current_types(self):
        """Tipos em vigor (Roost tira Voador por um turno)."""
        types = list(self.types)
        if "roost" in self.volatiles and "Flying" in types:
            types.remove("Flying")
            if not types:
                types = ["Normal"]
        return types

    def has_type(self, t):
        return t.capitalize() in self.current_types()

    @property
    def hp_fraction(self):
        return self.hp / self.max_hp

    def recalc_stats(self, base_stats, *, hp=False, hp_mode="scale"):
        """Recalcula os stats com novos stats base (mudança de forma), mantendo IV/EV/natureza/nível.

        O HP máximo só muda com `hp=True`. `hp_mode="scale"`: o HP atual acompanha a proporção;
        `hp_mode="difference"`: o HP atual ganha ou perde a diferença do máximo, mantendo o dano já
        sofrido (é o `updateMaxHp` do Showdown, usado na Mega Evolução). Sem IV/EV/natureza
        guardados usa IV 31, EV 0 e natureza neutra.
        """
        from vgc_ai.engine.stats import BATTLE_STATS, compute_stats, compute_stats_sp
        if self.stat_points is not None:
            new = compute_stats_sp(base_stats, self.stat_points, self.nature or "Hardy")
        else:
            new = compute_stats(base_stats, self.ivs, self.evs, self.nature or "Hardy", self.level)
        for s in BATTLE_STATS:
            self.stats[s] = new[s]
        if hp and new["hp"] != self.max_hp:
            if hp_mode == "difference":
                scaled = max(1, new["hp"] - (self.max_hp - self.hp)) if self.hp > 0 else 0
            else:
                scaled = max(1, self.hp * new["hp"] // self.max_hp) if self.hp else 0
            self.stats["hp"] = self.max_hp = new["hp"]
            self.hp = scaled
        self.base_stats = dict(base_stats)

    def __repr__(self):
        return f"<{self.name} {self.hp}/{self.max_hp}>"
