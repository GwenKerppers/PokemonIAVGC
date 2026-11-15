    # vgc_ai/models/ability.py

import random

class Ability:
        def __init__(self, name):
            self.name = name.lower()

        def apply_on_entry(self, user, opponents):
            """Aplica efeitos ao entrar em campo."""
            if self.name == "intimidate":
                for opponent in opponents:
                    if opponent.hp > 0:
                        print(f"{user.name} intimida {opponent.name}, reduzindo seu Ataque!")
                        opponent.attack = max(1, opponent.attack - 10)

            elif self.name == "trace":
                if opponents:
                    traced_ability = opponents[0].ability.name
                    print(f"{user.name} copiou a habilidade {traced_ability} com Trace!")
                    user.ability = Ability(traced_ability)

            elif self.name == "download":
                if opponents:
                    def_avg_def = sum([o.defense for o in opponents]) / len(opponents)
                    def_avg_spdef = sum([o.sp_defense for o in opponents]) / len(opponents)
                    if def_avg_def < def_avg_spdef:
                        user.attack += 10
                        print(f"Download aumentou o Ataque de {user.name}!")
                    else:
                        user.sp_attack += 10
                        print(f"Download aumentou o Ataque Especial de {user.name}!")

            elif self.name == "moxie":
                if hasattr(user, "moxie_kills"):
                    user.attack += 10 * user.moxie_kills
                    print(f"Moxie aumentou o Ataque de {user.name} para {user.attack} após derrotar oponentes!")

            elif self.name == "drizzle":
                user.weather = "rain"
                print(f"{user.name} invocou chuva com Drizzle!")

            elif self.name == "drought":
                user.weather = "sunny"
                print(f"{user.name} invocou sol intenso com Drought!")

            elif self.name == "snow warning":
                user.weather = "hail"
                print(f"{user.name} invocou neve com Snow Warning!")

            elif self.name == "clear body":
                user.prevent_stat_drop = True
                print(f"{user.name} está protegido contra redução de stats com Clear Body!")

            elif self.name == "white smoke":
                user.prevent_stat_drop = True
                print(f"{user.name} está protegido contra redução de stats com White Smoke!")

            elif self.name == "big pecks":
                user.prevent_defense_drop = True
                print(f"{user.name} não pode ter sua Defesa reduzida com Big Pecks!")

            elif self.name == "levitate":
                user.immune_to_ground = True
                print(f"{user.name} está flutuando com Levitate, tornando-se imune a ataques do tipo Terra!")

            elif self.name == "pressure":
                user.pressure_active = True
                print(f"{user.name} pressiona o adversário com Pressure, gastando mais PP!")

            elif self.name == "mold breaker":
                user.ignores_abilities = True
                print(f"{user.name} ignora habilidades defensivas com Mold Breaker!")

            elif self.name == "unnerve":
                for opponent in opponents:
                    opponent.cannot_use_berries = True
                    print(f"{opponent.name} não pode usar berries devido ao Unnerve de {user.name}!")

            elif self.name == "neutralizing gas":
                for opponent in opponents:
                    opponent.ability_disabled = True
                print(f"{user.name} neutralizou as habilidades de todos em campo com Neutralizing Gas!")

            elif self.name == "arena trap":
                for opponent in opponents:
                    opponent.trapped = True
                    print(f"{opponent.name} foi preso pelo Arena Trap de {user.name}!")
            
            elif self.name == "intrepid sword":
                user.attack += 10
                print(f"{user.name} aumentou seu Ataque com Intrepid Sword!")

            elif self.name == "dauntless shield":
                user.defense += 10
                print(f"{user.name} aumentou sua Defesa com Dauntless Shield!")

            elif self.name == "electric surge":
                user.terrain = "electric"
                print(f"{user.name} criou um terreno elétrico com Electric Surge!")

            elif self.name == "grassy surge":
                user.terrain = "grassy"
                print(f"{user.name} criou um terreno de grama com Grassy Surge!")

            elif self.name == "psychic surge":
                user.terrain = "psychic"
                print(f"{user.name} criou um terreno psíquico com Psychic Surge!")

            elif self.name == "misty surge":
                user.terrain = "misty"
                print(f"{user.name} criou um terreno nebuloso com Misty Surge!")

            elif self.name == "forewarn":
                if opponents:
                    most_powerful = max(opponents[0].moves, key=lambda m: m.power)
                    print(f"{user.name} previu {most_powerful.name} com Forewarn!")

            elif self.name == "frisk":
                for opponent in opponents:
                    if getattr(opponent, "held_item", None):
                        print(f"{user.name} detectou que {opponent.name} está segurando {opponent.held_item} com Frisk!")

            elif self.name == "illusion":
                if user.team:
                    last_ally = user.team[-1]
                    user.appearance = last_ally.name
                    print(f"{user.name} assumiu a aparência de {last_ally.name} com Illusion!")

            elif self.name == "imposter":
                if opponents:
                    target = opponents[0]
                    user.copy_stats_from(target)
                    user.copy_moves_from(target)
                    print(f"{user.name} se transformou em {target.name} com Imposter!")

            elif self.name == "anticipation":
                for opponent in opponents:
                    for move in opponent.moves:
                        if move.is_one_hit_knockout or move.effectiveness > 1.5:
                            print(f"{user.name} estremeceu com Anticipation ao prever {move.name}!")
                            break

            elif self.name == "stall":
                user.forced_to_move_last = True
                print(f"{user.name} sempre age por último com Stall.")

            elif self.name == "slow start":
                user.attack = int(user.attack * 0.5)
                user.speed = int(user.speed * 0.5)
                user.slow_start_turns = 0
                print(f"{user.name} entrou com Slow Start, reduzindo seu Ataque e Velocidade!")

            elif self.name == "battle armor":
                user.cannot_be_criticaled = True
                print(f"{user.name} está protegido contra golpes críticos com Battle Armor!")

            elif self.name == "shell armor":
                user.cannot_be_criticaled = True
                print(f"{user.name} está protegido contra golpes críticos com Shell Armor!")

            elif self.name == "oblivious":
                user.immune_to_attract_and_taunt = True
                print(f"{user.name} não pode ser atraído ou provocado devido a Oblivious!")

            elif self.name == "own tempo":
                user.immune_to_confusion = True
                print(f"{user.name} está imune à confusão com Own Tempo!")

            elif self.name == "inner focus":
                user.immune_to_flinch = True
                print(f"{user.name} está imune a flinches com Inner Focus!")

            elif self.name == "dazzling":
                user.blocks_priority = True
                print(f"{user.name} impede movimentos prioritários com Dazzling!")

            elif self.name == "defeatist":
                if user.hp / user.max_hp <= 0.5:
                    user.attack = int(user.attack * 0.5)
                    user.sp_attack = int(user.sp_attack * 0.5)
                    print(f"{user.name} entrou no modo Defeatist: Ataque e Ataque Especial reduzidos!")

            elif self.name == "defiant":
                user.defiant_active = True
                print(f"{user.name} se enfurece quando suas stats são reduzidas com Defiant!")

            elif self.name == "delta stream":
                user.weather = "delta"
                print(f"{user.name} invocou ventos misteriosos com Delta Stream!")

            elif self.name == "desolate land":
                user.weather = "harsh_sunlight"
                print(f"{user.name} invocou sol escaldante com Desolate Land!")

            elif self.name == "disguise":
                user.has_disguise = True
                print(f"{user.name} está protegido com Disguise até sofrer dano!")

            elif self.name == "early bird":
                user.early_bird = True
                print(f"{user.name} acorda mais rápido com Early Bird!")

            elif self.name == "fairy aura":
                user.fairy_moves_boost = 1.33
                print(f"{user.name} aumentou o poder de golpes do tipo Fada com Fairy Aura!")

            elif self.name == "air lock":
                user.negates_weather = True
                print(f"{user.name} ignora os efeitos do clima com Air Lock!")

            elif self.name == "cloud nine":
                user.negates_weather = True
                print(f"{user.name} ignora os efeitos do clima com Cloud Nine!")
            
            elif self.name == "contrary":
                user.reverse_stat_changes = True
                print(f"{user.name} inverte alterações de status com Contrary!")




        def apply_when_hit(self, user, attacker, move):
            """Aplica efeitos quando o usuário é atingido."""
            if self.name == "flame body":
                if move.category == "physical":
                    if random.random() < 0.3:
                        attacker.status = "burned"
                        print(f"{attacker.name} foi queimado pelo corpo flamejante de {user.name}!")

            elif self.name == "static":
                if move.category == "physical":
                    if random.random() < 0.3:
                        attacker.status = "paralyzed"
                        print(f"{attacker.name} foi paralisado ao tocar {user.name} com Static!")

            elif self.name == "poison point":
                if move.category == "physical":
                    if random.random() < 0.3:
                        attacker.status = "poisoned"
                        print(f"{attacker.name} foi envenenado pelo Poison Point de {user.name}!")

            elif self.name == "cute charm":
                if move.category == "physical":
                    if random.random() < 0.3:
                        attacker.status = "infatuated"
                        print(f"{attacker.name} se apaixonou por {user.name} devido ao Cute Charm!")

            elif self.name == "rough skin":
                if move.category == "physical":
                    damage = max(1, attacker.max_hp // 8)
                    attacker.hp -= damage
                    print(f"{attacker.name} sofreu {damage} de dano devido ao Rough Skin de {user.name}!")

            elif self.name == "iron barbs":
                if move.category == "physical":
                    damage = max(1, attacker.max_hp // 8)
                    attacker.hp -= damage
                    print(f"{attacker.name} sofreu {damage} de dano devido ao Iron Barbs de {user.name}!")

            elif self.name == "no guard":
                move.accuracy = 100  # Todos os golpes acertam
                print(f"{user.name} garante que {move.name} nunca erre com No Guard!")

            elif self.name in ["overgrow", "blaze", "torrent", "swarm"]:
                boost_type = {
                    "overgrow": "grass",
                    "blaze": "fire",
                    "torrent": "water",
                    "swarm": "bug"
                }[self.name]

                if move.move_type == boost_type and user.hp / user.max_hp <= 0.33:
                    move.power = int(move.power * 1.5)
                    print(f"{self.name.capitalize()} ativou! {move.name} ficou mais forte!")

            elif self.name == "gooey":
                if move.category == "physical":
                    attacker.speed = max(1, attacker.speed - 10)
                    print(f"{attacker.name} teve sua Velocidade reduzida pelo Gooey de {user.name}!")

            elif self.name == "aftermath":
                if user.hp <= 0 and move.category == "physical":
                    damage = max(1, attacker.max_hp // 4)
                    attacker.hp -= damage
                    print(f"{attacker.name} sofreu {damage} de dano por causar o nocaute em {user.name} com Aftermath!")

            elif self.name == "cursed body":
                if random.random() < 0.3:
                    move.disabled = True
                    print(f"{move.name} foi desativado pelo Cursed Body de {user.name}!")

            elif self.name == "effect spore":
                if move.category == "physical":
                    rand = random.random()
                    if rand < 0.1:
                        attacker.status = "paralyzed"
                        print(f"{attacker.name} foi paralisado pelo Effect Spore de {user.name}!")
                    elif rand < 0.2:
                        attacker.status = "poisoned"
                        print(f"{attacker.name} foi envenenado pelo Effect Spore de {user.name}!")
                    elif rand < 0.3:
                        attacker.status = "sleep"
                        print(f"{attacker.name} adormeceu com o Effect Spore de {user.name}!")

            elif self.name == "justified":
                if move.move_type == "dark":
                    user.attack += 10
                    print(f"{user.name} teve seu Ataque aumentado com Justified após ser atingido por um golpe do tipo Dark!")

            elif self.name == "disguise":
                if user.has_disguise:
                    print(f"{user.name} evitou o dano com Disguise!")
                    user.has_disguise = False
                    move.damage_cancelled = True

            elif self.name == "cotton down":
                if move.category == "physical":
                    attacker.speed = max(1, attacker.speed - 10)
                    print(f"{attacker.name} teve a velocidade reduzida por Cotton Down de {user.name}!")
            
            elif self.name == "anger point":
                if move.is_critical_hit:
                    user.attack_stage = 6  # você pode usar: user.update_stat_stage("attack", 6)
                    print(f"{user.name} ficou furioso com Anger Point! Ataque ao máximo!")





        def end_of_turn_effects(self, user):
            """Aplica efeitos no final do turno."""
            if self.name == "poison heal":
                if user.status == "poisoned":
                    heal_amount = max(1, user.max_hp // 8)
                    user.hp = min(user.max_hp, user.hp + heal_amount)
                    print(f"{user.name} curou {heal_amount} HP com Poison Heal!")

            elif self.name == "speed boost":
                user.speed += 10
                print(f"Speed Boost aumenta a velocidade de {user.name}!")

            elif self.name == "solar power":
                if user.weather == "sunny":
                    damage = max(1, user.max_hp // 8)
                    user.hp -= damage
                    print(f"{user.name} perdeu {damage} de HP devido ao Solar Power!")

            elif self.name == "ice body":
                if user.weather == "hail":
                    heal_amount = max(1, user.max_hp // 16)
                    user.hp = min(user.max_hp, user.hp + heal_amount)
                    print(f"{user.name} recuperou {heal_amount} HP com Ice Body na neve!")

            elif self.name == "rain dish":
                if user.weather == "rain":
                    heal_amount = max(1, user.max_hp // 16)
                    user.hp = min(user.max_hp, user.hp + heal_amount)
                    print(f"{user.name} recuperou {heal_amount} HP com Rain Dish na chuva!")

            elif self.name == "magic guard":
                user.immune_to_indirect_damage = True
                print(f"{user.name} não sofre dano indireto devido a Magic Guard!")

            elif self.name == "harvest":
                if user.last_used_berry and random.random() < 0.5:
                    user.has_berry = True
                    print(f"{user.name} recuperou sua berry com Harvest!")

            elif self.name == "moody":
                stat_choices = ["attack", "defense", "sp_attack", "sp_defense", "speed"]
                up = random.choice(stat_choices)
                down = random.choice([s for s in stat_choices if s != up])
                user.update_stat_stage(up, 2)
                user.update_stat_stage(down, -1)
                print(f"Moody aumentou {up} e reduziu {down} de {user.name}!")

            elif self.name == "shed skin":
                if user.status and random.random() < 0.33:
                    print(f"{user.name} curou seu status com Shed Skin!")
                    user.status = None

            elif self.name == "natural cure":
                user.cure_on_switch = True
                print(f"{user.name} será curado de status ao sair do campo com Natural Cure!")

            elif self.name == "regenerator":
                if user.was_switched_out:
                    recovered = max(1, user.max_hp // 3)
                    user.hp = min(user.max_hp, user.hp + recovered)
                    print(f"{user.name} regenerou {recovered} HP com Regenerator!")

            elif self.name == "slow start":
                user.slow_start_turns += 1
                if user.slow_start_turns >= 5:
                    user.attack = user.base_attack
                    user.speed = user.base_speed
                    print(f"Slow Start de {user.name} terminou! Ataque e Velocidade restaurados.")

            elif self.name == "bad dreams":
                for opponent in user.opponents:
                    if opponent.status == "sleep":
                        damage = max(1, opponent.max_hp // 8)
                        opponent.hp -= damage
                        print(f"{opponent.name} teve um pesadelo com Bad Dreams e perdeu {damage} de HP!")

            elif self.name == "healer":
                if user.team:
                    for ally in user.team:
                        if ally != user and ally.status and random.random() < 0.3:
                            print(f"{ally.name} foi curado de {ally.status} pelo Healer de {user.name}!")
                            ally.status = None
                            break



        def apply_attack_modifiers(self, user, move):
            """Modifica ataques dependendo da habilidade."""
            if self.name == "tinted lens":
                if move.effectiveness < 1.0:
                    print(f"Tinted Lens aumenta o dano de {move.name}!")
                    move.power *= 2

            elif self.name == "technician":
                if move.power <= 60:
                    print(f"Technician aumenta o poder de {move.name}!")
                    move.power = int(move.power * 1.5)

            elif self.name == "sheer force":
                if move.has_secondary_effect:
                    print(f"Sheer Force aumenta o poder de {move.name}, mas remove efeitos secundários!")
                    move.power = int(move.power * 1.3)
                    move.has_secondary_effect = False

            elif self.name == "solar power":
                if user.weather == "sunny":
                    move.power = int(move.power * 1.5)
                    print(f"Solar Power aumenta o poder de {move.name} em clima ensolarado!")

            elif self.name == "guts":
                if user.status in ["burned", "paralyzed", "poisoned"]:
                    move.power = int(move.power * 1.5)
                    print(f"Guts aumenta o poder de ataque de {user.name} devido ao status!")

            elif self.name == "reckless":
                if move.recoil:
                    move.power = int(move.power * 1.2)
                    print(f"Reckless aumenta o poder de {move.name}, que causa recuo!")

            elif self.name == "rivalry":
                if user.gender and move.target_gender and user.gender == move.target_gender:
                    move.power = int(move.power * 1.25)
                    print(f"Rivalry aumenta o poder de {move.name} devido ao gênero igual!")
                elif user.gender and move.target_gender and user.gender != move.target_gender:
                    move.power = int(move.power * 0.75)
                    print(f"Rivalry reduz o poder de {move.name} devido ao gênero diferente!")

            elif self.name == "iron fist":
                if move.is_punch_move:
                    move.power = int(move.power * 1.2)
                    print(f"Iron Fist aumentou o poder de {move.name}!")

            elif self.name == "sniper":
                if move.is_critical_hit:
                    move.power = int(move.power * 1.5)
                    print(f"Sniper aumentou o dano de crítico de {move.name}!")

            elif self.name == "analytic":
                if user.moved_last:
                    move.power = int(move.power * 1.3)
                    print(f"Analytic aumentou o poder de {move.name} por agir por último!")

            elif self.name == "hustle":
                if move.category == "physical":
                    move.power = int(move.power * 1.5)
                    move.accuracy = int(move.accuracy * 0.8)
                    print(f"Hustle aumentou o poder, mas reduziu a precisão de {move.name}!")

            elif self.name == "normalize":
                move.move_type = "normal"
                print(f"{user.name} transforma {move.name} em tipo Normal com Normalize!")

            elif self.name == "pixilate":
                if move.move_type == "normal":
                    move.move_type = "fairy"
                    move.power = int(move.power * 1.2)
                    print(f"{move.name} virou Fada com Pixilate!")

            elif self.name == "aerilate":
                if move.move_type == "normal":
                    move.move_type = "flying"
                    move.power = int(move.power * 1.2)
                    print(f"{move.name} virou Voador com Aerilate!")

            elif self.name == "refrigerate":
                if move.move_type == "normal":
                    move.move_type = "ice"
                    move.power = int(move.power * 1.2)
                    print(f"{move.name} virou Gelo com Refrigerate!")

            elif self.name == "galvanize":
                if move.move_type == "normal":
                    move.move_type = "electric"
                    move.power = int(move.power * 1.2)
                    print(f"{move.name} virou Elétrico com Galvanize!")

            elif self.name == "liquid voice":
                if move.is_sound_move:
                    move.move_type = "water"
                    print(f"{move.name} virou Água com Liquid Voice!")
            
            elif self.name == "adaptability":
                if move.move_type == user.primary_type or move.move_type == user.secondary_type:
                    move.power = int(move.power * 1.33)  # STAB mais forte
                    print(f"{user.name} aumentou o STAB de {move.name} com Adaptability!")

            elif self.name == "compound eyes":
                move.accuracy = int(move.accuracy * 1.3)
                print(f"{user.name} aumentou a precisão de {move.name} com Compound Eyes!")

            elif self.name == "corrosion":
                move.ignore_poison_immunity = True
                print(f"{user.name} pode envenenar qualquer tipo com Corrosion!")




        def on_damage_received(self, user, move):
            """Modifica o comportamento ao receber um golpe."""
            if self.name == "volt absorb" and move.move_type == "electric":
                heal = max(1, user.max_hp // 4)
                user.hp = min(user.max_hp, user.hp + heal)
                print(f"{user.name} absorveu o ataque elétrico com Volt Absorb e recuperou {heal} de HP!")
                return True

            elif self.name == "water absorb" and move.move_type == "water":
                heal = max(1, user.max_hp // 4)
                user.hp = min(user.max_hp, user.hp + heal)
                print(f"{user.name} absorveu o ataque de água com Water Absorb e recuperou {heal} de HP!")
                return True

            elif self.name == "flash fire" and move.move_type == "fire":
                user.flash_fire_active = True
                print(f"{user.name} absorveu o ataque de fogo com Flash Fire! Seus ataques de fogo ficaram mais fortes.")
                return True

            elif self.name == "lightning rod" and move.move_type == "electric":
                user.sp_attack += 10
                print(f"{user.name} atraiu o ataque elétrico com Lightning Rod! Seu Ataque Especial aumentou.")
                return True

            elif self.name == "storm drain" and move.move_type == "water":
                user.sp_attack += 10
                print(f"{user.name} atraiu o ataque de água com Storm Drain! Seu Ataque Especial aumentou.")
                return True

            elif self.name == "sap sipper" and move.move_type == "grass":
                user.attack += 10
                print(f"{user.name} se fortaleceu com Sap Sipper ao absorver o ataque de grama! Ataque aumentado.")
                return True

            elif self.name == "soundproof" and getattr(move, "is_sound_move", False):
                print(f"{user.name} é imune a ataques sonoros por causa de Soundproof!")
                return True

            elif self.name == "dry skin":
                if move.move_type == "water":
                    heal = max(1, user.max_hp // 4)
                    user.hp = min(user.max_hp, user.hp + heal)
                    print(f"{user.name} se curou com Dry Skin ao ser atingido por ataque de água! +{heal} HP")
                    return True
                elif move.move_type == "fire":
                    damage = max(1, user.max_hp // 8)
                    user.hp -= damage
                    print(f"{user.name} sofreu dano extra com Dry Skin ao ser atingido por ataque de fogo! -{damage} HP")

            elif self.name in ["filter", "solid rock"]:
                if move.effectiveness > 1.0:
                    reduction = 0.75
                    move.power = int(move.power * reduction)
                    print(f"{user.name} reduziu o dano supereficaz com {self.name.title()}!")

            elif self.name == "sharpness":
                if move.is_slicing_move:
                    move.power = int(move.power * 1.5)
                    print(f"{user.name} aumentou o poder de {move.name} com Sharpness!")

            elif self.name == "fairy aura" and move.move_type == "fairy":
                move.power = int(move.power * 1.33)
                print(f"Fairy Aura aumentou o poder de {move.name}!")

            elif self.name == "defiant" and move.caused_stat_drop:
                user.attack += 20
                print(f"Defiant ativado! O Ataque de {user.name} aumentou!")

            elif self.name == "competitive":
                if move.caused_stat_drop:
                    user.sp_attack += 20
                    print(f"{user.name} teve seu Ataque Especial aumentado com Competitive!")
            
            elif self.name == "color change":
                user.type_override = move.move_type
                print(f"{user.name} mudou seu tipo para {move.move_type} com Color Change!")



            return False
