"""Núcleo do motor: estado da batalha, despacho de eventos e primitivas.

Toda ability (e, depois, item/golpe/condição) é um conjunto de ganchos
`on_<evento>`. O motor chama `run_event(...)`, que percorre os Pokémon em
campo e executa os ganchos aplicáveis. Assim cada efeito vive num lugar só.
"""
import random

from vgc_ai.engine import typechart
from vgc_ai.engine import volatiles  # noqa: F401  (registra os voláteis)
from vgc_ai.engine import items  # noqa: F401  (registra os itens)
from vgc_ai.engine.conditions import CONDITIONS, DURATIONS, MAX_LAYERS, VOLATILE_TURNS
from vgc_ai.engine.modifiers import chain, modify
from vgc_ai.engine.pokemon import BOOSTS
from vgc_ai.engine.registry import ABILITIES, ITEMS

# chain: handlers chamam ctx.chain_modify; relay: handlers podem retornar um novo
# valor (ou False para bloquear); void: só executam.
EVENT_MODES = {
    "switch_in": "void", "end": "void", "residual": "void", "weather": "void",
    "damaging_hit": "void", "after_boost": "void", "after_set_status": "void",
    "try_hit": "relay", "set_status": "relay", "try_add_volatile": "relay",
    "change_boost": "relay", "try_boost": "relay", "modify_boost": "relay",
    "damage": "relay", "immunity": "relay", "modify_move": "relay",
    "modify_type": "relay", "modify_priority": "relay",
    "modify_weather_duration": "relay", "try_heal": "relay", "modify_stab": "relay",
    "critical_hit": "relay", "modify_crit_ratio": "relay", "trap_pokemon": "relay",
    "drag_out": "relay", "modify_weight": "relay", "modify_secondaries": "relay",
    "switch_out": "void", "prepare_hit": "void", "side_condition_start": "void",
    "try_move": "relay", "redirect_target": "relay", "before_move": "relay", "disable_move": "relay",
    "after_move": "void", "flinch": "void", "fractional_priority": "relay", "faint": "void", "faint_by": "void", "field_change": "void",
    "update": "void", "terastallize": "void", "mega_evolve": "void", "miss": "void", "lose_item": "void", "eat_item": "void", "try_take_item": "relay", "use_item": "void", "try_eat_item": "relay",
    "modify_terrain_duration": "relay", "modify_side_duration": "relay",
    "base_power": "chain", "modify_damage": "chain", "accuracy": "chain",
    "modify_atk": "chain", "modify_def": "chain", "modify_spa": "chain",
    "modify_spd": "chain", "modify_spe": "chain",
}

CONDITIONS_FIRST = {"try_hit"}
PRIMAL_WEATHERS = ("desolateland", "primordialsea", "deltastream")
SUN = ("sunnyday", "desolateland")
RAIN = ("raindance", "primordialsea")
BOOST_TABLE = [1, 1.5, 2, 2.5, 3, 3.5, 4]
ACC_TABLE = [1, 4 / 3, 5 / 3, 2, 7 / 3, 8 / 3, 3]


class EventCtx:
    def __init__(self, battle, event, **kw):
        self.battle = battle
        self.event = event
        self.subject = None
        self.attacker = None
        self.defender = None
        self.move = None
        self.effect = ""
        self.source = None
        self.relay = None
        self.holder = None        # quem possui a ability que está rodando
        self.modifier = 4096
        self.crit = False
        self.type_mod = 0
        self.damage = 0
        self.hits = []            # after_move: HitResult de cada alvo atingido
        self.by = ""              # eat_item: golpe que fez comer (bugbite, fling...)
        self.hp_before = None
        self.effect_type = ""
        self.side = None
        self.cond_side = None
        self.cond_state = None
        for k, v in kw.items():
            setattr(self, k, v)

    def chain_modify(self, numerator, denominator=1):
        self.modifier = chain(self.modifier, numerator, denominator)


class Side:
    def __init__(self, name, team, active_count=2):
        self.name = name
        self.team = team
        self.conditions = {}
        self.slot_conditions = {}            # (slot, id) -> estado (Wish, Future Sight...)
        self.fainted_this_turn = False       # algum Pokémon do lado desmaiou neste turno
        self.fainted_last_turn = False       # ... no turno anterior (Retaliate)
        self.tera_used = False               # o lado já terastalizou (uma vez por batalha)
        self.mega_used = False               # o lado já fez a Mega Evolução (uma vez por batalha)
        self.active = team[:active_count]
        for p in team:
            p.side = self


class Battle:
    def __init__(self, team1, team2, active_count=2, rng=None, verbose=False, rules=None):
        from vgc_ai.engine.rules import current_rules
        self.rules = rules or current_rules()    # mecânicas do ruleset: Tera (gen9) ou Mega Evolution (champions)
        self.sides = [Side("p1", team1, active_count), Side("p2", team2, active_count)]
        self.rng = rng or random.Random()
        self.verbose = verbose
        self.logs = []
        self.field_weather = ""
        self.weather_turns = None
        self.terrain = ""
        self.terrain_turns = None
        self.pseudo_weather = {}
        self.catalog_items = {}              # dados do catálogo de itens (Fling usa `fling`)
        self.pending_switches = []           # (Pokémon, 'choose'|'drag') pedidos por itens (Eject Button...)
        self._item_lock = set()              # ids de Pokémon usando item agora (evita reentrada)
        self.turn = 0
        self.move_ignores_ability = None     # atacante cujo golpe ignora abilities (Photon Geyser...)
        self.turn_moves = []                 # ids dos golpes usados neste turno (em ordem)
        self.turn_pending = set()            # Pokémon que ainda vão agir neste turno
        self.current_actions = {}            # Pokémon -> ação escolhida neste turno
        self.turn_queue = []                 # fila de ações do turno em andamento
        self.turn_index = 0
        self.last_move_used = None
        self.catalog_moves = {}              # id -> Move (Metronome, Copycat); preencha com catalog.load_moves()

    # ---------------------------------------------------------------- utilidades
    def log(self, msg):
        self.logs.append(msg)
        if self.verbose:
            print(msg)

    def chance(self, numerator, denominator):
        return self.rng.randrange(denominator) < numerator

    def active_pokemon(self):
        return [p for s in self.sides for p in s.active if p and not p.fainted]

    def foes(self, p):
        return [q for q in self.active_pokemon() if q.side is not p.side]

    def allies(self, p):
        return [q for q in self.active_pokemon() if q.side is p.side and q is not p]

    def weather(self):
        """Clima efetivo (Cloud Nine / Air Lock o anulam)."""
        if not self.field_weather:
            return ""
        for p in self.active_pokemon():
            ab = self.ability_of(p)
            if ab and ab.suppresses_weather:
                return ""
        return self.field_weather

    # ------------------------------------------------------------------ abilities
    def _gas_suppressed(self, p):
        """Anulada por Gastro Acid ou Neutralizing Gas (Ability Shield protege)."""
        if p.item == "abilityshield":
            return False
        if "gastroacid" in p.volatiles:
            return True
        return any(q is not p and q.ability == "neutralizinggas" and "gastroacid" not in q.volatiles
                   for q in self.active_pokemon())

    def ability_of(self, p, attacker=None):
        """Objeto da ability ativa de p (ou None se anulada/ausente)."""
        ab = ABILITIES.get(p.ability)
        if not ab:
            return None
        if ab.suppressible and self._gas_suppressed(p):
            return None
        if attacker is not None and attacker is not p and ab.breakable:
            aab = ABILITIES.get(attacker.ability)
            if aab and aab.ignores_target_abilities and not attacker.fainted:
                return None
        if ab.breakable and self.move_ignores_ability not in (None, p):
            return None
        return ab

    # ---------------------------------------------------------------------- itens
    def ignoring_item(self, p):
        """True se o item de p não funciona (Embargo, Magic Room, Klutz)."""
        if "embargo" in p.volatiles or "magicroom" in self.pseudo_weather:
            return True
        ab = ABILITIES.get(p.ability)
        if ab and ab.ignores_item and not (ab.suppressible and self._gas_suppressed(p)):
            it = ITEMS.get(p.item)
            return not (it and it.ignore_klutz)
        return False

    def item_of(self, p):
        """Objeto do item ativo de p (ou None se sem item, desconhecido ou ignorado)."""
        it = ITEMS.get(p.item) if p.item else None
        if it is None or self.ignoring_item(p):
            return None
        return it

    def has_item(self, p, *ids):
        """True se p segura (e pode usar) um destes itens."""
        return bool(p.item) and p.item in ids and not self.ignoring_item(p)

    def take_item(self, p):
        """Tira o item de p sem gastá-lo (Knock Off, Trick). Devolve o id tirado ou ''."""
        taken, p.item, p.item_state = p.item, "", {}
        if taken:
            self.log(f"{p.name} perdeu {taken}.")
            self.run_event("lose_item", subject=p, effect=taken)
        return taken

    def set_item(self, p, item_id):
        old = p.item
        p.item, p.item_state = item_id, {}
        if old and old != item_id:
            self.run_event("lose_item", subject=p, effect=old)

    def consume_item(self, p):
        """Remove o item de p como gasto (last_item, evento use_item), sem executar `on_use`."""
        used = p.item
        if not used:
            return ""
        p.last_item, p.item, p.item_state = used, "", {}
        p.used_item_this_turn = True
        self.run_event("use_item", subject=p, effect=used)
        return used

    def item_removable(self, holder):
        """False se o item de holder está preso a ele (ex.: Booster Energy em Pokémon Paradoxo, ou a
        Mega Stone da própria espécie: o `onTakeItem` das pedras no Showdown)."""
        if holder.mega is not None and holder.item == holder.mega.stone:
            return False
        it = ITEMS.get(holder.item) if holder.item else None
        return it is None or it.can_take(self, holder)

    def can_take_item(self, holder, taker=None, move=None):
        """True se o item de `holder` pode ser tirado por `taker` (Sticky Hold, itens presos)."""
        if not holder.item:
            return False
        if not self.item_removable(holder):
            return False
        return self.run_event("try_take_item", subject=holder, source=taker, move=move,
                              relay=True) is not False

    def steal_item(self, holder, taker=None, move=None):
        """Tira o item de `holder` se permitido (Knock Off, Thief). Devolve o id ou ''."""
        if not self.can_take_item(holder, taker, move):
            return ""
        return self.take_item(holder)

    def use_item(self, p):
        """Gasta o item de p (Focus Sash, Weakness Policy...). Devolve o id gasto ou ''."""
        it = self.item_of(p)
        if it is None:
            return ""
        used = p.item
        self.log(f"{p.name} usou {it.name}.")
        self._item_lock.add(id(p))
        try:
            fn = getattr(it, "on_use", None)
            if fn is not None:
                fn(self, p)
            p.last_item, p.item, p.item_state = used, "", {}
            p.used_item_this_turn = True
        finally:
            self._item_lock.discard(id(p))
        self.run_event("use_item", subject=p, effect=used)
        return used

    def eat_item(self, p, *, force=False):
        """p come a berry que segura. False se não há berry ou Unnerve impede (a menos que force)."""
        it = ITEMS.get(p.item) if p.item else None
        if it is None or not it.is_berry:
            return False
        if not force and self.run_event("try_eat_item", subject=p, relay=True) is False:
            return False
        used = p.item
        self.log(f"{p.name} comeu {it.name}.")
        self._item_lock.add(id(p))
        try:
            fn = getattr(it, "on_eat", None)
            if fn is not None:
                fn(self, p)
            p.last_item, p.item, p.item_state = used, "", {}
            p.ate_berry = True
            p.used_item_this_turn = True
        finally:
            self._item_lock.discard(id(p))
        self.run_event("eat_item", subject=p, effect=used, by="")
        self.run_event("use_item", subject=p, effect=used)
        return True

    def eat_stolen_berry(self, eater, berry_id, by=""):
        """`eater` come uma berry que não era sua (Bug Bite, Pluck, Fling): só o efeito da berry."""
        it = ITEMS.get(berry_id)
        if it is None or not it.is_berry or eater.fainted:
            return False
        self.log(f"{eater.name} comeu {it.name}.")
        self._item_lock.add(id(eater))
        try:
            fn = getattr(it, "on_eat", None)
            if fn is not None:
                fn(self, eater)
            eater.ate_berry = True
        finally:
            self._item_lock.discard(id(eater))
        self.run_event("eat_item", subject=eater, effect=berry_id, by=by)
        return True

    def request_switch(self, p, kind="choose"):
        """Um item pede troca de p ao fim do golpe: 'choose' (o dono escolhe) ou 'drag' (aleatório)."""
        if not any(q is p for q, _ in self.pending_switches):
            self.pending_switches.append((p, kind))

    def apparent_name(self, p):
        """Nome que um observador vê (Illusion esconde a identidade até a ilusão cair)."""
        return p.ability_state.get("illusion") or p.name

    def update(self, p):
        """Reavalia gatilhos de estado (berries de HP, Lum, White Herb...) de p."""
        if p is None or p.fainted or id(p) in self._item_lock:
            return
        self.run_event("update", subject=p, only=p)

    def update_all(self):
        for p in sorted(self.active_pokemon(), key=lambda q: -q.stats["spe"]):
            self.update(p)

    # ------------------------------------------------------------------- eventos
    def _roles(self, p, ctx, event):
        names = []
        if ctx.subject is p:
            names.append(f"on_{event}")
        if ctx.attacker is p:
            names.append(f"on_attacker_{event}")
        if ctx.defender is p:
            names.append(f"on_defender_{event}")
        if ctx.attacker is not None and p is not ctx.attacker and p.side is ctx.attacker.side:
            names.append(f"on_attacker_ally_{event}")
        if ctx.defender is not None and p is not ctx.defender and p.side is ctx.defender.side:
            names.append(f"on_defender_ally_{event}")
        if ctx.subject is not None and p is not ctx.subject:
            if p.side is ctx.subject.side:
                names.append(f"on_ally_{event}")
            else:
                names.append(f"on_foe_{event}")
        names.append(f"on_any_{event}")
        return names

    def _pokemon_conditions(self, p):
        out = []
        if p.status:
            out.append((p.status, p.status_state))
        out.extend(list(p.volatiles.items()))
        return out

    def run_event(self, event, *, only=None, **kw):
        mode = EVENT_MODES[event]
        ctx = EventCtx(self, event, **kw)
        holders = sorted(self.active_pokemon(), key=lambda p: -p.stats["spe"])
        # quem desmaiou ainda reage ao próprio desmaio/ao golpe que o derrubou
        for extra in (ctx.subject, ctx.defender):
            if extra is not None and extra.fainted and extra not in holders:
                holders.append(extra)
        if only is not None:
            holders = [only]
        initial_none = ctx.relay is None

        def handle(res):
            """True se o evento deve ser interrompido (bloqueado)."""
            if mode in ("relay", "chain"):
                if res is False and mode == "relay":
                    return True
                if res is not None and res is not False:
                    ctx.relay = res
            return False

        def ability_phase():
            for p in holders:
                ab = self.ability_of(p, attacker=ctx.attacker)
                if not ab:
                    continue
                for name in self._roles(p, ctx, event):
                    fn = getattr(ab, name, None)
                    if fn is None:
                        continue
                    ctx.holder = p
                    if handle(fn(ctx)):
                        return True
            return False

        def item_phase():
            for p in holders:
                it = self.item_of(p)
                if it is None:
                    continue
                for name in self._roles(p, ctx, event):
                    fn = getattr(it, name, None)
                    if fn is None:
                        continue
                    ctx.holder = p
                    if handle(fn(ctx)):
                        return True
            return False

        def pokemon_phase():
            """Status e voláteis de cada Pokémon."""
            for p in holders:
                for cid, state in self._pokemon_conditions(p):
                    cond = CONDITIONS.get(cid)
                    if cond is None:
                        continue
                    for name in self._roles(p, ctx, event):
                        fn = getattr(cond, name, None)
                        if fn is None:
                            continue
                        ctx.holder, ctx.cond_state, ctx.cond_side = p, state, None
                        if handle(fn(ctx)):
                            return True
            return False

        def field_phase():
            """Condições de lado e de campo (telas, hazards...), uma vez por evento."""
            if only is not None and event != "switch_in":
                return False
            ctx.holder = None
            sources = [(side, side.conditions) for side in self.sides]
            sources.append((None, self.pseudo_weather))
            for side, conds in sources:
                for cid, state in list(conds.items()):
                    cond = CONDITIONS.get(cid)
                    fn = getattr(cond, f"on_{event}", None) if cond else None
                    if fn is None:
                        continue
                    ctx.cond_side, ctx.cond_state = side, state
                    if handle(fn(ctx)):
                        return True
            return False

        # Protect e guardas de lado valem antes das absorções das abilities
        phases = ([pokemon_phase, field_phase, ability_phase, item_phase] if event in CONDITIONS_FIRST
                  else [ability_phase, item_phase, pokemon_phase, field_phase])
        for phase in phases:
            if phase():
                return False
        if mode == "chain":
            if isinstance(ctx.relay, bool) or ctx.relay is None:
                return ctx.relay
            return modify(ctx.relay, ctx.modifier, 4096) if ctx.modifier != 4096 else ctx.relay
        if mode == "relay":
            return True if initial_none and ctx.relay is None else ctx.relay
        return None

    # --------------------------------------------------------------------- stats
    def get_stat(self, p, stat, *, attacker=None, defender=None, move=None,
                 modified=True, boosted=True, boost_filter=None):
        raw_stat = stat
        if "powertrick" in p.volatiles and stat in ("atk", "def"):
            raw_stat = "def" if stat == "atk" else "atk"
        if "wonderroom" in self.pseudo_weather and stat in ("def", "spd"):
            raw_stat = "spd" if stat == "def" else "def"
        value = p.stats[raw_stat]
        if boosted:
            boosts = dict(p.boosts)
            if modified:
                boosts = self.run_event("modify_boost", subject=p, attacker=attacker,
                                        defender=defender, move=move, relay=boosts)
            stage = boosts[stat]
            if boost_filter == "ignore_all" or \
                    (boost_filter == "ignore_negative" and stage < 0) or \
                    (boost_filter == "ignore_positive" and stage > 0):
                stage = 0
            if stage >= 0:
                value = int(value * BOOST_TABLE[stage])
            else:
                value = int(value / BOOST_TABLE[-stage])
        if modified:
            value = self.run_event(f"modify_{stat}", subject=p, attacker=attacker,
                                   defender=defender, move=move, relay=value)
            w = self.weather()
            if stat == "spd" and w == "sandstorm" and p.has_type("Rock"):
                value = modify(value, 3, 2)
            if stat == "def" and w == "snow" and p.has_type("Ice"):
                value = modify(value, 3, 2)
            if stat == "spe":
                ab = self.ability_of(p)
                if p.status == "par" and not (ab and ab.ignores_par_speed_drop):
                    value = modify(value, 0.5)
                if "tailwind" in p.side.conditions:
                    value = modify(value, 2)
        return max(1, value)

    def get_accuracy(self, move, attacker, defender):
        acc = move.accuracy
        if acc is True:
            return True
        acc = self.run_event("accuracy", attacker=attacker, defender=defender,
                             move=move, relay=acc)
        if acc is True:
            return True
        a_boost = attacker.boosts["accuracy"]
        d_boost = 0 if move.ignore_evasion else defender.boosts["evasion"]
        # Unaware / Keen Eye: ignoram o aumento de evasão do alvo
        aab = self.ability_of(attacker)
        if aab and (aab.id == "unaware" or getattr(aab, "ignores_target_evasion", False)):
            d_boost = 0
        dab = self.ability_of(defender, attacker=attacker)
        if dab and dab.id == "unaware":
            a_boost = 0
        stage = max(-6, min(6, a_boost - d_boost))
        if stage >= 0:
            acc = int(acc * ACC_TABLE[stage])
        else:
            acc = int(acc / ACC_TABLE[-stage])
        return acc

    # ---------------------------------------------------------------- tipos/solo
    def is_grounded(self, p, attacker=None):
        if "gravity" in self.pseudo_weather:
            return True
        if "ingrain" in p.volatiles or "smackdown" in p.volatiles:
            return True
        if self.has_item(p, "ironball"):
            return True
        if p.has_type("Flying") and "roost" not in p.volatiles:
            return False
        ab = self.ability_of(p, attacker=attacker)
        if ab and ab.id == "levitate":
            return False
        if self.has_item(p, "airballoon") or "magnetrise" in p.volatiles or "telekinesis" in p.volatiles:
            return False
        return True

    def type_effectiveness(self, move_type, defender, attacker=None, move=None):
        """Multiplicador de tipo (0 = imune).

        Considera: Terra x flutuação, Scrappy/Mind's Eye contra Fantasma e Delta Stream.
        """
        if move_type == "Stellar":                     # Stellar: super efetivo contra quem terastalizou
            return 2.0 if defender.terastallized else 1.0
        status_move = move is not None and move.category == "Status"
        ignore_ground = move is not None and move.ignore_immunity
        if move_type == "Ground" and not ignore_ground \
                and not self.is_grounded(defender, attacker=attacker):
            return 0.0
        aab = self.ability_of(attacker) if attacker is not None else None
        hit_ghost = getattr(aab, "ignores_ghost_immunity", ())
        delta = self.weather() == "deltastream"
        total = 1.0
        for t in defender.current_types():
            m = typechart.effectiveness(move_type, [t])
            if t == "Flying" and move_type == "Ground":
                m = 1.0                    # aterrado (checado acima): Voador não protege
            if m == 0 and t == "Ghost" and move_type in hit_ghost:
                m = 1.0
            if delta and t == "Flying" and m > 1 and not status_move:
                m = 1.0
            total *= m
        if move_type == "Fire" and total > 0 and "tarshot" in defender.volatiles:
            total *= 2
        return total

    def makes_contact(self, move, attacker, defender=None):
        if not move.flags.get("contact"):
            return False
        ab = self.ability_of(attacker)
        if ab and ab.id == "longreach":
            return False
        if self.has_item(attacker, "protectivepads"):
            return False
        if self.has_item(attacker, "punchingglove") and move.flags.get("punch"):
            return False
        return True

    def check_move_immunity(self, move, attacker, defender):
        """False se o golpe não afeta o alvo (tipo, Prankster x Dark, pó x Grass)."""
        # Golpes de status ignoram imunidade de tipo (exceto Thunder Wave).
        if move.category != "Status" or move.id == "thunderwave":
            if self.type_effectiveness(move.type, defender, attacker, move) == 0:
                return False
        if move.prankster_boosted and defender.side is not attacker.side \
                and defender.has_type("Dark") \
                and move.target not in ("self", "allySide", "foeSide", "all"):
            return False
        if move.flags.get("powder"):
            if defender.has_type("Grass"):
                return False
            ab = self.ability_of(defender, attacker=attacker)
            if ab and ab.id == "overcoat":
                return False
        return True

    def can_switch(self, p):
        """False se p está preso (Arena Trap, Shadow Tag, Magnet Pull, volátil trapped)."""
        if p.has_type("Ghost") or self.has_item(p, "shedshell"):
            return True
        if any(v in p.volatiles for v in ("trapped", "partiallytrapped", "ingrain", "noretreat")):
            return False
        if "fairylock" in self.pseudo_weather:
            return False
        return self.run_event("trap_pokemon", subject=p, relay=True) is not False

    # ------------------------------------------------------------ turno e histórico
    def begin_turn(self):
        for side in self.sides:
            side.fainted_last_turn, side.fainted_this_turn = side.fainted_this_turn, False
        for p in self.active_pokemon():
            p.moved_this_turn = False
            p.used_item_this_turn = False
            p.hurt_this_turn = 0
            p.attacked_by = []
        self.turn_moves = []

    def will_move(self, p):
        """True se p ainda tem um golpe a executar neste turno."""
        return p in self.turn_pending

    def record_hit(self, attacker, target, move, damage):
        """Guarda quem atingiu quem (Counter, Avalanche, Assurance, Rage Fist...)."""
        if damage > 0:
            target.hurt_this_turn += damage
            target.times_attacked += 1
            target.attacked_by.append((attacker, move.category, damage, move.id))

    def available_switches(self, side):
        return [p for p in side.team if not p.fainted and p not in side.active]

    def winner(self):
        """Índice do lado vencedor, -1 em empate, None se a batalha continua."""
        alive = [any(not p.fainted for p in s.team) for s in self.sides]
        if alive[0] and alive[1]:
            return None
        if not alive[0] and not alive[1]:
            return -1
        return 0 if alive[0] else 1

    def replace_fainted(self, side, slot, replacement):
        """Coloca um reserva no lugar de quem desmaiou (fim do turno)."""
        old = side.active[slot]
        if old is not None and not old.fainted:
            raise ValueError("o Pokémon do slot ainda está em campo")
        if replacement.side is None:
            replacement.side = side
        side.active[slot] = replacement
        replacement.active_turns = 0
        replacement.move_actions = 0
        self._enter_slot(replacement)
        self.run_event("switch_in", subject=replacement, only=replacement)
        self.update(replacement)

    def get_fractional_priority(self, attacker, move):
        """Ajuste fino de prioridade (Quick Draw +0.1, Stall -0.1...)."""
        return self.run_event("fractional_priority", subject=attacker, attacker=attacker,
                              move=move, relay=0.0)

    def can_drag_out(self, p):
        """False se p não pode ser forçado a sair (Suction Cups, Guard Dog)."""
        return self.run_event("drag_out", subject=p, relay=True) is not False

    def get_weight(self, p):
        return self.run_event("modify_weight", subject=p, relay=p.weight)

    def get_crit_ratio(self, move, attacker, defender):
        return self.run_event("modify_crit_ratio", subject=attacker, attacker=attacker,
                              defender=defender, move=move, relay=move.crit_ratio)

    def can_crit(self, move, attacker, defender):
        return self.run_event("critical_hit", attacker=attacker, defender=defender,
                              move=move, relay=True) is not False

    def get_stab(self, attacker, move):
        tera = attacker.terastallized
        if tera:
            # Tera: o tipo Tera e os tipos originais dão STAB; os dois juntos dão 2x
            if move.type == tera and move.type in attacker.base_types:
                base = 2.0
            elif move.type == tera or move.type in attacker.base_types:
                base = 1.5
            else:
                return 1.0
        elif move.type in attacker.types:
            base = 1.5
        else:
            return 1.0
        return self.run_event("modify_stab", subject=attacker, attacker=attacker,
                              move=move, relay=base)

    # ------------------------------------------------------------------- terastalização
    def set_types(self, p, types):
        """Muda os tipos de p (Soak, Reflect Type, Protean...). Falha se já terastalizou."""
        if p.terastallized:
            return False
        p.types = list(types)
        return True

    def can_terastallize(self, p):
        """O ruleset tem Tera, o Pokémon tem tipo Tera, ainda não terastalizou e o lado ainda não usou a Tera.
        Quem tem Mega (segura a pedra da forma dele) nunca terastaliza: no Showdown `canTerastallize` é nulo para ele."""
        side = p.side
        return self.rules.terastallization and bool(p.tera_type) and p.tera_type != "Stellar" \
            and not p.terastallized and not p.fainted and side is not None and not side.tera_used \
            and not (self.rules.mega_evolution and p.mega is not None)

    # ------------------------------------------------------------------- Mega Evolution
    def can_mega_evolve(self, p):
        """O ruleset tem Mega, p segura a Mega Stone da forma dele, ainda não evoluiu e o lado ainda não usou a Mega.

        Lê `p.item` cru de propósito: no Showdown a Mega não depende de Klutz, Embargo nem Magic Room
        (por isso não usa `has_item`). Se o item for trocado ou tirado, a Mega deixa de ser possível.
        """
        m, side = p.mega, p.side
        return self.rules.mega_evolution and m is not None and not p.mega_evolved and not p.fainted \
            and side is not None and not side.mega_used and p.item == m.stone

    def mega_evolve(self, p):
        """p vira a forma Mega: espécie, tipos, peso, stats e habilidade. É permanente (não reverte ao sair
        de campo nem ao desmaiar). O HP máximo muda mantendo o dano já sofrido (`updateMaxHp` do Showdown);
        a habilidade da Mega começa a valer na hora. Só uma Mega por lado e por batalha."""
        if not self.can_mega_evolve(p):
            return False
        m = p.mega
        p.species = m.species
        p.types, p.base_types = list(m.types), list(m.types)
        p.weight = m.weight
        p.recalc_stats(dict(m.base_stats), hp=True, hp_mode="difference")
        p.mega_evolved = True
        p.side.mega_used = True
        p.ability, p.ability_state = m.ability, {}
        self.log(f"{p.name} fez a Mega Evolução em {m.species}!")
        self.run_event("switch_in", subject=p, only=p)        # a habilidade da Mega entra em vigor
        self.run_event("mega_evolve", subject=p)
        return True

    def terastallize(self, p):
        """p vira do tipo Tera (só ele, para defesa); os tipos originais continuam dando STAB."""
        if not self.can_terastallize(p):
            return False
        p.terastallized = p.tera_type
        p.types = [p.tera_type]
        p.side.tera_used = True
        self.log(f"{p.name} terastalizou em {p.tera_type}!")
        self.run_event("terastallize", subject=p)
        return True

    def add_side_condition(self, side, cond, source=None, max_layers=None, duration=None):
        max_layers = max_layers or MAX_LAYERS.get(cond, 1)
        cur = side.conditions.get(cond)
        if cur is None:
            turns = duration if duration is not None else DURATIONS.get(cond)
            if turns is not None and source is not None:
                turns = self.run_event("modify_side_duration", subject=source, effect=cond, relay=turns)
            side.conditions[cond] = {"layers": 1, "turns": turns}
            self.log(f"{side.name}: {cond} começou.")
            self.run_event("side_condition_start", effect=cond, source=source, side=side)
            return True
        if cur.get("layers", 1) < max_layers:
            cur["layers"] = cur.get("layers", 1) + 1
            return True
        return False

    def remove_side_condition(self, side, cond):
        if cond in side.conditions:
            del side.conditions[cond]
            self.log(f"{side.name}: {cond} acabou.")
            return True
        return False

    def add_pseudo_weather(self, cond, source=None, duration=None):
        """Condição de campo inteiro (Trick Room, Gravity...). Repetir Trick Room a desfaz."""
        if cond in self.pseudo_weather:
            if cond == "trickroom":
                del self.pseudo_weather[cond]
                self.log("Trick Room acabou.")
                return True
            return False
        turns = duration if duration is not None else DURATIONS.get(cond)
        self.pseudo_weather[cond] = {"turns": turns}
        self.log(f"Campo: {cond} começou.")
        return True

    def prepare_move(self, attacker, move):
        """Aplica as abilities do usuário ao golpe (tipo, efeitos secundários...)."""
        move = move.copy()
        self.run_event("modify_move", subject=attacker, attacker=attacker, move=move)
        self.run_event("modify_type", subject=attacker, attacker=attacker, move=move)
        return move

    def get_priority(self, attacker, move):
        return self.run_event("modify_priority", subject=attacker, attacker=attacker,
                              move=move, relay=move.priority)

    # ---------------------------------------------------------------- primitivas
    def boost(self, target, boosts, source=None, effect="", move=None):
        if target.fainted:
            return {}
        boosts = {k: v for k, v in boosts.items() if v}
        if not boosts:
            return {}
        atk = source if move is not None else None
        kw = dict(subject=target, source=source, effect=effect, attacker=atk, move=move)
        boosts = self.run_event("change_boost", relay=boosts, **kw)
        boosts = self.run_event("try_boost", relay=boosts, **kw)
        applied = {}
        for stat, delta in boosts.items():
            if not delta or stat not in BOOSTS:
                continue
            cur = target.boosts[stat]
            new = max(-6, min(6, cur + delta))
            if new == cur:
                self.log(f"{target.name}: {stat} não pode mudar mais.")
                continue
            target.boosts[stat] = new
            applied[stat] = new - cur
            self.log(f"{target.name}: {stat} {'+' if new > cur else ''}{new - cur} (estágio {new}).")
        if applied:
            self.run_event("after_boost", relay=applied, **kw)
        return applied

    def heal(self, target, amount, source=None, effect=""):
        if target.fainted:
            return 0
        amount = max(1, int(amount))
        res = self.run_event("try_heal", subject=target, source=source, effect=effect, relay=amount)
        if res is False:
            return 0
        amount = max(1, int(res))
        if target.hp >= target.max_hp:
            return 0
        actual = min(amount, target.max_hp - target.hp)
        target.hp += actual
        self.log(f"{target.name} recuperou {actual} HP ({effect}).")
        return actual

    def damage(self, target, amount, source=None, effect="", effect_type="other", move=None):
        if target.fainted:
            return 0
        amount = max(1, int(amount))
        res = self.run_event("damage", subject=target, source=source, effect=effect,
                             effect_type=effect_type, move=move, relay=amount)
        if res is False:
            return 0
        amount = max(1, int(res))
        actual = min(amount, target.hp)
        target.hp -= actual
        self.log(f"{target.name} perdeu {actual} HP ({effect}).")
        if target.hp <= 0:
            self.faint(target, source, effect_type)
        return actual

    def direct_damage(self, p, amount):
        """Dano que ignora Magic Guard, Sturdy, Substitute... (custo de Substitute, Belly Drum)."""
        if p.fainted:
            return 0
        actual = min(max(1, int(amount)), p.hp)
        p.hp -= actual
        self.log(f"{p.name} perdeu {actual} HP (direto).")
        if p.hp <= 0:
            self.faint(p)
        return actual

    def faint(self, p, source=None, effect_type=""):
        p.hp = 0
        p.fainted = True
        if p.side is not None:
            p.side.fainted_this_turn = True
        self.log(f"{p.name} desmaiou!")
        self.run_event("faint", subject=p)
        if source is not None and source is not p and effect_type == "move":
            self.run_event("faint_by", attacker=source, defender=p)
        self.run_event("end", subject=p)

    def cure_status(self, p, effect=""):
        if p.status:
            self.log(f"{p.name} foi curado de {p.status} ({effect}).")
            p.status = None
            p.status_state = {}
            return True
        return False

    _STATUS_IMMUNE_TYPES = {"brn": ("Fire",), "par": ("Electric",), "psn": ("Poison", "Steel"),
                            "tox": ("Poison", "Steel"), "frz": ("Ice",), "slp": ()}

    def set_status(self, target, status, source=None, effect="", move=None):
        if target.fainted or target.status:
            return False
        corrosion = False
        if source is not None:
            sab = self.ability_of(source)
            corrosion = bool(sab and sab.id == "corrosion")
        for t in self._STATUS_IMMUNE_TYPES.get(status, ()):
            if target.has_type(t) and not (corrosion and status in ("psn", "tox")):
                return False
        if status == "frz" and self.weather() in SUN:
            return False
        if self.is_grounded(target):
            if self.terrain == "mistyterrain":
                return False
            if self.terrain == "electricterrain" and status == "slp":
                return False
        if "safeguard" in target.side.conditions and source is not None and source is not target:
            sab = self.ability_of(source)
            if not (sab and sab.id == "infiltrator"):
                return False
        atk = source if move is not None else None
        etype = "move" if move is not None else ""
        r = self.run_event("set_status", subject=target, source=source, effect=effect,
                           attacker=atk, move=move, relay=status, effect_type=etype)
        if r is False:
            return False
        target.status = status
        target.status_state = {}
        if status == "slp":
            target.status_state["turns"] = self.rng.randint(2, 4)      # turnos até acordar
        if status == "tox":
            target.status_state["stage"] = 1
        self.log(f"{target.name} ficou com {status} ({effect}).")
        self.run_event("after_set_status", subject=target, source=source, effect=effect,
                       relay=status, effect_type=etype)
        return True

    def add_volatile(self, target, volatile, source=None, effect="", move=None):
        if target.fainted or volatile in target.volatiles:
            return False
        if volatile == "confusion":
            if self.terrain == "mistyterrain" and self.is_grounded(target):
                return False
            if "safeguard" in target.side.conditions and source not in (None, target):
                sab = self.ability_of(source)
                if not (sab and sab.id == "infiltrator"):
                    return False
        cond = CONDITIONS.get(volatile)
        if cond is not None and not cond.can_add(self, target, source):
            return False
        atk = source if move is not None else None
        r = self.run_event("try_add_volatile", subject=target, source=source, effect=effect,
                           attacker=atk, move=move, relay=volatile,
                           effect_type="move" if move is not None else "")
        if r is False:
            return False
        state = {"source": source, "turns": None}
        if cond is not None and cond.start(self, target, source, state, effect) is False:
            return False
        if state["turns"] is None:
            state["turns"] = VOLATILE_TURNS.get(volatile)
        target.volatiles[volatile] = state
        self.log(f"{target.name} ganhou {volatile}.")
        return True

    def before_move(self, attacker, move):
        """True se o Pokémon consegue agir (sono, paralisia, confusão, flinch, Taunt...)."""
        return self.run_event("before_move", subject=attacker, attacker=attacker,
                              move=move, relay=True) is not False

    def is_move_disabled(self, p, move):
        return self.run_event("disable_move", subject=p, move=move, relay=True) is False

    def forced_move(self, p):
        """Id do golpe que p é obrigado a usar (Encore, Outrage...), ou None."""
        for vid in ("encore", "lockedmove", "uproar", "rollout", "twoturnmove"):
            st = p.volatiles.get(vid)
            if st and st.get("move"):
                return st["move"]
        return None

    def set_weather(self, weather, source=None, effect="", duration=5):
        cur = self.field_weather
        if cur == weather:
            return False
        if cur in PRIMAL_WEATHERS and weather not in PRIMAL_WEATHERS:
            return False
        if weather not in PRIMAL_WEATHERS and source is not None:
            duration = self.run_event("modify_weather_duration", subject=source,
                                      effect=weather, relay=duration)
        self.field_weather = weather
        self.weather_turns = None if weather in PRIMAL_WEATHERS else duration
        self.log(f"Clima: {weather} ({effect}).")
        self.run_event("field_change")
        return True

    def clear_weather(self):
        if self.field_weather:
            self.log(f"O clima {self.field_weather} acabou.")
        self.field_weather = ""
        self.weather_turns = None
        self.run_event("field_change")

    def set_terrain(self, terrain, source=None, effect="", duration=5):
        if self.terrain == terrain:
            return False
        if source is not None:
            duration = self.run_event("modify_terrain_duration", subject=source,
                                      effect=terrain, relay=duration)
        self.terrain = terrain
        self.terrain_turns = duration
        self.log(f"Terreno: {terrain} ({effect}).")
        self.run_event("field_change")
        return True

    def clear_terrain(self):
        if self.terrain:
            self.log(f"O terreno {self.terrain} acabou.")
        self.terrain = ""
        self.terrain_turns = None
        self.run_event("field_change")

    # ----------------------------------------------------------- campo / entrada
    def start(self):
        """Dispara as entradas em campo (ordem de velocidade)."""
        for p in sorted(self.active_pokemon(), key=lambda q: -q.stats["spe"]):
            self.run_event("switch_in", subject=p, only=p)
        self.update_all()

    def add_slot_condition(self, side, slot, cid, state):
        """Condição presa a uma posição (Wish, Future Sight, Healing Wish...)."""
        if (slot, cid) in side.slot_conditions:
            return False
        side.slot_conditions[(slot, cid)] = state
        return True

    def _enter_slot(self, p):
        """Efeitos de posição ao entrar: Healing Wish e Lunar Dance."""
        side = p.side
        if side is None or p not in side.active:
            return
        slot = side.active.index(p)
        for cid in ("healingwish", "lunardance"):
            st = side.slot_conditions.get((slot, cid))
            needs_pp = cid == "lunardance" and any(
                p.pp.get(m.id, m.pp) < m.pp for m in p.moves)
            if st and (p.hp < p.max_hp or p.status or needs_pp):
                p.hp = p.max_hp
                self.cure_status(p, cid)
                if cid == "lunardance":
                    p.pp = {m.id: m.pp for m in p.moves}
                del side.slot_conditions[(slot, cid)]
                self.log(f"{p.name} foi restaurado ({cid}).")

    def revert_forms(self, p):
        """Desfaz Transform, Mimic e mudanças de tipo quando o Pokémon sai de campo."""
        bk = p.transform_backup
        if bk:
            for key, value in bk.items():
                setattr(p, key, value)
            p.transform_backup = None
        if p.base_moves is not None:
            p.moves, p.base_moves = p.base_moves, None
        p.types = [p.terastallized] if p.terastallized else list(p.base_types)

    def transform_into(self, p, t):
        """p vira uma cópia de t (espécie, stats exceto HP, tipos, ability, estágios, golpes com 5 PP)."""
        if p.fainted or t.fainted or p is t or p.transform_backup or t.transform_backup \
                or p.terastallized or "substitute" in t.volatiles:
            return False
        p.transform_backup = {
            "species": p.species, "weight": p.weight, "base_stats": p.base_stats,
            "stats": dict(p.stats), "ability": p.ability, "moves": p.moves, "pp": dict(p.pp),
            "ability_state": p.ability_state, "boosts": dict(p.boosts),
        }
        p.species, p.weight = t.species, t.weight
        p.base_stats = dict(t.base_stats)
        for stat in ("atk", "def", "spa", "spd", "spe"):
            p.stats[stat] = t.stats[stat]
        p.types = list(t.types)
        p.ability, p.ability_state = t.ability, {}
        p.boosts = dict(t.boosts)
        moves, p.pp = [], {}
        for m in t.moves:
            mv = m.copy()
            mv.pp = min(5, m.pp)
            moves.append(mv)
            p.pp[mv.id] = mv.pp
        p.moves = moves
        self.log(f"{p.name} se transformou em {t.species}.")
        return True

    def switch_out(self, p, replacement=None, carry=None):
        """Tira p de campo (e coloca `replacement` no lugar, se houver).

        `carry`: {"boosts": {...}, "volatiles": {...}} passado ao reserva (Baton Pass).
        """
        self.run_event("switch_out", subject=p)
        self.run_event("end", subject=p)
        p.volatiles = {}
        p.ate_berry = False
        self.revert_forms(p)
        p.boosts = {b: 0 for b in BOOSTS}
        p.active_turns = 0
        p.move_actions = 0
        p.last_move = None
        active = p.side.active
        if p in active:
            idx = active.index(p)
            if replacement is not None:
                if replacement.side is None:
                    replacement.side = p.side
                active[idx] = replacement
                replacement.active_turns = 0
                replacement.move_actions = 0
                if carry:
                    replacement.boosts = dict(carry.get("boosts", replacement.boosts))
                    replacement.volatiles.update(carry.get("volatiles", {}))
                self._enter_slot(replacement)
                self.run_event("switch_in", subject=replacement, only=replacement)
                self.update(replacement)
            else:
                active[idx] = None

    # -------------------------------------------------------------- fim de turno
    def end_of_turn(self):
        w = self.weather()
        # clima: contagem, depois dano/efeitos (Showdown decrementa antes)
        if self.field_weather and self.weather_turns is not None:
            self.weather_turns -= 1
            if self.weather_turns <= 0:
                self.clear_weather()
                w = ""
        if w:
            for p in self.active_pokemon():
                if w in ("sandstorm", "hail"):
                    imm_types = ("Rock", "Ground", "Steel") if w == "sandstorm" else ("Ice",)
                    if any(p.has_type(t) for t in imm_types):
                        continue
                    if self.run_event("immunity", subject=p, relay=w) is False:
                        continue
                    self.damage(p, p.max_hp // 16, effect=w, effect_type="weather")
            for p in self.active_pokemon():
                self.run_event("weather", subject=p, only=p, effect=w)
        if self.terrain:
            if self.terrain_turns is not None:
                self.terrain_turns -= 1
            if self.terrain == "grassyterrain":
                for p in self.active_pokemon():
                    if self.is_grounded(p):
                        self.heal(p, p.max_hp // 16, effect="grassyterrain")
            if self.terrain_turns is not None and self.terrain_turns <= 0:
                self.clear_terrain()
        for p in sorted(self.active_pokemon(), key=lambda q: -q.stats["spe"]):
            self.run_event("residual", subject=p, only=p)
        for p in self.active_pokemon():
            if p.status == "brn":
                self.damage(p, p.max_hp // 16, effect="brn", effect_type="status")
            elif p.status == "psn":
                self.damage(p, p.max_hp // 8, effect="psn", effect_type="status")
            elif p.status == "tox":
                stage = p.status_state.get("stage", 1)
                self.damage(p, p.max_hp * stage // 16, effect="tox", effect_type="status")
                p.status_state["stage"] = min(stage + 1, 15)
        self.update_all()
        for side in self.sides:
            for cid, st in list(side.conditions.items()):
                if st.get("turns") is not None:
                    st["turns"] -= 1
                    if st["turns"] <= 0:
                        self.remove_side_condition(side, cid)
        for side in self.sides:
            for key, st in list(side.slot_conditions.items()):
                if st.get("turns") is None:
                    continue
                st["turns"] -= 1
                if st["turns"] <= 0:
                    del side.slot_conditions[key]
                    fn = st.get("on_end")
                    if fn is not None:
                        fn(self, side, key[0], st)
        for p in self.active_pokemon():
            for vid, st in list(p.volatiles.items()):
                if st.get("turns") is None:
                    continue
                st["turns"] -= 1
                if st["turns"] <= 0:
                    p.volatiles.pop(vid, None)
                    cond = CONDITIONS.get(vid)
                    if cond is not None:
                        cond.end(self, p, st)
        for cid, st in list(self.pseudo_weather.items()):
            if st.get("turns") is not None:
                st["turns"] -= 1
                if st["turns"] <= 0:
                    del self.pseudo_weather[cid]
                    self.log(f"Campo: {cid} acabou.")
        for p in self.active_pokemon():
            p.active_turns += 1
        self.turn += 1
