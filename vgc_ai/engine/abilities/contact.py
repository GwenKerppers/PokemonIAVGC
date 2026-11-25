"""Abilities que reagem a ser atingido (on_defender_damaging_hit)."""
from vgc_ai.engine.registry import ABILITIES, AbilityBase, ability


def _contact_status(name, status, n=3, d=10):
    @ability(name)
    class _ContactStatus(AbilityBase):
        def on_defender_damaging_hit(self, ctx):
            b, atk, me = ctx.battle, ctx.attacker, ctx.defender
            if atk.fainted or not b.makes_contact(ctx.move, atk, me):
                return
            if b.chance(n, d):
                b.set_status(atk, status, source=me, effect=self.id)
    return _ContactStatus


_contact_status("Static", "par")
_contact_status("Poison Point", "psn")
_contact_status("Flame Body", "brn")


@ability("Effect Spore")
class EffectSpore(AbilityBase):
    def on_defender_damaging_hit(self, ctx):
        b, atk, me = ctx.battle, ctx.attacker, ctx.defender
        if atk.fainted or not b.makes_contact(ctx.move, atk, me):
            return
        if atk.has_type("Grass") or atk.item == "safetygoggles":
            return
        aab = b.ability_of(atk)
        if aab and aab.id == "overcoat":
            return
        r = b.rng.randrange(100)
        if r < 11:
            b.set_status(atk, "slp", source=me, effect=self.id)
        elif r < 21:
            b.set_status(atk, "par", source=me, effect=self.id)
        elif r < 30:
            b.set_status(atk, "psn", source=me, effect=self.id)


def _chip(name):
    @ability(name)
    class _Chip(AbilityBase):
        def on_defender_damaging_hit(self, ctx):
            b, atk, me = ctx.battle, ctx.attacker, ctx.defender
            if atk.fainted or not b.makes_contact(ctx.move, atk, me):
                return
            b.damage(atk, atk.max_hp // 8, source=me, effect=self.id, effect_type="ability")
    return _Chip


_chip("Rough Skin")
_chip("Iron Barbs")


def _slow_attacker(name):
    @ability(name)
    class _Slow(AbilityBase):
        def on_defender_damaging_hit(self, ctx):
            b, atk, me = ctx.battle, ctx.attacker, ctx.defender
            if atk.fainted or not b.makes_contact(ctx.move, atk, me):
                return
            b.boost(atk, {"spe": -1}, source=me, effect=self.id)
    return _Slow


_slow_attacker("Gooey")
_slow_attacker("Tangling Hair")


def _spread(name):
    @ability(name)
    class _Spread(AbilityBase):
        def on_defender_damaging_hit(self, ctx):
            b, atk, me = ctx.battle, ctx.attacker, ctx.defender
            if atk.fainted or not b.makes_contact(ctx.move, atk, me):
                return
            cur = ABILITIES.get(atk.ability)
            if atk.ability == self.id or (cur and not cur.suppressible):
                return
            atk.ability = self.id
            b.log(f"{atk.name} agora tem {self.name}!")
    return _Spread


_spread("Mummy")
_spread("Lingering Aroma")


def _on_hit_boost(name, *, move_types=None, category=None, boosts, always=False):
    @ability(name)
    class _OnHit(AbilityBase):
        def on_defender_damaging_hit(self, ctx):
            m, me = ctx.move, ctx.defender
            if move_types and m.type not in move_types:
                return
            if category and m.category != category:
                return
            ctx.battle.boost(me, dict(boosts), me, self.id)
    return _OnHit


_on_hit_boost("Stamina", boosts={"def": 1})
_on_hit_boost("Weak Armor", category="Physical", boosts={"def": -1, "spe": 2})
_on_hit_boost("Justified", move_types=("Dark",), boosts={"atk": 1})
_on_hit_boost("Water Compaction", move_types=("Water",), boosts={"def": 2})
_on_hit_boost("Steam Engine", move_types=("Fire", "Water"), boosts={"spe": 6})


@ability("Rattled")
class Rattled(AbilityBase):
    """Também sobe Spe quando Intimidate o atinge (Gen 8+)."""

    def on_defender_damaging_hit(self, ctx):
        if ctx.move.type in ("Bug", "Dark", "Ghost"):
            ctx.battle.boost(ctx.defender, {"spe": 1}, ctx.defender, self.id)

    def on_after_boost(self, ctx):
        if ctx.effect == "intimidate" and "atk" in ctx.relay:
            ctx.battle.boost(ctx.subject, {"spe": 1}, ctx.subject, self.id)


@ability("Thermal Exchange", breakable=True)
class ThermalExchange(AbilityBase):
    def on_defender_damaging_hit(self, ctx):
        if ctx.move.type == "Fire":
            ctx.battle.boost(ctx.defender, {"atk": 1}, ctx.defender, self.id)

    def on_set_status(self, ctx):
        if ctx.relay == "brn":
            return False

    def on_switch_in(self, ctx):
        if ctx.subject.status == "brn":
            ctx.battle.cure_status(ctx.subject, self.id)


@ability("Cotton Down")
class CottonDown(AbilityBase):
    def on_defender_damaging_hit(self, ctx):
        b, me = ctx.battle, ctx.defender
        for p in b.active_pokemon():
            if p is not me:
                b.boost(p, {"spe": -1}, source=me, effect=self.id)


@ability("Sand Spit")
class SandSpit(AbilityBase):
    def on_defender_damaging_hit(self, ctx):
        ctx.battle.set_weather("sandstorm", ctx.defender, self.id)


@ability("Seed Sower")
class SeedSower(AbilityBase):
    def on_defender_damaging_hit(self, ctx):
        ctx.battle.set_terrain("grassyterrain", ctx.defender, self.id)


@ability("Color Change")
class ColorChange(AbilityBase):
    def on_defender_damaging_hit(self, ctx):
        me, m = ctx.defender, ctx.move
        if not me.fainted and not me.terastallized and not me.has_type(m.type):
            me.types = [m.type]
            ctx.battle.log(f"{me.name} mudou para o tipo {m.type}.")


@ability("Anger Point")
class AngerPoint(AbilityBase):
    def on_defender_damaging_hit(self, ctx):
        if ctx.crit and ctx.damage > 0:
            ctx.battle.boost(ctx.defender, {"atk": 12}, ctx.defender, self.id)


@ability("Berserk")
class Berserk(AbilityBase):
    def on_defender_damaging_hit(self, ctx):
        me = ctx.defender
        if me.fainted or ctx.damage <= 0:
            return
        if me.hp * 2 <= me.max_hp and (me.hp + ctx.damage) * 2 > me.max_hp:
            ctx.battle.boost(me, {"spa": 1}, me, self.id)


@ability("Anger Shell")
class AngerShell(AbilityBase):
    def on_defender_damaging_hit(self, ctx):
        me = ctx.defender
        if me.fainted or ctx.damage <= 0:
            return
        if me.hp * 2 <= me.max_hp and (me.hp + ctx.damage) * 2 > me.max_hp:
            ctx.battle.boost(me, {"atk": 1, "spa": 1, "spe": 1, "def": -1, "spd": -1}, me, self.id)


@ability("Aftermath")
class Aftermath(AbilityBase):
    def on_defender_damaging_hit(self, ctx):
        b, atk, me = ctx.battle, ctx.attacker, ctx.defender
        if not me.fainted or atk.fainted or not b.makes_contact(ctx.move, atk, me):
            return
        if any((b.ability_of(p) and b.ability_of(p).id == "damp") for p in b.active_pokemon()):
            return
        b.damage(atk, atk.max_hp // 4, source=me, effect=self.id, effect_type="ability")


@ability("Innards Out")
class InnardsOut(AbilityBase):
    def on_defender_damaging_hit(self, ctx):
        b, atk, me = ctx.battle, ctx.attacker, ctx.defender
        if not me.fainted or atk.fainted or ctx.hp_before is None:
            return
        b.damage(atk, ctx.hp_before, source=me, effect=self.id, effect_type="ability")


@ability("Damp", breakable=True)
class Damp(AbilityBase):
    BLOCKED = ("explosion", "mindblown", "mistyexplosion", "selfdestruct")

    def on_any_try_move(self, ctx):
        if ctx.move.id in self.BLOCKED:
            ctx.battle.log(f"{ctx.holder.name} impediu a explosão (Damp).")
            return False
