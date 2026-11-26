"""Itens que reagem a um golpe, a um estágio ou ao estado do campo (um uso e acabou)."""
from vgc_ai.engine.registry import ItemBase, item


def _stat_on_hit(name, type_, stat):
    """+1 de um stat quando atingido por um golpe do tipo (Absorb Bulb, Cell Battery...)."""
    @item(name)
    class _OnHit(ItemBase):
        def on_defender_damaging_hit(self, ctx):
            d = ctx.defender
            if ctx.move.type == type_ and not d.fainted:
                ctx.battle.use_item(d)

        def on_use(self, battle, p):
            battle.boost(p, {stat: 1}, source=p, effect=self.id)
    return _OnHit


_stat_on_hit("Absorb Bulb", "Water", "spa")
_stat_on_hit("Luminous Moss", "Water", "spd")
_stat_on_hit("Cell Battery", "Electric", "atk")
_stat_on_hit("Snowball", "Ice", "atk")


def _category_berry(name, category, stat):
    @item(name, is_berry=True)
    class _CatBerry(ItemBase):
        def on_defender_damaging_hit(self, ctx):
            d = ctx.defender
            if ctx.move.category == category and not d.fainted:
                ctx.battle.eat_item(d)

        def on_eat(self, battle, p):
            battle.boost(p, {stat: 1}, source=p, effect=self.id)
    return _CatBerry


_category_berry("Kee Berry", "Physical", "def")
_category_berry("Maranga Berry", "Special", "spd")


def _retaliation_berry(name, category):
    """Jaboca/Rowap: quem acertou com golpe da categoria perde 1/8 do HP máximo."""
    @item(name, is_berry=True)
    class _Retaliate(ItemBase):
        def on_defender_damaging_hit(self, ctx):
            b, atk, d = ctx.battle, ctx.attacker, ctx.defender
            if ctx.move.category != category or atk.fainted or d.fainted:
                return
            ab = b.ability_of(atk)
            if ab and ab.id == "magicguard":
                return
            if b.eat_item(d):
                ab = b.ability_of(d)
                b.damage(atk, atk.max_hp // (4 if ab and ab.id == "ripen" else 8), source=d,
                         effect=self.id, effect_type="item")
    return _Retaliate


_retaliation_berry("Jaboca Berry", "Physical")
_retaliation_berry("Rowap Berry", "Special")


@item("Enigma Berry", is_berry=True)
class EnigmaBerry(ItemBase):
    def on_defender_damaging_hit(self, ctx):
        d = ctx.defender
        if ctx.type_mod > 0 and not d.fainted:
            ctx.battle.eat_item(d)

    def on_eat(self, battle, p):
        battle.heal(p, p.max_hp // 4, effect="enigmaberry")


def _seed(name, terrain, stat):
    @item(name)
    class _Seed(ItemBase):
        def on_update(self, ctx):
            if ctx.battle.terrain == terrain:
                ctx.battle.use_item(ctx.subject)

        def on_use(self, battle, p):
            battle.boost(p, {stat: 1}, source=p, effect=self.id)
    return _Seed


_seed("Electric Seed", "electricterrain", "def")
_seed("Grassy Seed", "grassyterrain", "def")
_seed("Misty Seed", "mistyterrain", "spd")
_seed("Psychic Seed", "psychicterrain", "spd")


@item("Room Service")
class RoomService(ItemBase):
    def on_update(self, ctx):
        if "trickroom" in ctx.battle.pseudo_weather:
            ctx.battle.use_item(ctx.subject)

    def on_use(self, battle, p):
        battle.boost(p, {"spe": -1}, source=p, effect="roomservice")


@item("Throat Spray")
class ThroatSpray(ItemBase):
    def on_after_move(self, ctx):
        if ctx.move is not None and ctx.move.flags.get("sound") and ctx.hits \
                and not ctx.attacker.fainted:
            ctx.battle.use_item(ctx.attacker)

    def on_use(self, battle, p):
        battle.boost(p, {"spa": 1}, source=p, effect="throatspray")


@item("Adrenaline Orb")
class AdrenalineOrb(ItemBase):
    def on_after_boost(self, ctx):
        if ctx.effect == "intimidate" and "atk" in (ctx.relay or {}):
            ctx.battle.use_item(ctx.subject)

    def on_use(self, battle, p):
        battle.boost(p, {"spe": 1}, source=p, effect="adrenalineorb")


@item("Blunder Policy")
class BlunderPolicy(ItemBase):
    def on_miss(self, ctx):
        if not ctx.move.ohko:
            ctx.battle.use_item(ctx.subject)

    def on_use(self, battle, p):
        battle.boost(p, {"spe": 2}, source=p, effect="blunderpolicy")


@item("Eject Button")
class EjectButton(ItemBase):
    """Atingido por um golpe, o portador troca ao fim do golpe (quem escolhe é o dono)."""

    def on_defender_damaging_hit(self, ctx):
        b, d = ctx.battle, ctx.defender
        if d.fainted or not b.available_switches(d.side):
            return
        if b.use_item(d):
            b.request_switch(d, "choose")


@item("Eject Pack")
class EjectPack(ItemBase):
    """Ao ter um stat reduzido, o portador troca ao fim do golpe."""

    def on_after_boost(self, ctx):
        b, p = ctx.battle, ctx.subject
        if p.fainted or not any(v < 0 for v in (ctx.relay or {}).values()):
            return
        if b.available_switches(p.side) and b.use_item(p):
            b.request_switch(p, "choose")


@item("Red Card")
class RedCard(ItemBase):
    """Atingido por um golpe, quem atacou é arrastado para fora (aleatório)."""

    def on_defender_damaging_hit(self, ctx):
        b, atk, d = ctx.battle, ctx.attacker, ctx.defender
        if d.fainted or atk.fainted or not b.available_switches(atk.side) or not b.can_drag_out(atk):
            return
        if b.use_item(d):
            b.request_switch(atk, "drag")


@item("Mirror Herb")
class MirrorHerb(ItemBase):
    """Guarda os aumentos de estágio dos adversários e os copia, uma vez, depois da ação."""

    def on_foe_after_boost(self, ctx):
        if ctx.effect in ("opportunist", "mirrorherb"):
            return
        store = ctx.holder.item_state.setdefault("boosts", {})
        for stat, v in (ctx.relay or {}).items():
            if v > 0:
                store[stat] = store.get(stat, 0) + v

    def on_update(self, ctx):
        if ctx.subject.item_state.get("boosts"):
            ctx.battle.use_item(ctx.subject)

    def on_use(self, battle, p):
        battle.boost(p, dict(p.item_state.get("boosts", {})), source=p, effect="mirrorherb")
