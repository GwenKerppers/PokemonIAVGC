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
        def on_switch_in(self, ctx):
            ctx.battle.log(f"{ctx.holder.name} está com duas abilities ({self.name}).")

        def on_foe_try_eat_item(self, ctx):
            return False      # Unnerve embutido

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


@ability("Magic Bounce", breakable=True)
class MagicBounce(AbilityBase):
    def on_defender_try_hit(self, ctx):
        from vgc_ai.engine.reflect import reflect_status
        if reflect_status(ctx.battle, ctx.defender, ctx.attacker, ctx.move):
            return False


@ability("Cursed Body")
class CursedBody(AbilityBase):
    def on_defender_damaging_hit(self, ctx):
        b, atk, me, m = ctx.battle, ctx.attacker, ctx.defender, ctx.move
        if atk.fainted or "disable" in atk.volatiles or m.id == "struggle" or m.flags.get("futuremove"):
            return
        if b.chance(3, 10):
            b.add_volatile(atk, "disable", source=me, effect=m.id)


@ability("Dancer")
class Dancer(AbilityBase):
    def on_any_after_move(self, ctx):
        holder, m = ctx.holder, ctx.move
        if holder is ctx.attacker or holder.fainted or m.is_external or not m.flags.get("dance"):
            return
        from vgc_ai.engine.executor import use_move
        copy = m.copy()
        copy.is_external = True
        use_move(ctx.battle, holder, copy, None, deduct_pp=False)


@ability("Mycelium Might")
class MyceliumMight(AbilityBase):
    def on_fractional_priority(self, ctx):
        if ctx.move.category == "Status":
            return ctx.relay - 0.1

    def on_modify_move(self, ctx):
        if ctx.move.category == "Status":
            ctx.move.ignore_ability = True


@ability("Disguise", breakable=True, suppressible=False)
class Disguise(AbilityBase):
    """O disfarce de Mimikyu absorve o primeiro golpe (depois perde 1/8 do HP)."""

    def on_damage(self, ctx):
        p = ctx.subject
        if ctx.effect_type != "move" or not p.species.startswith("Mimikyu") \
                or p.ability_state.get("busted"):
            return
        p.ability_state["busted"] = True
        p.species = "Mimikyu-Busted"
        ctx.battle.log(f"O disfarce de {p.name} foi desfeito!")
        ctx.battle.direct_damage(p, p.max_hp // 8)
        return False


@ability("Ice Face", breakable=True, suppressible=False)
class IceFace(AbilityBase):
    """A cabeça de gelo de Eiscue absorve um golpe físico; volta na neve."""

    def on_damage(self, ctx):
        p, m = ctx.subject, ctx.move
        if ctx.effect_type != "move" or m is None or m.category != "Physical":
            return
        if p.species != "Eiscue" or p.ability_state.get("busted"):
            return
        p.ability_state["busted"] = True
        p.species = "Eiscue-Noice"
        ctx.battle.log(f"A cabeça de gelo de {p.name} quebrou!")
        return False

    def on_any_field_change(self, ctx):
        p = ctx.holder
        if p.species == "Eiscue-Noice" and ctx.battle.weather() in ("snow", "hail"):
            p.species = "Eiscue"
            p.ability_state["busted"] = False
            ctx.battle.log(f"{p.name} recuperou a cabeça de gelo.")


@ability("Hunger Switch")
class HungerSwitch(AbilityBase):
    def on_residual(self, ctx):
        p = ctx.subject
        if p.species.startswith("Morpeko") and not p.fainted:
            p.species = "Morpeko" if p.species == "Morpeko-Hangry" else "Morpeko-Hangry"


@ability("Imposter")
class Imposter(AbilityBase):
    """Ao entrar em campo, vira uma cópia do Pokémon à sua frente (ver Battle.transform_into)."""

    def on_switch_in(self, ctx):
        b, p = ctx.battle, ctx.subject
        if p.transform_backup or p.side is None:
            return
        foe = b.sides[1 - b.sides.index(p.side)]
        if p not in p.side.active:
            return
        pos = p.side.active.index(p)
        opposite = foe.active[len(foe.active) - 1 - pos] if foe.active else None
        if opposite is not None and not opposite.fainted:
            b.transform_into(p, opposite)


@ability("Opportunist")
class Opportunist(AbilityBase):
    """Copia os aumentos de estágio dos adversários (não os de Opportunist/Mirror Herb)."""

    def on_foe_after_boost(self, ctx):
        if ctx.effect in ("opportunist", "mirrorherb"):
            return
        ups = {s: v for s, v in (ctx.relay or {}).items() if v > 0}
        if ups:
            ctx.battle.boost(ctx.holder, ups, source=ctx.holder, effect="opportunist")


@ability("Illusion")
class Illusion(AbilityBase):
    """Entra disfarçado do último reserva vivo; a ilusão cai quando leva dano de um golpe.

    O motor só guarda o disfarce em `ability_state["illusion"]` (nome aparente); use
    `battle.apparent_name(p)` onde quem observa não deve ver a identidade real.
    """

    def on_switch_in(self, ctx):
        p = ctx.subject
        reserves = ctx.battle.available_switches(p.side)
        if reserves:
            p.ability_state["illusion"] = reserves[-1].name
        else:
            p.ability_state.pop("illusion", None)

    def on_defender_damaging_hit(self, ctx):
        p = ctx.defender
        if p.ability_state.pop("illusion", None):
            ctx.battle.log(f"A ilusão de {p.name} acabou!")
