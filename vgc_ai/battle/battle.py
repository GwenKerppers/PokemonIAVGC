# vgc_ai/battle/battle.py
from vgc_ai.battle.weather import Weather
from vgc_ai.battle.terrain import Terrain
from vgc_ai.battle.rules import BattleRules

class Battle:
    def __init__(self, trainer1, trainer2, battle_rules=None, battle_type="single"):
        self.trainer1 = trainer1
        self.trainer2 = trainer2
        self.battle_rules = battle_rules if battle_rules else BattleRules()
        self.terrain = Terrain(None)  # Nenhum terreno ativo no início
        self.weather = Weather()  # Inicializa o clima
        self.battle_type = battle_type  # Define se a batalha é simples ou dupla

    def apply_battle_rules(self):
        """Aplica as regras da batalha, como limite de nível e tamanho do time."""
        self.battle_rules.apply_rules(self.trainer1, self.trainer2)

    def reset_teams(self):
        """Reseta o estado dos Pokémon de ambos os treinadores antes de cada batalha."""
        for trainer in [self.trainer1, self.trainer2]:
            for pokemon in trainer.pokemon_team:
                pokemon.reset()

    def battle_turn(self):
        """Executa um turno de batalha, aplicando os efeitos de terreno e clima e determinando a ordem de ataque."""
        if self.weather.is_active():
            for pokemon in self.trainer1.active_pokemon + self.trainer2.active_pokemon:
                self.weather.apply_effects(pokemon)

        if self.terrain.is_active():
            for pokemon in self.trainer1.active_pokemon + self.trainer2.active_pokemon:
                self.terrain.apply_effects(pokemon)

        # Determinação da ordem de batalha
        all_active_pokemons = self.trainer1.active_pokemon + self.trainer2.active_pokemon
        all_active_pokemons.sort(key=lambda p: p.speed, reverse=True)  # Ordena por velocidade

        for pokemon in all_active_pokemons:
            if pokemon.hp > 0:  # Apenas Pokémon vivos podem atacar
                trainer = self.trainer1 if pokemon in self.trainer1.active_pokemon else self.trainer2
                opponent_trainer = self.trainer2 if trainer == self.trainer1 else self.trainer1
                trainer.battle_turn(opponent_trainer, self.weather)
        
        for pokemon in self.trainer1.active_pokemon + self.trainer2.active_pokemon:
            if pokemon.ability:
                pokemon.ability.end_of_turn_effects(pokemon)

        # Reduzir a duração do clima e do terreno após o turno
        self.weather.decrement_turn()
        self.terrain.decrement_turn()

    def check_winner(self):
        if self.trainer2.all_pokemons_fainted():
            print(f"{self.trainer1.name} wins! Todos os Pokémon de {self.trainer2.name} estão desmaiados.")
            return self.trainer1
        elif self.trainer1.all_pokemons_fainted():
            print(f"{self.trainer2.name} wins! Todos os Pokémon de {self.trainer1.name} estão desmaiados.")
            return self.trainer2
        return None

    def start_battle(self, num_battles=1):
        """Inicia a batalha entre os treinadores."""
        self.apply_battle_rules()

        for battle_num in range(num_battles):
            print(f"Iniciando batalha {battle_num + 1}/{num_battles}...")

            # Resetar times antes de cada batalha
            self.reset_teams()

            # Selecionar Pokémon ativos (2 se for dupla, 1 se for simples)
            self.trainer1.choose_active_pokemon(num_active=2 if self.battle_type == "double" else 1)
            self.trainer2.choose_active_pokemon(num_active=2 if self.battle_type == "double" else 1)

            for pokemon in self.trainer1.active_pokemon:
                if pokemon.ability:
                    pokemon.ability.apply_on_entry(pokemon, self.trainer2.active_pokemon)

            for pokemon in self.trainer2.active_pokemon:
                if pokemon.ability:
                    pokemon.ability.apply_on_entry(pokemon, self.trainer1.active_pokemon)

            while True:
                self.battle_turn()
                winner = self.check_winner()
                if winner:
                    break

        print(f"Batalha concluída. O vencedor é {winner.name}!")
        return winner
