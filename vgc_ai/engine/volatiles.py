"""Condições voláteis de um Pokémon (confusão, flinch, Protect, Substitute...).

Ficam em `pokemon.volatiles[id]` (um dict de estado). Usam os mesmos ganchos
`on_<evento>` das abilities; `ctx.holder` é o Pokémon que tem o volátil.
"""
from vgc_ai.engine.conditions import ConditionBase, condition


def _active(battle, p):
    return p is not None and not p.fainted and p in battle.active_pokemon()


@condition("Confusion")
class Confusion(ConditionBase):
    def start(self, battle, target, source, state, effect):
        state["turns"] = battle.rng.randint(2, 5)
        return True

    def on_before_move(self, ctx):
        p, b = ctx.subject, ctx.battle
        st = ctx.cond_state
        st["turns"] -= 1
        if st["turns"] <= 0:
            del p.volatiles["confusion"]
            b.log(f"{p.name} não está mais confuso.")
            return
        b.log(f"{p.name} está confuso.")
        if not b.chance(1, 3):
            return
        from vgc_ai.engine.damage import confusion_damage
        b.damage(p, confusion_damage(b, p), source=p, effect="confused", effect_type="move")
        return False


@condition("Flinch")
class Flinch(ConditionBase):
    def on_before_move(self, ctx):
        ctx.battle.log(f"{ctx.subject.name} se encolheu e não consegue se mover!")
        ctx.battle.run_event("flinch", subject=ctx.subject)
        return False


@condition("Attract")
class Attract(ConditionBase):
    def can_add(self, battle, target, source):
        return source is not None and {target.gender, source.gender} == {"M", "F"}

    def on_before_move(self, ctx):
        p, b = ctx.subject, ctx.battle
        src = ctx.cond_state.get("source")
        if not _active(b, src):
            del p.volatiles["attract"]
            return
        if b.chance(1, 2):
            b.log(f"{p.name} está apaixonado e não consegue se mover!")
            return False


@condition("Taunt")
class Taunt(ConditionBase):
    def start(self, battle, target, source, state, effect):
        state["turns"] = 3
        return True

    def on_before_move(self, ctx):
        m = ctx.move
        if m is not None and m.category == "Status" and m.id != "mefirst":
            ctx.battle.log(f"{ctx.subject.name} não pode usar {m.name} por causa do Taunt.")
            return False

    def on_disable_move(self, ctx):
        if ctx.move is not None and ctx.move.category == "Status":
            return False


@condition("Torment")
class Torment(ConditionBase):
    def on_before_move(self, ctx):
        p, m = ctx.subject, ctx.move
        if m is not None and p.last_move == m.id and m.id != "struggle":
            ctx.battle.log(f"{p.name} não pode usar o mesmo golpe duas vezes (Torment).")
            return False

    def on_disable_move(self, ctx):
        if ctx.move is not None and ctx.subject.last_move == ctx.move.id:
            return False


@condition("Encore")
class Encore(ConditionBase):
    def can_add(self, battle, target, source):
        return bool(target.last_move)

    def start(self, battle, target, source, state, effect):
        state["move"] = target.last_move
        state["turns"] = 3
        return True


@condition("Disable")
class Disable(ConditionBase):
    def can_add(self, battle, target, source):
        return bool(target.last_move)

    def start(self, battle, target, source, state, effect):
        state["move"] = target.last_move
        state["turns"] = 4
        return True

    def on_before_move(self, ctx):
        if ctx.move is not None and ctx.move.id == ctx.cond_state.get("move"):
            ctx.battle.log(f"{ctx.subject.name} não pode usar {ctx.move.name} (Disable).")
            return False

    def on_disable_move(self, ctx):
        if ctx.move is not None and ctx.move.id == ctx.cond_state.get("move"):
            return False


@condition("Leech Seed")
class LeechSeed(ConditionBase):
    def can_add(self, battle, target, source):
        return not target.has_type("Grass")

    def on_residual(self, ctx):
        p, b = ctx.subject, ctx.battle
        src = ctx.cond_state.get("source")
        if not _active(b, src) or p.fainted:
            return
        dealt = b.damage(p, p.max_hp // 8, source=src, effect="leechseed", effect_type="other")
        if dealt:
            b.heal(src, dealt, source=p, effect="leechseed")


@condition("Partially Trapped")
class PartiallyTrapped(ConditionBase):
    def start(self, battle, target, source, state, effect):
        state["turns"] = battle.rng.randint(4, 5)
        return True

    def on_residual(self, ctx):
        p, b = ctx.subject, ctx.battle
        src = ctx.cond_state.get("source")
        if not _active(b, src):
            del p.volatiles["partiallytrapped"]
            return
        b.damage(p, p.max_hp // 8, source=src, effect="partiallytrapped", effect_type="other")


@condition("Focus Energy")
class FocusEnergy(ConditionBase):
    def on_modify_crit_ratio(self, ctx):
        return ctx.relay + 2


@condition("Dragon Cheer")
class DragonCheer(ConditionBase):
    def on_modify_crit_ratio(self, ctx):
        return ctx.relay + (2 if ctx.subject.has_type("Dragon") else 1)


@condition("Charge")
class Charge(ConditionBase):
    def start(self, battle, target, source, state, effect):
        state["turns"] = 2
        return True

    def on_attacker_base_power(self, ctx):
        if ctx.move.type == "Electric":
            ctx.chain_modify(2)

    def on_after_move(self, ctx):
        m = ctx.move
        if m.type == "Electric" and m.id != "charge":
            ctx.subject.volatiles.pop("charge", None)


@condition("Yawn")
class Yawn(ConditionBase):
    def can_add(self, battle, target, source):
        return not target.status

    def start(self, battle, target, source, state, effect):
        state["turns"] = 2
        return True

    def end(self, battle, pokemon, state):
        battle.set_status(pokemon, "slp", source=state.get("source"), effect="yawn")


@condition("Locked Move")
class LockedMove(ConditionBase):
    def start(self, battle, target, source, state, effect):
        state["move"] = effect
        state["turns"] = battle.rng.randint(2, 3)
        return True

    def end(self, battle, pokemon, state):
        battle.add_volatile(pokemon, "confusion", effect="lockedmove")


@condition("Substitute")
class Substitute(ConditionBase):
    """O estado guarda o HP do substituto (definido pelo golpe Substitute)."""


# ------------------------------------------------------------------ proteções
def _protect(name, *, damaging_only=False, on_contact=None):
    @condition(name)
    class _Protect(ConditionBase):
        def on_defender_try_hit(self, ctx):
            a, d, m, b = ctx.attacker, ctx.defender, ctx.move, ctx.battle
            if a is d or not m.flags.get("protect") or m.breaks_protect:
                return
            if damaging_only and m.category == "Status":
                return
            aab = b.ability_of(a)
            if aab and getattr(aab, "ignores_protect_on_contact", False) and b.makes_contact(m, a, d):
                return
            b.log(f"{d.name} se protegeu ({name})!")
            if on_contact and b.makes_contact(m, a, d):
                on_contact(b, a, d)
            return False
    return _Protect


_protect("Protect")
_protect("King's Shield", damaging_only=True,
         on_contact=lambda b, a, d: b.boost(a, {"atk": -1}, source=d, effect="kingsshield"))
_protect("Spiky Shield",
         on_contact=lambda b, a, d: b.damage(a, a.max_hp // 8, source=d, effect="spikyshield",
                                             effect_type="other"))
_protect("Baneful Bunker",
         on_contact=lambda b, a, d: b.set_status(a, "psn", source=d, effect="banefulbunker"))
_protect("Obstruct", damaging_only=True,
         on_contact=lambda b, a, d: b.boost(a, {"def": -2}, source=d, effect="obstruct"))
_protect("Silk Trap", damaging_only=True,
         on_contact=lambda b, a, d: b.boost(a, {"spe": -1}, source=d, effect="silktrap"))
_protect("Burning Bulwark",
         on_contact=lambda b, a, d: b.set_status(a, "brn", source=d, effect="burningbulwark"))


@condition("Endure")
class Endure(ConditionBase):
    def on_damage(self, ctx):
        p = ctx.subject
        if ctx.effect_type == "move" and ctx.relay >= p.hp:
            return p.hp - 1


@condition("Stall")
class Stall(ConditionBase):
    """Contador de usos seguidos de Protect e afins (chance 1/3, 1/9, ...)."""


# ----------------------------------------------------------------- mais voláteis
@condition("Must Recharge")
class MustRecharge(ConditionBase):
    def start(self, battle, target, source, state, effect):
        state["turns"] = 2
        return True

    def on_before_move(self, ctx):
        p = ctx.subject
        ctx.battle.log(f"{p.name} precisa recarregar!")
        p.volatiles.pop("mustrecharge", None)
        p.volatiles.pop("truant", None)
        return False


def _redirector(name, powder=False):
    @condition(name)
    class _Redirect(ConditionBase):
        def on_any_redirect_target(self, ctx):
            holder, atk, m = ctx.holder, ctx.attacker, ctx.move
            if holder.side is atk.side or holder.fainted or m.target not in ("normal", "any"):
                return
            if powder:
                ab = ctx.battle.ability_of(atk)
                if atk.has_type("Grass") or ctx.battle.has_item(atk, "safetygoggles") or (ab and ab.id == "overcoat"):
                    return
            return holder
    return _Redirect


_redirector("Follow Me")
_redirector("Rage Powder", powder=True)


@condition("Helping Hand")
class HelpingHand(ConditionBase):
    def on_attacker_base_power(self, ctx):
        ctx.chain_modify(3, 2)


@condition("Destiny Bond")
class DestinyBond(ConditionBase):
    def on_defender_faint_by(self, ctx):
        if ctx.attacker is not None and not ctx.attacker.fainted \
                and ctx.attacker.side is not ctx.defender.side:
            ctx.battle.log(f"{ctx.defender.name} levou {ctx.attacker.name} junto (Destiny Bond)!")
            ctx.battle.faint(ctx.attacker)

    def on_before_move(self, ctx):
        ctx.subject.volatiles.pop("destinybond", None)


@condition("Aqua Ring")
class AquaRing(ConditionBase):
    def on_residual(self, ctx):
        ctx.battle.heal(ctx.subject, ctx.subject.max_hp // 16, effect="aquaring")


@condition("Ingrain")
class Ingrain(ConditionBase):
    def on_residual(self, ctx):
        ctx.battle.heal(ctx.subject, ctx.subject.max_hp // 16, effect="ingrain")


@condition("Heal Block")
class HealBlock(ConditionBase):
    def on_try_heal(self, ctx):
        return False

    def on_before_move(self, ctx):
        if ctx.move is not None and ctx.move.flags.get("heal"):
            ctx.battle.log(f"{ctx.subject.name} não pode se curar (Heal Block).")
            return False

    def on_disable_move(self, ctx):
        if ctx.move is not None and ctx.move.flags.get("heal"):
            return False


@condition("Lock-On")
class LockOn(ConditionBase):
    """Fica em quem usou Lock-On: o próximo golpe contra `target` nunca erra."""

    def on_attacker_accuracy(self, ctx):
        if ctx.defender is ctx.cond_state.get("target"):
            return True


MINIMIZE_MOVES = ("stomp", "steamroller", "bodyslam", "flyingpress", "dragonrush", "heatcrash",
                  "heavyslam", "maliciousmoonsault", "supercellslam")


@condition("Minimize")
class Minimize(ConditionBase):
    def on_defender_accuracy(self, ctx):
        if ctx.move.id in MINIMIZE_MOVES:
            return True

    def on_defender_modify_damage(self, ctx):
        if ctx.move.id in MINIMIZE_MOVES:
            ctx.chain_modify(2)


@condition("Imprison")
class Imprison(ConditionBase):
    def on_foe_before_move(self, ctx):
        if ctx.move is not None and ctx.move.id in {m.id for m in ctx.holder.moves}:
            ctx.battle.log(f"{ctx.subject.name} não pode usar {ctx.move.name} (Imprison).")
            return False


@condition("Salt Cure")
class SaltCure(ConditionBase):
    def on_residual(self, ctx):
        p = ctx.subject
        frac = 4 if (p.has_type("Water") or p.has_type("Steel")) else 8
        ctx.battle.damage(p, p.max_hp // frac, effect="saltcure", effect_type="other")


@condition("Focus Punch")
class FocusPunchState(ConditionBase):
    def on_defender_damaging_hit(self, ctx):
        if ctx.move.category != "Status":
            ctx.cond_state["lost"] = True


@condition("Beak Blast")
class BeakBlastState(ConditionBase):
    def on_defender_damaging_hit(self, ctx):
        a, d, b = ctx.attacker, ctx.defender, ctx.battle
        if not a.fainted and b.makes_contact(ctx.move, a, d):
            b.set_status(a, "brn", source=d, effect="beakblast")


@condition("Shell Trap")
class ShellTrapState(ConditionBase):
    def on_defender_damaging_hit(self, ctx):
        if ctx.move.category == "Physical":
            ctx.cond_state["got_hit"] = True


# sem efeito próprio: a regra está em outro lugar (Battle.is_grounded, ability_of, golpes)
for _name in ("Gastro Acid", "Magnet Rise", "Smack Down", "No Retreat", "Roost", "Defense Curl",
              "Fury Cutter", "Rollout", "Two Turn Move", "Power Trick", "Tar Shot", "Sparkling Aria",
              "Stockpile"):
    condition(_name)(type(_name.replace(" ", ""), (ConditionBase,), {}))


# ------------------------------------------------------ semi-invulnerabilidade (dois turnos)
def _semi_invulnerable(name, hits_through, doubled):
    @condition(name)
    class _Invulnerable(ConditionBase):
        def on_defender_try_hit(self, ctx):
            a, d, m, b = ctx.attacker, ctx.defender, ctx.move, ctx.battle
            if a is d or m.id in hits_through:
                return
            aab = b.ability_of(a)
            if aab and aab.id == "noguard":
                return
            if a.volatiles.get("lockon", {}).get("target") is d:
                return
            b.log(f"{d.name} está fora de alcance de {m.name}.")
            return False

        def on_defender_modify_damage(self, ctx):
            if ctx.move.id in doubled:
                ctx.chain_modify(2)
    return _Invulnerable


_AIR = ("gust", "twister", "thunder", "skyuppercut", "hurricane", "smackdown", "thousandarrows")
_semi_invulnerable("Fly", _AIR, ("gust", "twister"))
_semi_invulnerable("Bounce", _AIR, ("gust", "twister"))
_semi_invulnerable("Dig", ("earthquake", "magnitude", "fissure"), ("earthquake", "magnitude"))
_semi_invulnerable("Dive", ("surf", "whirlpool"), ("surf", "whirlpool"))
_semi_invulnerable("Phantom Force", (), ())
_semi_invulnerable("Shadow Force", (), ())


# ------------------------------------------------------------------- mais voláteis
@condition("Perish Song")
class PerishSong(ConditionBase):
    def start(self, battle, target, source, state, effect):
        state["turns"] = 4
        return True

    def end(self, battle, pokemon, state):
        if not pokemon.fainted:
            battle.log(f"{pokemon.name} foi derrubado pelo Perish Song!")
            battle.faint(pokemon)


@condition("Glaive Rush")
class GlaiveRush(ConditionBase):
    def on_defender_accuracy(self, ctx):
        return True

    def on_defender_modify_damage(self, ctx):
        ctx.chain_modify(2)

    def on_before_move(self, ctx):
        ctx.subject.volatiles.pop("glaiverush", None)


@condition("Syrup Bomb")
class SyrupBomb(ConditionBase):
    def start(self, battle, target, source, state, effect):
        state["turns"] = 3
        return True

    def on_residual(self, ctx):
        ctx.battle.boost(ctx.subject, {"spe": -1}, source=ctx.cond_state.get("source"), effect="syrupbomb")


@condition("Throat Chop")
class ThroatChop(ConditionBase):
    def start(self, battle, target, source, state, effect):
        state["turns"] = 2
        return True

    def on_before_move(self, ctx):
        if ctx.move is not None and ctx.move.flags.get("sound"):
            ctx.battle.log(f"{ctx.subject.name} não pode usar golpes de som (Throat Chop).")
            return False

    def on_disable_move(self, ctx):
        if ctx.move is not None and ctx.move.flags.get("sound"):
            return False


@condition("Curse")
class CurseVolatile(ConditionBase):
    def on_residual(self, ctx):
        p = ctx.subject
        ctx.battle.damage(p, p.max_hp // 4, effect="curse", effect_type="other")


@condition("Magic Coat")
class MagicCoat(ConditionBase):
    def on_defender_try_hit(self, ctx):
        from vgc_ai.engine.reflect import reflect_status
        if reflect_status(ctx.battle, ctx.defender, ctx.attacker, ctx.move):
            return False
