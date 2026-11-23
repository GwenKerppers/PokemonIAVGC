from concurrent.futures import ThreadPoolExecutor

from vgc_ai.battle.battle import Battle
from vgc_ai.battle.rules import BattleRules
from vgc_ai.battle.trainer import Trainer
from vgc_ai.data.team_builder import select_team

def train_pokemon_model(pokemon):
    pokemon.train_model()

def main():
    print("Iniciando simulação de batalha...")

    battle_rules = BattleRules()

    # Criar treinadores
    trainer1 = Trainer("Ash")
    trainer2 = Trainer("Gary")

    # Selecionar Pokémon para os times
    print(f"Selecionando time de Pokémon para {trainer1.name}...")
    select_team(trainer1, battle_rules)  # Passa o battle_rules
    print(f"Selecionando time de Pokémon para {trainer2.name}...")
    select_team(trainer2, battle_rules)  # Passa o battle_rules

    # Garantir que cada treinador tenha ao menos 2 Pokémon ativos
    if len(trainer1.pokemon_team) < 2 or len(trainer2.pokemon_team) < 2:
        print("Ambos os treinadores devem ter ao menos 4 Pokémon para batalhas em dupla!")
        return

    # Iniciar a batalha em dupla
    battle = Battle(trainer1, trainer2, battle_rules, battle_type="double")
    battle.start_battle(num_battles=80)

    # Treinar modelos para ambos os treinadores após coleta de dados
    print("Treinando modelos para Ash e Gary...")
    pokemons = trainer1.pokemon_team + trainer2.pokemon_team
    with ThreadPoolExecutor() as executor:
        executor.map(train_pokemon_model, pokemons)
        
    # Carregar os modelos treinados antes da batalha final
    print("Carregando modelos treinados para a batalha final...")

    # Batalha final após treinamento
    print("Iniciando batalha final após treinamento...")
    battle.start_battle(num_battles=1)

if __name__ == "__main__":
    main()
