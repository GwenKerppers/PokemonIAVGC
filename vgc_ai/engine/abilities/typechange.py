"""Abilities que mudam o tipo do golpe (-ate, Normalize, Liquid Voice)."""
from vgc_ai.engine.registry import AbilityBase, ability

# golpes cujo tipo nunca é alterado por essas abilities
NO_MODIFY_TYPE = {"judgment", "multiattack", "naturalgift", "revelationdance",
                  "technoblast", "terrainpulse", "weatherball", "hiddenpower"}


def _type_changer(name, new_type):
    @ability(name)
    class _Changer(AbilityBase):
        def on_modify_type(self, ctx):
            m = ctx.move
            if m.type == "Normal" and m.id not in NO_MODIFY_TYPE:
                m.type = new_type
                m.type_changer_boosted = self.id

        def on_attacker_base_power(self, ctx):
            if ctx.move.type_changer_boosted == self.id:
                ctx.chain_modify(4915, 4096)
    return _Changer


_type_changer("Pixilate", "Fairy")
_type_changer("Aerilate", "Flying")
_type_changer("Refrigerate", "Ice")
_type_changer("Galvanize", "Electric")


@ability("Normalize")
class Normalize(AbilityBase):
    def on_modify_type(self, ctx):
        m = ctx.move
        if m.id not in NO_MODIFY_TYPE:
            m.type = "Normal"
            m.type_changer_boosted = self.id

    def on_attacker_base_power(self, ctx):
        if ctx.move.type_changer_boosted == self.id:
            ctx.chain_modify(4915, 4096)


@ability("Liquid Voice")
class LiquidVoice(AbilityBase):
    def on_modify_type(self, ctx):
        if ctx.move.flags.get("sound"):
            ctx.move.type = "Water"
