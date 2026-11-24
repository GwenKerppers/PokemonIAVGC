"""Itens defensivos e de proteção contra efeitos."""
from vgc_ai.engine.registry import ItemBase, item


@item("Rocky Helmet")
class RockyHelmet(ItemBase):
    def on_defender_damaging_hit(self, ctx):
        b, atk, me = ctx.battle, ctx.attacker, ctx.defender
        if atk.fainted or not b.makes_contact(ctx.move, atk, me):
            return
        b.damage(atk, atk.max_hp // 6, source=me, effect="rockyhelmet", effect_type="item")


@item("Weakness Policy")
class WeaknessPolicy(ItemBase):
    def on_defender_damaging_hit(self, ctx):
        m, d = ctx.move, ctx.defender
        if ctx.type_mod > 0 and not m.damage_fixed and not d.fainted:
            ctx.battle.use_item(d)

    def on_use(self, battle, p):
        battle.boost(p, {"atk": 2, "spa": 2}, source=p, effect="weaknesspolicy")


@item("Air Balloon")
class AirBalloon(ItemBase):
    """Deixa o portador fora do chão (ver Battle.is_grounded) até ser atingido."""

    def on_defender_damaging_hit(self, ctx):
        d = ctx.defender
        ctx.battle.log(f"O Air Balloon de {d.name} estourou.")
        ctx.battle.use_item(d)


@item("Covert Cloak")
class CovertCloak(ItemBase):
    def on_defender_modify_secondaries(self, ctx):
        return [s for s in ctx.relay if s.get("self")]


@item("Clear Amulet")
class ClearAmulet(ItemBase):
    def on_try_boost(self, ctx):
        if ctx.source is None or ctx.source is ctx.subject:
            return
        for k in [k for k, v in ctx.relay.items() if v < 0]:
            del ctx.relay[k]
            ctx.battle.log(f"{ctx.subject.name} teve {k} protegido por Clear Amulet.")


@item("Safety Goggles")
class SafetyGoggles(ItemBase):
    """Imune a clima de dano; a imunidade a pós (Spore...) está em Battle/volatiles."""

    def on_immunity(self, ctx):
        if ctx.relay in ("sandstorm", "hail"):
            return False


@item("Ability Shield")
class AbilityShield(ItemBase):
    """Protege a ability de Gastro Acid e Neutralizing Gas (ver Battle._gas_suppressed)."""
    pending = "bloquear troca/cópia de ability (Skill Swap, Mummy...) quando essas peças existirem"


@item("Iron Ball", ignore_klutz=True)
class IronBall(ItemBase):
    """Também derruba o portador ao chão (ver Battle.is_grounded)."""

    def on_modify_spe(self, ctx):
        ctx.chain_modify(2048, 4096)


@item("Macho Brace", ignore_klutz=True)
class MachoBrace(ItemBase):
    def on_modify_spe(self, ctx):
        ctx.chain_modify(2048, 4096)


@item("Heavy-Duty Boots")
class HeavyDutyBoots(ItemBase):
    """Imune a hazards de entrada (ver conditions._hazard_immune)."""


@item("Protective Pads")
class ProtectivePads(ItemBase):
    """Os golpes do portador não fazem contato (ver Battle.makes_contact)."""


@item("Shed Shell")
class ShedShell(ItemBase):
    """O portador sempre pode trocar (ver Battle.can_switch)."""


@item("Utility Umbrella")
class UtilityUmbrella(ItemBase):
    """Ignora os efeitos do clima de sol/chuva no dano recebido (ver damage.calc_damage)."""
