"""Golpes de regra própria que dependem de estado do turno: Struggle, Retaliate, Spite,
Topsy-Turvy, Tidy Up, Population Bomb, Uproar."""
from vgc_ai.engine.conditions import ConditionBase, condition
from vgc_ai.engine.special_moves import MoveHandler, special_move


@special_move("Struggle")
class Struggle(MoveHandler):
    """Golpe sem tipo: sem STAB, sem resistência e atinge Fantasma (o recuo está no executor)."""

    def on_modify_move(self, battle, attacker, move):
        move.type = "???"


@special_move("Retaliate")
class Retaliate(MoveHandler):
    """Poder dobrado se um aliado desmaiou no turno anterior."""

    def base_power(self, battle, attacker, target, move):
        return move.base_power * 2 if attacker.side.fainted_last_turn else move.base_power


@special_move("Spite")
class Spite(MoveHandler):
    """Tira 4 PP do último golpe do alvo."""
    skip_generic = True

    def on_hit(self, battle, attacker, target, move):
        mid = target.last_move
        if not mid or mid == "struggle":
            return False
        cur = target.pp.get(mid)
        if cur is None:
            base = next((m for m in target.moves if m.id == mid), None)
            if base is None:
                return False
            cur = base.pp
        if cur <= 0:
            return False
        target.pp[mid] = max(0, cur - 4)
        battle.log(f"{target.name} perdeu PP de {mid}.")
        return True


@special_move("Topsy-Turvy")
class TopsyTurvy(MoveHandler):
    """Inverte os estágios do alvo."""
    skip_generic = True

    def on_hit(self, battle, attacker, target, move):
        changed = False
        for stat, v in target.boosts.items():
            if v:
                target.boosts[stat] = -v
                changed = True
        if changed:
            battle.log(f"Os estágios de {target.name} foram invertidos.")
        return changed


_HAZARDS = ("spikes", "toxicspikes", "stealthrock", "stickyweb")


@special_move("Tidy Up")
class TidyUp(MoveHandler):
    """Remove hazards dos dois lados e todos os Substitutes (os estágios +1 vêm dos dados)."""

    def on_hit(self, battle, attacker, target, move):
        removed = False
        for p in battle.active_pokemon():
            if p.volatiles.pop("substitute", None) is not None:
                removed = True
        for side in battle.sides:
            for hazard in _HAZARDS:
                if side.conditions.pop(hazard, None) is not None:
                    removed = True
        return removed


@special_move("Population Bomb")
class PopulationBomb(MoveHandler):
    """Até 10 acertos, cada um com checagem de precisão (no executor).
    Com Loaded Dice acerta de 4 a 10 vezes sem checar precisão a cada golpe."""

    def on_modify_move(self, battle, attacker, move):
        if battle.has_item(attacker, "loadeddice"):
            move.multiaccuracy = False
            move.multihit = battle.rng.randint(4, 10)


@special_move("Uproar")
class UproarMove(MoveHandler):
    """Começa a algazarra (condição `uproar`); a trava do golpe e o bloqueio do sono estão nela."""

    def on_hit(self, battle, attacker, target, move):
        battle.add_volatile(attacker, "uproar", source=attacker, effect="uproar")


@condition("Uproar")
class Uproar(ConditionBase):
    """Trava o golpe por 3 turnos e impede qualquer Pokémon de dormir."""

    def start(self, battle, target, source, state, effect):
        state["move"] = effect or "uproar"
        state["turns"] = 3
        for p in battle.active_pokemon():
            if p.status == "slp":
                battle.cure_status(p, "uproar")
        return True

    def on_any_set_status(self, ctx):
        if ctx.relay == "slp":
            ctx.battle.log("Por causa da algazarra, ninguém consegue dormir.")
            return False

    def on_residual(self, ctx):
        p = ctx.subject
        if p.last_move == "struggle":
            p.volatiles.pop("uproar", None)


def _stronger_side(battle, attacker):
    """'Physical' se o Atk (com estágios) supera o Sp. Atk, senão 'Special'."""
    return "Physical" if battle.get_stat(attacker, "atk") > battle.get_stat(attacker, "spa") else "Special"


@special_move("Tera Blast")
class TeraBlast(MoveHandler):
    """Terastalizado: vira do tipo Tera e usa o maior entre Atk e Sp. Atk. (Stellar não existe aqui.)"""

    def on_modify_move(self, battle, attacker, move):
        if attacker.terastallized:
            move.type = attacker.terastallized
            move.category = _stronger_side(battle, attacker)


@special_move("Tera Starstorm")
class TeraStarstorm(MoveHandler):
    """Terapagos-Stellar: golpe Stellar em todos os adversários; super efetivo contra quem terastalizou."""

    def on_modify_move(self, battle, attacker, move):
        if attacker.species.lower().startswith("terapagos-stellar"):
            move.type = "Stellar"
            move.target = "allAdjacentFoes"
            move.category = _stronger_side(battle, attacker)


@special_move("Order Up")
class OrderUp(MoveHandler):
    """Dondozo comandado: ganha +1 no stat que depende da forma do Tatsugiri (Droopy: Def,
    Stretchy: Spe, Curly: Atk)."""

    def on_hit(self, battle, attacker, target, move):
        tat = attacker.volatiles.get("commanded", {}).get("source")
        if tat is None or not tat.species.lower().startswith("tatsugiri"):
            return
        form = tat.species.lower()
        stat = "def" if "droopy" in form else "spe" if "stretchy" in form else "atk"
        battle.boost(attacker, {stat: 1}, source=attacker, effect="orderup")
