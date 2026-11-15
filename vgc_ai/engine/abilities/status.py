"""Imunidade a status e a condições voláteis."""
from vgc_ai.engine.registry import AbilityBase, ability


def _status_block(name, statuses, breakable=True, **attrs):
    @ability(name, breakable=breakable, **attrs)
    class _Block(AbilityBase):
        def on_set_status(self, ctx):
            if statuses == "all" or ctx.relay in statuses:
                ctx.battle.log(f"{ctx.subject.name} não pode ficar com {ctx.relay} ({self.name}).")
                return False

        def on_switch_in(self, ctx):
            p = ctx.subject
            if p.status and (statuses == "all" or p.status in statuses):
                ctx.battle.cure_status(p, self.id)
    return _Block


_status_block("Immunity", ("psn", "tox"))
_status_block("Limber", ("par",))
_status_block("Insomnia", ("slp",))
_status_block("Vital Spirit", ("slp",))
_status_block("Water Veil", ("brn",))
_status_block("Magma Armor", ("frz",))


@ability("Purifying Salt", breakable=True)
class PurifyingSalt(AbilityBase):
    def on_set_status(self, ctx):
        return False

    def on_switch_in(self, ctx):
        ctx.battle.cure_status(ctx.subject, self.id)

    def _halve(self, ctx):
        if ctx.move is not None and ctx.move.type == "Ghost":
            ctx.chain_modify(1, 2)

    on_defender_modify_atk = _halve
    on_defender_modify_spa = _halve


@ability("Comatose", suppressible=False,
         pending="Sleep Talk e Snore tratarem como dormindo (golpes)")
class Comatose(AbilityBase):
    def on_set_status(self, ctx):
        return False


@ability("Leaf Guard", breakable=True)
class LeafGuard(AbilityBase):
    def on_set_status(self, ctx):
        if ctx.battle.weather() in ("sunnyday", "desolateland"):
            return False


def _veil(name, statuses):
    @ability(name, breakable=True)
    class _Veil(AbilityBase):
        def _block(self, ctx):
            if ctx.relay in statuses:
                return False

        on_set_status = _block
        on_ally_set_status = _block
    return _Veil


_veil("Pastel Veil", ("psn", "tox"))
_veil("Sweet Veil", ("slp",))


@ability("Flower Veil", breakable=True)
class FlowerVeil(AbilityBase):
    def _status(self, ctx):
        if ctx.subject.has_type("Grass"):
            return False

    def _boost(self, ctx):
        if ctx.subject.has_type("Grass") and ctx.source is not None and ctx.source is not ctx.subject:
            for k in [k for k, v in ctx.relay.items() if v < 0]:
                del ctx.relay[k]

    on_set_status = _status
    on_ally_set_status = _status
    on_try_boost = _boost
    on_ally_try_boost = _boost
