"""Críticos, efeitos secundários, trap, peso e STAB."""
from vgc_ai.engine.registry import AbilityBase, ability


def _crit_block(name):
    @ability(name, breakable=True)
    class _CritBlock(AbilityBase):
        def on_defender_critical_hit(self, ctx):
            return False
    return _CritBlock


_crit_block("Battle Armor")
_crit_block("Shell Armor")


@ability("Merciless")
class Merciless(AbilityBase):
    def on_modify_crit_ratio(self, ctx):
        if ctx.defender is not None and ctx.defender.status in ("psn", "tox"):
            return 5          # sempre crítico


@ability("Super Luck")
class SuperLuck(AbilityBase):
    def on_modify_crit_ratio(self, ctx):
        return ctx.relay + 1


@ability("Adaptability")
class Adaptability(AbilityBase):
    def on_modify_stab(self, ctx):
        return 2.25 if ctx.relay == 2 else 2          # Tera + tipo original: 2,25x


@ability("Serene Grace")
class SereneGrace(AbilityBase):
    def on_modify_move(self, ctx):
        m = ctx.move
        for s in m.get_secondaries():
            if "chance" in s:
                s["chance"] *= 2
        if m.self_effect and "chance" in m.self_effect:
            m.self_effect["chance"] *= 2


@ability("Stench")
class Stench(AbilityBase):
    def on_modify_move(self, ctx):
        m = ctx.move
        if m.category == "Status":
            return
        secs = m.get_secondaries()
        if any(s.get("volatileStatus") == "flinch" for s in secs):
            return
        m.secondaries = list(secs) + [{"chance": 10, "volatileStatus": "flinch"}]


@ability("Shield Dust", breakable=True)
class ShieldDust(AbilityBase):
    def on_defender_modify_secondaries(self, ctx):
        return [s for s in ctx.relay if s.get("self")]


def _trap(name, cond, **attrs):
    @ability(name, **attrs)
    class _Trap(AbilityBase):
        def on_foe_trap_pokemon(self, ctx):
            if cond(ctx):
                return False
    return _Trap


_trap("Arena Trap", lambda c: c.battle.is_grounded(c.subject))
_trap("Shadow Tag", lambda c: c.subject.ability != "shadowtag")
_trap("Magnet Pull", lambda c: c.subject.has_type("Steel"))


@ability("Suction Cups", breakable=True)
class SuctionCups(AbilityBase):
    def on_drag_out(self, ctx):
        return False


@ability("Heavy Metal", breakable=True)
class HeavyMetal(AbilityBase):
    def on_modify_weight(self, ctx):
        return ctx.relay * 2


@ability("Light Metal", breakable=True)
class LightMetal(AbilityBase):
    def on_modify_weight(self, ctx):
        return max(ctx.relay // 2, 1)


@ability("Sturdy", breakable=True)
class Sturdy(AbilityBase):
    def on_defender_try_hit(self, ctx):
        if ctx.move.ohko:
            ctx.battle.log(f"{ctx.defender.name} é imune a golpes de nocaute (Sturdy).")
            return False

    def on_damage(self, ctx):
        p = ctx.subject
        if ctx.effect_type == "move" and p.hp == p.max_hp and ctx.relay >= p.hp:
            ctx.battle.log(f"{p.name} aguentou o golpe (Sturdy).")
            return p.hp - 1


@ability("Tangled Feet", breakable=True)
class TangledFeet(AbilityBase):
    def on_defender_accuracy(self, ctx):
        if "confusion" in ctx.defender.volatiles and ctx.relay is not True:
            ctx.chain_modify(2048, 4096)


@ability("Stakeout")
class Stakeout(AbilityBase):
    def _boost(self, ctx):
        if ctx.defender is not None and ctx.defender.active_turns == 0:
            ctx.chain_modify(2)

    on_modify_atk = _boost
    on_modify_spa = _boost


def _low_hp_boost(name, move_type):
    @ability(name)
    class _LowHp(AbilityBase):
        def _boost(self, ctx):
            p = ctx.subject
            if ctx.move is not None and ctx.move.type == move_type and p.hp * 3 <= p.max_hp:
                ctx.chain_modify(3, 2)

        on_modify_atk = _boost
        on_modify_spa = _boost
    return _LowHp


_low_hp_boost("Blaze", "Fire")
_low_hp_boost("Torrent", "Water")
_low_hp_boost("Overgrow", "Grass")
_low_hp_boost("Swarm", "Bug")


def _type_boost(name, move_type, num, den):
    @ability(name)
    class _TypeBoost(AbilityBase):
        def _boost(self, ctx):
            if ctx.move is not None and ctx.move.type == move_type:
                ctx.chain_modify(num, den)

        on_modify_atk = _boost
        on_modify_spa = _boost
    return _TypeBoost


_type_boost("Dragon's Maw", "Dragon", 3, 2)
_type_boost("Rocky Payload", "Rock", 3, 2)
_type_boost("Transistor", "Electric", 5325, 4096)


@ability("Rock Head")
class RockHead(AbilityBase):
    """Imune a dano de recuo (exceto o do Struggle, que usa o efeito 'struggle')."""

    def on_damage(self, ctx):
        if ctx.effect == "recoil":
            return False


@ability("Skill Link")
class SkillLink(AbilityBase):
    """Golpes de vários acertos sempre acertam o máximo de vezes."""

    def on_modify_move(self, ctx):
        m = ctx.move
        if isinstance(m.multihit, (list, tuple)) and m.multihit:
            m.multihit = m.multihit[-1]


def _protean(name):
    @ability(name)
    class _Protean(AbilityBase):
        """Muda para o tipo do golpe antes de usá-lo (uma vez por entrada em campo)."""

        def on_switch_in(self, ctx):
            ctx.subject.ability_state.pop("protean", None)

        def on_prepare_hit(self, ctx):
            p, m = ctx.subject, ctx.move
            if p.ability_state.get("protean") or not m.type or p.terastallized:
                return
            if p.types != [m.type]:
                p.types = [m.type]
                p.ability_state["protean"] = True
                ctx.battle.log(f"{p.name} mudou para o tipo {m.type} ({self.name}).")
    return _Protean


_protean("Protean")
_protean("Libero")


def _ignore_redirect(name):
    @ability(name, ignores_redirect=True)
    class _IgnoreRedirect(AbilityBase):
        """Seus golpes ignoram redirecionamento (Lightning Rod, Storm Drain, Follow Me...)."""
    return _IgnoreRedirect


_ignore_redirect("Stalwart")
_ignore_redirect("Propeller Tail")
