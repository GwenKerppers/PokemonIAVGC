"""Intimidate e tudo que interage com mudanças de estágio."""
from vgc_ai.engine.registry import AbilityBase, ability


@ability("Intimidate")
class Intimidate(AbilityBase):
    def on_switch_in(self, ctx):
        b, me = ctx.battle, ctx.holder
        for foe in b.foes(me):
            if "substitute" in foe.volatiles:
                b.log(f"{foe.name} está protegido pelo Substitute.")
                continue
            b.boost(foe, {"atk": -1}, source=me, effect="intimidate")


def _intimidate_immune(name, volatiles=(), pending="", **attrs):
    @ability(name, breakable=True, pending=pending, **attrs)
    class _Immune(AbilityBase):
        def on_try_boost(self, ctx):
            if ctx.effect == "intimidate" and "atk" in ctx.relay:
                del ctx.relay["atk"]
                ctx.battle.log(f"{ctx.subject.name} não é afetado pelo Intimidate ({self.id}).")

        def on_try_add_volatile(self, ctx):
            if ctx.relay in volatiles:
                return False
    return _Immune


_intimidate_immune("Inner Focus", ("flinch",))
_intimidate_immune("Oblivious", ("attract", "taunt"))
_intimidate_immune("Own Tempo", ("confusion",))
_intimidate_immune("Scrappy", (), ignores_ghost_immunity=("Normal", "Fighting"))


@ability("Guard Dog", breakable=True)
class GuardDog(AbilityBase):
    def on_drag_out(self, ctx):
        return False

    def on_try_boost(self, ctx):
        if ctx.effect == "intimidate" and "atk" in ctx.relay:
            del ctx.relay["atk"]
            ctx.battle.boost(ctx.subject, {"atk": 1}, ctx.subject, self.id)


def _drop_blocker(name, stat=None, breakable=True):
    """Bloqueia reduções vindas de outros (todas, ou só de um stat)."""
    @ability(name, breakable=breakable)
    class _Blocker(AbilityBase):
        def on_try_boost(self, ctx):
            if ctx.source is None or ctx.source is ctx.subject:
                return
            for k in [k for k, v in ctx.relay.items() if v < 0 and (stat is None or k == stat)]:
                del ctx.relay[k]
                ctx.battle.log(f"{ctx.subject.name} teve {k} protegido por {self.name}.")
    return _Blocker


_drop_blocker("Clear Body")
_drop_blocker("White Smoke")
_drop_blocker("Full Metal Body", breakable=False)
_drop_blocker("Hyper Cutter", "atk")
_drop_blocker("Big Pecks", "def")


def _eye(name, breakable=True, pending="", **attrs):
    """Bloqueia queda de precisão causada por outros e ignora a evasão do alvo."""
    @ability(name, breakable=breakable, ignores_target_evasion=True, pending=pending, **attrs)
    class _Eye(AbilityBase):
        def on_try_boost(self, ctx):
            if ctx.source is not None and ctx.source is not ctx.subject \
                    and ctx.relay.get("accuracy", 0) < 0:
                del ctx.relay["accuracy"]
    return _Eye


_eye("Keen Eye")
_eye("Illuminate", breakable=False)
_eye("Mind's Eye", ignores_ghost_immunity=("Normal", "Fighting"))


@ability("Mirror Armor", breakable=True)
class MirrorArmor(AbilityBase):
    def on_try_boost(self, ctx):
        src, me = ctx.source, ctx.subject
        if src is None or src is me:
            return
        negatives = {k: v for k, v in ctx.relay.items() if v < 0}
        if not negatives:
            return
        for k in negatives:
            del ctx.relay[k]
        b = ctx.battle
        sab = b.ability_of(src)
        if sab and sab.id == "mirrorarmor":
            return
        b.log(f"{me.name} refletiu a redução com Mirror Armor!")
        b.boost(src, negatives, source=me, effect="mirrorarmor")


@ability("Contrary", breakable=True)
class Contrary(AbilityBase):
    def on_change_boost(self, ctx):
        for k in ctx.relay:
            ctx.relay[k] *= -1


@ability("Simple", breakable=True)
class Simple(AbilityBase):
    def on_change_boost(self, ctx):
        for k in ctx.relay:
            ctx.relay[k] *= 2


def _retaliate(name, stat):
    @ability(name)
    class _Retaliate(AbilityBase):
        def on_after_boost(self, ctx):
            src, me = ctx.source, ctx.subject
            if src is None or src.side is me.side:
                return
            if any(v < 0 for v in ctx.relay.values()):
                ctx.battle.boost(me, {stat: 2}, me, self.id)
    return _Retaliate


_retaliate("Defiant", "atk")
_retaliate("Competitive", "spa")


@ability("Unaware", breakable=True)
class Unaware(AbilityBase):
    """Ignora os estágios do oponente (ataque/defesa/precisão/evasão)."""

    def on_any_modify_boost(self, ctx):
        user = ctx.holder
        if ctx.subject is user:
            return
        if user is ctx.attacker and ctx.subject is ctx.defender:
            ctx.relay["def"] = ctx.relay["spd"] = ctx.relay["evasion"] = 0
        if ctx.subject is ctx.attacker and user is ctx.defender:
            ctx.relay["atk"] = ctx.relay["spa"] = ctx.relay["accuracy"] = 0
