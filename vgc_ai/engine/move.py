"""Representação de um golpe no motor (dados no formato do Pokémon Showdown)."""
import copy as _copy
from dataclasses import dataclass, field, replace
from typing import Any, Optional

from vgc_ai.engine.registry import to_id


@dataclass
class Move:
    id: str
    name: str = ""
    type: str = "Normal"
    category: str = "Physical"          # Physical | Special | Status
    base_power: int = 0
    accuracy: Any = 100                 # int ou True (nunca erra)
    priority: int = 0
    target: str = "normal"
    flags: dict = field(default_factory=dict)
    secondary: Optional[dict] = None
    secondaries: Optional[list] = None
    crit_ratio: int = 1
    multihit: Any = None
    drain: Optional[list] = None
    recoil: Optional[list] = None
    heal: Optional[list] = None
    boosts: Optional[dict] = None
    self_effect: Optional[dict] = None
    status: Optional[str] = None
    volatile_status: Optional[str] = None
    side_condition: Optional[str] = None
    weather: Optional[str] = None
    terrain: Optional[str] = None
    pseudo_weather: Optional[str] = None
    ignore_immunity: bool = False
    ohko: Any = False
    pp: int = 5
    damage_fixed: Any = None             # 'level' ou número (Seismic Toss, Dragon Rage...)
    override_offensive_stat: Optional[str] = None
    override_defensive_stat: Optional[str] = None
    override_offensive_pokemon: Optional[str] = None
    ignore_defensive: bool = False
    ignore_offensive: bool = False
    will_crit: bool = False
    selfdestruct: Optional[str] = None
    self_switch: Any = None
    force_switch: bool = False
    stalling_move: bool = False
    breaks_protect: bool = False
    thaws_target: bool = False
    ignore_evasion: bool = False
    ignore_ability: bool = False
    tracks_target: bool = False
    multiaccuracy: bool = False
    self_boost: Optional[dict] = None
    sleep_usable: bool = False
    mind_blown_recoil: bool = False
    chloroblast_recoil: bool = False
    struggle_recoil: bool = False
    no_metronome: bool = False
    no_sleep_talk: bool = False
    has_bounced: bool = False            # já foi refletido por Magic Bounce/Magic Coat
    is_external: bool = False            # chamado por outro golpe/ability (não aciona Dancer)
    has_crash_damage: bool = False
    # marcas de execução (preenchidas pelas abilities durante o golpe)
    type_changer_boosted: Optional[str] = None
    prankster_boosted: bool = False
    has_sheer_force: bool = False

    def copy(self):
        """Cópia independente (efeitos secundários não vazam para o catálogo)."""
        return replace(
            self, flags=dict(self.flags),
            secondary=_copy.deepcopy(self.secondary),
            secondaries=_copy.deepcopy(self.secondaries),
            self_effect=_copy.deepcopy(self.self_effect),
            boosts=dict(self.boosts) if self.boosts else None,
            self_boost=_copy.deepcopy(self.self_boost),
        )

    def get_secondaries(self):
        """Lista de efeitos secundários (os dicts retornados podem ser alterados no lugar)."""
        if self.secondaries:
            return self.secondaries
        return [self.secondary] if self.secondary else []

    @classmethod
    def from_showdown(cls, d):
        return cls(
            id=to_id(d.get("name", "")),
            name=d.get("name", ""),
            type=d.get("type", "Normal"),
            category=d.get("category", "Status"),
            base_power=d.get("basePower", 0),
            accuracy=d.get("accuracy", 100),
            priority=d.get("priority", 0),
            target=d.get("target", "normal"),
            flags=dict(d.get("flags", {})),
            secondary=d.get("secondary"),
            secondaries=d.get("secondaries"),
            crit_ratio=d.get("critRatio", 1),
            multihit=d.get("multihit"),
            drain=d.get("drain"),
            recoil=d.get("recoil"),
            heal=d.get("heal"),
            boosts=d.get("boosts"),
            self_effect=d.get("self"),
            status=d.get("status"),
            volatile_status=d.get("volatileStatus"),
            side_condition=d.get("sideCondition"),
            weather=d.get("weather"),
            terrain=d.get("terrain"),
            pseudo_weather=d.get("pseudoWeather"),
            ignore_immunity=bool(d.get("ignoreImmunity", False)),
            ohko=d.get("ohko", False),
            pp=d.get("maxpp", d.get("pp", 5)),         # `maxpp`: PP máximo do Champions, (PP/5 + 1) * 4
            damage_fixed=d.get("damage"),
            override_offensive_stat=d.get("overrideOffensiveStat"),
            override_defensive_stat=d.get("overrideDefensiveStat"),
            override_offensive_pokemon=d.get("overrideOffensivePokemon"),
            ignore_defensive=bool(d.get("ignoreDefensive", False)),
            ignore_offensive=bool(d.get("ignoreOffensive", False)),
            will_crit=bool(d.get("willCrit", False)),
            selfdestruct=d.get("selfdestruct"),
            self_switch=d.get("selfSwitch"),
            force_switch=bool(d.get("forceSwitch", False)),
            stalling_move=bool(d.get("stallingMove", False)),
            breaks_protect=bool(d.get("breaksProtect", False)),
            thaws_target=bool(d.get("thawsTarget", False)),
            ignore_evasion=bool(d.get("ignoreEvasion", False)),
            ignore_ability=bool(d.get("ignoreAbility", False)),
            tracks_target=bool(d.get("tracksTarget", False)),
            multiaccuracy=bool(d.get("multiaccuracy", False)),
            self_boost=d.get("selfBoost"),
            sleep_usable=bool(d.get("sleepUsable", False)),
            mind_blown_recoil=bool(d.get("mindBlownRecoil", False)),
            chloroblast_recoil=bool(d.get("chloroblastRecoil", False)),
            struggle_recoil=bool(d.get("struggleRecoil", False)),
            no_metronome=bool(d.get("noMetronome", False)),
            no_sleep_talk=bool(d.get("noSleepTalk", False)),
            has_crash_damage=bool(d.get("hasCrashDamage", False)),
        )
