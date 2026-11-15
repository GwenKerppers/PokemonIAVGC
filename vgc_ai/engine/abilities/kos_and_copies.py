"""KO, troca de saída, cópia de abilities e condições de contato novas."""
from vgc_ai.engine.registry import ABILITIES, AbilityBase, ability

# abilities que Trace/Receiver/Power of Alchemy não podem copiar
NO_COPY = {
    "asoneglastrier", "asonespectrier", "battlebond", "comatose", "commander", "disguise",
    "embodyaspectteal", "embodyaspecthearthflame", "embodyaspectwellspring",
    "embodyaspectcornerstone", "flowergift", "forecast", "gulpmissile", "hungerswitch",
    "iceface", "illusion", "imposter", "multitype", "neutralizinggas", "powerofalchemy",
    "receiver", "rkssystem", "schooling", "shieldsdown", "stancechange", "terashell",
    "terashift", "teraformzero", "trace", "wonderguard", "zenmode", "zerotohero",
}


def _ko_boost(name, stat):
    @ability(name)
    class _Ko(AbilityBase):
        def on_attacker_faint_by(self, ctx):
            ctx.battle.boost(ctx.attacker, {stat: 1}, ctx.attacker, self.id)
    return _Ko


_ko_boost("Moxie", "atk")
_ko_boost("Chilling Neigh", "atk")
_ko_boost("Grim Neigh", "spa")


@ability("Soul-Heart")
class SoulHeart(AbilityBase):
    def on_any_faint(self, ctx):
        ctx.battle.boost(ctx.holder, {"spa": 1}, ctx.holder, self.id)


def _as_one(name, stat):
    @ability(name)
    class _AsOne(AbilityBase):
        pending = "Unnerve: impedir berries dos oponentes (itens)"

        def on_switch_in(self, ctx):
            ctx.battle.log(f"{ctx.holder.name} está com duas abilities ({self.name}).")

        def on_attacker_faint_by(self, ctx):
            ctx.battle.boost(ctx.attacker, {stat: 1}, ctx.attacker, self.id)
    return _AsOne


_as_one("As One (Glastrier)", "atk")
_as_one("As One (Spectrier)", "spa")


@ability("Natural Cure")
class NaturalCure(AbilityBase):
    def on_switch_out(self, ctx):
        ctx.battle.cure_status(ctx.subject, self.id)


@ability("Regenerator")
class Regenerator(AbilityBase):
    def on_switch_out(self, ctx):
        p = ctx.subject
        ctx.battle.heal(p, p.max_hp // 3, effect=self.id)


@ability("Trace")
class Trace(AbilityBase):
    def on_switch_in(self, ctx):
        b, me = ctx.battle, ctx.holder
        targets = [f for f in b.foes(me)
                   if f.ability and f.ability not in NO_COPY and b.ability_of(f) is not None]
        if not targets:
            return
        foe = b.rng.choice(targets)
        me.ability = foe.ability
        b.log(f"{me.name} copiou {ABILITIES[foe.ability].name} de {foe.name} (Trace).")
        b.run_event("switch_in", subject=me, only=me)


def _receiver(name):
    @ability(name)
    class _Receiver(AbilityBase):
        def on_ally_faint(self, ctx):
            b, me, dead = ctx.battle, ctx.holder, ctx.subject
            if me.fainted or not dead.ability or dead.ability in NO_COPY:
                return
            me.ability = dead.ability
            b.log(f"{me.name} recebeu {ABILITIES[dead.ability].name} ({self.name}).")
            b.run_event("switch_in", subject=me, only=me)
    return _Receiver


_receiver("Receiver")
_receiver("Power of Alchemy")


@ability("Synchronize")
class Synchronize(AbilityBase):
    def on_after_set_status(self, ctx):
        me, src = ctx.subject, ctx.source
        if src is None or src is me or ctx.effect in ("toxicspikes", "synchronize"):
            return
        if ctx.relay in ("slp", "frz"):
            return
        ctx.battle.set_status(src, ctx.relay, source=me, effect="synchronize")


@ability("Liquid Ooze")
class LiquidOoze(AbilityBase):
    """Quem drena HP do portador perde HP em vez de ganhar."""

    def on_any_try_heal(self, ctx):
        if ctx.effect in ("drain", "leechseed") and ctx.source is ctx.holder:
            ctx.battle.damage(ctx.subject, ctx.relay, source=ctx.holder,
                              effect=self.id, effect_type="ability")
            return False


@ability("Poison Touch")
class PoisonTouch(AbilityBase):
    def on_attacker_damaging_hit(self, ctx):
        b, atk, d = ctx.battle, ctx.attacker, ctx.defender
        if b.makes_contact(ctx.move, atk, d) and b.chance(3, 10):
            b.set_status(d, "psn", source=atk, effect=self.id)


@ability("Toxic Chain")
class ToxicChain(AbilityBase):
    def on_attacker_damaging_hit(self, ctx):
        b, atk, d = ctx.battle, ctx.attacker, ctx.defender
        if b.chance(3, 10):
            b.set_status(d, "tox", source=atk, effect=self.id)


@ability("Poison Puppeteer")
class PoisonPuppeteer(AbilityBase):
    def on_any_after_set_status(self, ctx):
        holder = ctx.holder
        if not holder.species.startswith("Pecharunt"):
            return
        if ctx.source is not holder or ctx.subject is holder or ctx.effect_type != "move":
            return
        if ctx.relay in ("psn", "tox"):
            ctx.battle.add_volatile(ctx.subject, "confusion", source=holder, effect=self.id)


@ability("Cute Charm")
class CuteCharm(AbilityBase):
    def on_defender_damaging_hit(self, ctx):
        b, atk, me = ctx.battle, ctx.attacker, ctx.defender
        if atk.fainted or not b.makes_contact(ctx.move, atk, me):
            return
        if {atk.gender, me.gender} != {"M", "F"}:
            return
        if b.chance(3, 10):
            b.add_volatile(atk, "attract", source=me, effect=self.id)


@ability("Electromorphosis")
class Electromorphosis(AbilityBase):
    def on_defender_damaging_hit(self, ctx):
        ctx.battle.add_volatile(ctx.defender, "charge", effect=self.id)


@ability("Wind Power")
class WindPower(AbilityBase):
    def on_any_side_condition_start(self, ctx):
        if ctx.effect == "tailwind" and ctx.holder.side is ctx.side:
            ctx.battle.add_volatile(ctx.holder, "charge", effect=self.id)

    def on_defender_damaging_hit(self, ctx):
        if ctx.move.flags.get("wind"):
            ctx.battle.add_volatile(ctx.defender, "charge", effect=self.id)


@ability("Toxic Debris")
class ToxicDebris(AbilityBase):
    def on_defender_damaging_hit(self, ctx):
        if ctx.move.category == "Physical":
            ctx.battle.add_side_condition(ctx.attacker.side, "toxicspikes", ctx.defender, max_layers=2)
