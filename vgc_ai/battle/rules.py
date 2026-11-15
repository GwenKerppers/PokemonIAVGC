# vgc_ai/battle/rules.py
class BattleRules:
    def __init__(self):
        self.level_cap = 50
        self.team_size = 6 # Cada jogador pode levar 6 Pokémon, mas só 2 ficam ativos

    def apply_rules(self, trainer1, trainer2):
        for trainer in [trainer1, trainer2]:
            if len(trainer.pokemon_team) < 2:
                print(f"{trainer.name} não tem Pokémon suficientes para uma batalha VGC!")
                return False
            
            for pokemon in trainer.pokemon_team:
                pokemon.auto_level()
                if not pokemon.check_play_restrictions(trainer.pokemon_team):
                    print(f"{pokemon.name} violates the battle rules and cannot be used.")
                    return False
        return True
