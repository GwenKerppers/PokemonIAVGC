"""Habilidades Ruin, Paradox e Supreme Overlord."""
from vgc_ai.engine.battle import SUN
from vgc_ai.engine.registry import AbilityBase, ability


def _ruin(name, stat):
    """Reduz em 25% o stat de todos os outros Pokémon em campo (não acumula)."""
    @ability(name)
    class _Ruin(AbilityBase):
        def on_switch_in(self, ctx):
            ctx.battle.log(f"{ctx.holder.name} espalhou {self.name}.")

        def _mod(self, ctx):
            b, holder = ctx.battle, ctx.holder
            if ctx.subject is holder or ctx.subject.ability == self.id:
                return
            holders = [q for q in b.active_pokemon() if q.ability == self.id and b.ability_of(q)]
            if holders and holders[0] is holder:
                ctx.chain_modify(3072, 4096)

    setattr(_Ruin, f"on_any_modify_{stat}", _Ruin._mod)
    return _Ruin


_ruin("Tablets of Ruin", "atk")
_ruin("Sword of Ruin", "def")
_ruin("Vessel of Ruin", "spa")
_ruin("Beads of Ruin", "spd")

_STATS = ("atk", "def", "spa", "spd", "spe")


def _paradox(name, active):
    """Aumenta o maior stat enquanto o clima/terreno certo está ativo ou por Booster Energy.

    Por clima/terreno, o bônus acaba quando o campo acaba. Por Booster Energy, dura até o
    Pokémon sair de campo. O item só é gasto se o campo não já estiver ativando a ability.
    """
    @ability(name)
    class _Paradox(AbilityBase):
        def _activate(self, p, b, booster):
            best = "atk"
            for s in _STATS:
                if b.get_stat(p, s, modified=False) > b.get_stat(p, best, modified=False):
                    best = s
            p.ability_state["paradox"] = best
            p.ability_state["booster"] = booster
            b.log(f"{p.name} aumentou seu {best} ({self.name}"
                  f"{', Booster Energy' if booster else ''}).")

        def _refresh(self, ctx, use_booster=False):
            p, b = ctx.holder, ctx.battle
            if p.fainted:
                return
            st = p.ability_state
            field_on = active(b)
            if "paradox" in st and not field_on and not st.get("booster"):
                st.pop("paradox")
            if "paradox" in st:
                return
            if field_on:
                self._activate(p, b, booster=False)
            elif use_booster and b.has_item(p, "boosterenergy"):
                b.use_item(p)
                self._activate(p, b, booster=True)

        on_switch_in = _refresh
        on_any_field_change = _refresh

        def on_update(self, ctx):
            # o item só é avaliado depois que a ação termina (como no jogo), para não
            # gastar Booster Energy antes de um Drought/Electric Surge que entra junto
            self._refresh(ctx, use_booster=True)

        def _make(stat):
            def _mod(self, ctx):
                if ctx.subject.ability_state.get("paradox") == stat:
                    if stat == "spe":
                        ctx.chain_modify(3, 2)
                    else:
                        ctx.chain_modify(5325, 4096)
            return _mod

    for s in _STATS:
        setattr(_Paradox, f"on_modify_{s}", _Paradox._make(s))
    return _Paradox


_paradox("Protosynthesis", lambda b: b.weather() in SUN)
_paradox("Quark Drive", lambda b: b.terrain == "electricterrain")


@ability("Supreme Overlord")
class SupremeOverlord(AbilityBase):
    TABLE = [4096, 4506, 4915, 5325, 5734, 6144]

    def on_switch_in(self, ctx):
        me = ctx.holder
        fallen = sum(1 for q in me.side.team if q is not me and q.fainted)
        me.ability_state["fallen"] = min(fallen, 5)

    def on_attacker_base_power(self, ctx):
        n = ctx.attacker.ability_state.get("fallen", 0)
        if n:
            ctx.chain_modify(self.TABLE[n], 4096)


@ability("Multitype", suppressible=False, pending="tipo do Arceus conforme a Plate (itens)")
class Multitype(AbilityBase):
    pass
