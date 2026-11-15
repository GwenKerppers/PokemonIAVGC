# vgc_ai/battle/trainer.py
import random

class Trainer:
    def __init__(self, name):
        self.name = name
        self.pokemon_team = []
        self.active_pokemon = None

    def add_pokemon(self, pokemon):
        self.pokemon_team.append(pokemon)

    def switch_active_pokemon(self, index):
        if index < len(self.pokemon_team):
            self.active_pokemon = self.pokemon_team[index]
            print(f"{self.name} escolheu {self.active_pokemon.name} como Pokémon ativo.")
        else:
            print("Índice inválido.")

    def choose_active_pokemon(self, num_active=2):
        """Escolhe Pokémon ativos para batalha (1 para single, 2 para double)."""
        available_pokemons = [pokemon for pokemon in self.pokemon_team if pokemon.hp > 0]

        if len(available_pokemons) < num_active:
            print(f"{self.name} não tem Pokémon suficientes para batalhar em modo duplo.")
            self.active_pokemon = available_pokemons  # Pode ser menos de 2
        else:
            self.active_pokemon = random.sample(available_pokemons, num_active)

        active_names = ', '.join(p.name for p in self.active_pokemon)
        print(f"{self.name} escolheu {active_names} como Pokémon ativos.")

    def select_random_pokemon(self):
        available_pokemons = [pokemon for pokemon in self.pokemon_team if pokemon.hp > 0]
        if available_pokemons:
            self.active_pokemon = random.choice(available_pokemons)
            print(f"{self.name} randomly selected {self.active_pokemon.name} as active Pokémon.")
        else:
            print(f"{self.name} has no available Pokémon.")

    def battle_turn(self, opponent_trainer, weather=None):
        """Executa um turno de batalha para cada Pokémon ativo do treinador."""
        for pokemon in self.active_pokemon:
            if pokemon.hp <= 0:
                print(f"{pokemon.name} está desmaiado e não pode atacar!")
                continue  

            if weather and weather.is_active():
                weather.apply_effects(pokemon)

            # Verifica se há Pokémon vivos no time adversário antes de tentar escolher um
            if not opponent_trainer.active_pokemon:
                print(f"{opponent_trainer.name} não tem mais Pokémon disponíveis!")
                return  # Finaliza o turno se não houver Pokémon adversários

            # Escolhe um Pokémon adversário aleatoriamente para atacar
            opponent_pokemon = random.choice(opponent_trainer.active_pokemon)
            pokemon.select_move(opponent_pokemon)
            pokemon.use_move(opponent_pokemon, weather=weather)

            # Verifica se o Pokémon adversário desmaiou e lida com isso
            if opponent_pokemon.hp <= 0:
                print(f"{opponent_pokemon.name} desmaiou!")
                if not opponent_trainer.handle_fainted_pokemon():
                    return  # Se não há mais Pokémon disponíveis, a batalha deve acabar

    def handle_fainted_pokemon(self):
        """Lida com Pokémon desmaiados em batalhas duplas."""
        self.active_pokemon = [p for p in self.active_pokemon if p.hp > 0]  # Remove desmaiados

        available_pokemons = [p for p in self.pokemon_team if p.hp > 0 and p not in self.active_pokemon]
        while len(self.active_pokemon) < 2 and available_pokemons:
            new_pokemon = available_pokemons.pop(0)  # Escolhe um novo Pokémon
            self.active_pokemon.append(new_pokemon)
            print(f"{self.name} enviou {new_pokemon.name} para a batalha!")

        return len(self.active_pokemon) > 0  # Retorna False se não houver mais Pokémon vivos

    def all_pokemons_fainted(self):
        return all(pokemon.hp == 0 for pokemon in self.pokemon_team)
