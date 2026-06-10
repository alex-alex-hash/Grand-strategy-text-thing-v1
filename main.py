import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import json
import random
from world.planet import Planet
from world.province import Province
from saves.savegame import save_game, load_game
from races.race_creator import create_race
from races.race_template import Race
from gods.deity import Deity
from gods.divine_powers import bless_province, curse_province
from races.race_ai import race_turn
from mortal.nation import Nation
from mortal.diplomacy import Diplomacy
from events.event_loader import get_available_events, load_event_pool
from gods.god_diplomacy import propose_pact, declare_war, offer_truce
from world.laws import propose_law, LAWS
from gods.god_ai import ai_god_tick
from races.random_race import generate_random_race
from gods.afterlife import AFTERLIFE_ROOMS
from gods.miracles import MIRACLES
from mortal.schisms import create_schism
from gods.religion import DOCTRINES, HOLY_ORDERS

# === CONSTANTS ===
WORLD_WIDTH = 20
WORLD_HEIGHT = 10
AI_RACE_COUNT = 2

# === COLOUR CODES ===
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
WHITE = "\033[97m"
BOLD = "\033[1m"
RESET = "\033[0m"

DOMAIN_FOCUS = {
    "war": "military",
    "harvest": "economic",
    "bugs": "mystical",
    "knowledge": "cultural",
    "forge": "military",
    "oceans": "economic",
    "death": "mystical",
    "beasts": "military"
}

def clear_screen():
    print("\033c", end="")

def draw_status_bar(player_race, player_god, turn, year, planet):
    bar = f"{BOLD}Chronicles of Ur – Pantheon{RESET} | "
    bar += f"Week {turn}, Year {year} | "
    bar += f"{CYAN}{player_race.name}{RESET}: Pop {player_race.population} | "
    bar += f"{YELLOW}{player_god.name} of {player_god.domain}{RESET}: Faith {player_god.faith} | "
    bar += f"Era: {planet.age_name}"
    print(bar)
    print("-" * 60)

def print_help():
    print(f"{BOLD}Command Categories:{RESET}")
    print(f"  {CYAN}[Game Flow]{RESET}  next, quit, tutorial")
    print(f"  {CYAN}[Information]{RESET} status, race, faith, nations, map, log, victory, diplomacy, afterlife, council, pantheon")
    print(f"  {CYAN}[Divine]{RESET}      bless <x>,<y>, curse <x>,<y>, event, propose <law>, build <room>, miracle, schism <nation>, doctrine, order")
    print(f"  {CYAN}[God Diplomacy]{RESET} pact <god>, declare <god>, truce <god>, raid <god>")
    print(f"  {CYAN}[Diplomacy]{RESET}  peace <n1> <n2>")
    print(f"Type {GREEN}help <command>{RESET} for detailed info.")

def print_detailed_help(command):
    details = {
        "next": "Advance one week.",
        "quit": "Save and exit.",
        "tutorial": "Show a quick introduction.",
        "status": "Planet, race, god overview.",
        "race": "All races and tech details.",
        "faith": "Faith, believers, afterlife, religion.",
        "nations": "List all nations with stability.",
        "map": "Show nation map.",
        "log": "Recent events.",
        "victory": "Victory progress.",
        "diplomacy": "Nation relations.",
        "afterlife": "Afterlife rooms and bonuses.",
        "council": "Active world laws.",
        "pantheon": "God relations and pacts.",
        "build": "Build afterlife room.",
        "bless": "Bless a province.",
        "curse": "Curse a province.",
        "event": "Respond to pending event.",
        "propose": "Propose a world law.",
        "peace": "Force peace between nations.",
        "miracle": "Perform your domain's miracle.",
        "pact": "Propose a defensive pact with another god.",
        "declare": "Declare war on another god (costs 50 Faith).",
        "truce": "Offer truce to a god you're at war with (costs 40 Faith).",
        "raid": "Raid another god's afterlife to steal souls.",
        "schism": "Incite a schism in a target nation (costs 40 Faith).",
        "doctrine": "View or adopt a religious doctrine (max 2).",
        "order": "View or found a holy order."
    }
    if command in details:
        print(f"{GREEN}{command}:{RESET} {details[command]}")
    else:
        print(f"No detailed help for '{command}'. Type {GREEN}help{RESET} to see all commands.")

def tutorial():
    print(f"{BOLD}=== TUTORIAL ==={RESET}")
    print("You are a god, guiding your race from the Neolithic to glory.")
    print("Commands: 'next' advances time, 'status' shows info, 'bless x,y' helps a province.")
    print("Nations will form and fight on their own. Your job is to influence them.")
    print("Spend Faith to bless, curse, perform miracles, or build your afterlife.")
    print("Check 'help' for all commands, and 'help <command>' for specifics.\n")

def generate_world():
    planet = Planet()
    provinces = []
    for y in range(WORLD_HEIGHT):
        for x in range(WORLD_WIDTH):
            provinces.append(Province(x, y))
    return planet, provinces

def state_to_dict(planet, provinces, all_races, all_gods, nations, pending_chains):
    return {
        "planet": planet.__dict__,
        "provinces": [p.to_dict() for p in provinces],
        "races": [r.to_dict() for r in all_races],
        "gods": [g.to_dict() for g in all_gods],
        "nations": [n.to_dict() for n in nations],
        "pending_chains": pending_chains
    }

def state_from_dict(data):
    planet = Planet()
    planet.__dict__.update(data["planet"])
    provinces = [Province.from_dict(pd) for pd in data["provinces"]]
    races = [Race.from_dict(rd) for rd in data.get("races", [])]
    gods = [Deity.from_dict(gd) for gd in data.get("gods", [])]
    nations = [Nation.from_dict(nd) for nd in data.get("nations", [])]
    pending_chains = data.get("pending_chains", [])
    return planet, provinces, races, gods, nations, pending_chains

def find_province(provinces, x, y):
    for p in provinces:
        if p.x == x and p.y == y:
            return p
    return None

def place_initial_race(race, provinces):
    empty = [p for p in provinces if p.owner_race_id is None]
    if not empty:
        return
    home = random.choice(empty)
    home.owner_race_id = race.name
    home.population = race.population
    print(f"{race.name} begins in province ({home.x},{home.y}), terrain: {home.terrain}")

def display_map(provinces, nations, player_race):
    grid = {}
    for p in provinces:
        grid[(p.x, p.y)] = p
    
    codes = {}
    for i, n in enumerate(nations):
        name = n.name.replace(" ", "")
        if len(name) >= 2:
            code = name[:2].upper()
        else:
            code = name[0].upper() + "?"
        codes[n.name] = code
    
    print("Nation Map:")
    for y in range(WORLD_HEIGHT):
        row = ""
        for x in range(WORLD_WIDTH):
            p = grid.get((x, y))
            if p and p.owner_race_id:
                owner = None
                for n in nations:
                    if (p.x, p.y) in n.provinces:
                        owner = n
                        break
                if owner:
                    code = codes.get(owner.name, "??")
                    if owner.race_name == player_race.name:
                        row += f"{GREEN}{code}{RESET} "
                    else:
                        row += f"{code} "
                else:
                    row += ". "
            else:
                row += ". "
        print(row)
    print("Legend:")
    for n in nations:
        code = codes.get(n.name, "??")
        color = GREEN if n.race_name == player_race.name else ""
        print(f"  {color}{code}{RESET} - {n.name} ({n.race_name})")
    print()

def handle_event(event, province, player_god, player_race, nations, turn, event_log, pending_chains):
    print(f"\n{YELLOW}--- EVENT ---{RESET}")
    print(event["text"])
    print("Options:")
    for i, opt in enumerate(event["options"]):
        print(f"  {i+1}. {opt['text']}")
    choice = input(f"{BOLD}Choose (1‑X):{RESET} ").strip()
    try:
        idx = int(choice) - 1
        if 0 <= idx < len(event["options"]):
            effect = event["options"][idx]["effect"]
            apply_effect(effect, player_god, province, player_race, nations)
            event_log.append(f"Event: {event['text']}")
            chain = event.get("chain")
            if chain:
                condition = chain.get("condition")
                if condition == "ignored" and idx == 1:
                    pass
                elif condition is None:
                    pass
                else:
                    return
                pending_chains.append({
                    "event_id": chain["event_id"],
                    "turn_to_fire": turn + chain["delay_turns"],
                    "province": (province.x, province.y)
                })
        else:
            print("Invalid choice, event ignored.")
    except:
        print("Invalid input, event ignored.")

def apply_effect(effect, player_god, province, race, nations):
    if "faith" in effect:
        player_god.faith += effect["faith"]
        print(f"{GREEN}Faith changed by {effect['faith']} (now {player_god.faith}).{RESET}")
    if "population_change" in effect:
        province.population = max(0, province.population + effect["population_change"])
        print(f"Population in ({province.x},{province.y}) changed by {effect['population_change']}.")
    if "tech_boost" in effect:
        print(f"{CYAN}Divine inspiration may speed up technology.{RESET}")
    if "military_boost" in effect:
        for n in nations:
            if n.race_name == race.name:
                n.military_power += int(n.military_power * effect["military_boost"])
        print(f"{GREEN}Military strength boosted.{RESET}")
    if "war_escalation" in effect:
        race_nations = [n for n in nations if n.race_name == race.name]
        other_nations = [n for n in nations if n.race_name != race.name]
        if race_nations and other_nations:
            attacker = random.choice(race_nations)
            defender = random.choice(other_nations)
            Diplomacy.declare_war(attacker, defender)

def diplomatic_tick(nations):
    for n in nations:
        for other_name, rel in list(n.relations.items()):
            if rel > 0:
                n.relations[other_name] -= 1
            elif rel < 0:
                n.relations[other_name] += 1
            if n.relations.get(other_name, 0) == 0:
                del n.relations[other_name]

def check_victory(player_god, player_race, all_races, provinces, nations, planet):
    victories = []
    total_pop = sum(p.population for p in provinces)
    if total_pop == 0:
        return victories
    if player_god.believers / total_pop > 0.66:
        victories.append(f"{GREEN}DOMINION VICTORY! {player_god.name} controls the hearts of all mortals.{RESET}")
    if player_god.faith >= 1000:
        victories.append(f"{YELLOW}ASCENSION VICTORY! {player_god.name} has amassed enough faith to transcend.{RESET}")
    if player_race.tech_level == "Medieval":
        others_medieval = any(r.tech_level == "Medieval" for r in all_races if r != player_race)
        if not others_medieval:
            victories.append(f"{GREEN}TECHNOLOGICAL VICTORY! {player_race.name} is the first to reach the Medieval era.{RESET}")
    other_races_exist = any(r.population > 0 for r in all_races if r != player_race)
    if not other_races_exist:
        victories.append(f"{RED}EXTINCTION VICTORY! Only {player_race.name} remains.{RESET}")
    if "Mandate of Heaven" in planet.active_laws:
        victories.append(f"{YELLOW}CELESTIAL RULE! {player_god.name} reigns supreme over the pantheon.{RESET}")
    return victories

def get_law_bonuses(planet):
    bonuses = {"growth": 0.0, "combat": 0.0, "tech_rate": 0.0}
    for law_name in planet.active_laws:
        if law_name in LAWS:
            for k, v in LAWS[law_name]["effect"].items():
                if k in bonuses:
                    bonuses[k] = bonuses.get(k, 0.0) + v
    return bonuses

def show_victory_progress(player_god, player_race, all_races, provinces, nations, planet):
    total_pop = sum(p.population for p in provinces)
    print(f"{BOLD}Victory Progress:{RESET}")
    ratio = player_god.believers / total_pop if total_pop > 0 else 0
    print(f"  Dominion: {ratio*100:.1f}% believers (need >66%)")
    print(f"  Ascension: {player_god.faith} / 1000 Faith")
    print(f"  Tech: Your era is {player_race.tech_level} (need Medieval)")
    other_races = [r for r in all_races if r != player_race and r.population > 0]
    print(f"  Extinction: {len(other_races)} rival races still alive")
    if "Mandate of Heaven" in planet.active_laws:
        print(f"  Celestial Rule: ACTIVE")
    else:
        print(f"  Celestial Rule: Law not yet passed")

def main():
    clear_screen()
    print(f"{BOLD}Chronicles of Ur – Pantheon{RESET}")
    print("Type 'help' for commands, 'quit' to save and exit.\n")

    choice = input("Load game? (l) or New game? (n): ").strip().lower()
    all_races = []
    all_gods = []
    nations = []
    planet = None
    provinces = []
    pending_chains = []

    if choice == "l":
        data = load_game()
        if data:
            planet, provinces, all_races, all_gods, nations, pending_chains = state_from_dict(data)
            if not all_races or not all_gods:
                print("Save file incomplete, starting fresh.")
                planet, provinces = generate_world()
        else:
            print("No save file found, starting new game.")
            planet, provinces = generate_world()
    else:
        planet, provinces = generate_world()

    if not all_races:
        player_race = create_race()
        all_races.append(player_race)
        place_initial_race(player_race, provinces)

        for _ in range(AI_RACE_COUNT):
            ai_race = generate_random_race()
            all_races.append(ai_race)
            place_initial_race(ai_race, provinces)
            print(f"An opposing race awakens: {ai_race.name} ({ai_race.biology})")
    else:
        player_race = all_races[0]

    if not all_gods:
        print("\n=== CREATE YOUR DEITY ===")
        god_name = input("God name: ").strip()
        domain = input("Domain (e.g., War, Harvest, etc.): ").strip()
        player_god = Deity(god_name, domain)
        all_gods.append(player_god)

        player_race.focus_branch = DOMAIN_FOCUS.get(domain.lower(), "military")

        ai_domains = ["War", "Harvest", "Bugs", "Knowledge", "Forge", "Oceans", "Death", "Beasts"]
        for i, ai_race in enumerate(all_races[1:]):
            domain = random.choice(ai_domains)
            ai_god = Deity(f"{ai_race.name}'s God", domain)
            all_gods.append(ai_god)
            print(f"{RED}Enemy god: {ai_god.name} of {domain}{RESET}")
    else:
        player_god = all_gods[0]

    if choice != "l":
        tut = input("Do you want a quick tutorial? (y/n): ").strip().lower()
        if tut == "y":
            tutorial()

    turn = planet.turn
    pending_event = None
    event_log = []

    while True:
        clear_screen()
        draw_status_bar(player_race, player_god, turn, planet.year, planet)
        cmd = input(f"{BOLD}Turn {turn} >{RESET} ").strip().lower()

        if cmd == "quit":
            print("Saving...")
            save_game(state_to_dict(planet, provinces, all_races, all_gods, nations, pending_chains))
            break

        elif cmd == "help":
            parts = cmd.split()
            if len(parts) == 1:
                print_help()
            else:
                print_detailed_help(parts[1])

        elif cmd == "tutorial":
            tutorial()

        elif cmd == "status":
            print(f"Planet: {planet.name} | Age: {planet.age} | Atmosphere: {planet.atmosphere}")
            print(f"Year: {planet.year} | Era: {planet.age_name}")
            print(f"Provinces: {len(provinces)}")
            print(f"Your race: {player_race.name} (Pop: {player_race.population})")
            print(f"Your god: {player_god.name} of {player_god.domain}")
            print(f"Nations: {len(nations)}")
            print(f"Active laws: {', '.join(planet.active_laws) if planet.active_laws else 'None'}")

        elif cmd == "next":
            planet.tick()
            turn = planet.turn

            player_god.believers = player_race.population
            income = player_god.faith_income()
            player_god.add_faith(income)
            event_log.append(f"Week {turn}: Faith +{income}")

            for god in all_gods:
                if god.miracle_cooldown > 0:
                    god.miracle_cooldown -= 1

            for i, god in enumerate(all_gods):
                race = all_races[i]
                god.tick_afterlife(race, nations, provinces)

            for p in provinces:
                expired = [k for k, v in p.modifiers.items() if isinstance(v, dict) and v.get("until", 0) <= turn]
                for k in expired:
                    del p.modifiers[k]

            law_bonuses = get_law_bonuses(planet)

            for race in all_races:
                race_turn(race, nations, provinces, turn, all_races, all_gods,
                          global_growth_bonus=law_bonuses["growth"],
                          global_combat_bonus=law_bonuses["combat"],
                          global_tech_bonus=law_bonuses["tech_rate"])

            diplomatic_tick(nations)

            planet.age_name = player_race.tech_level

            if turn % 12 == 0:
                for i, god in enumerate(all_gods):
                    if i > 0:
                        ai_race = all_races[i]
                        result = ai_god_tick(god, ai_race, provinces, all_gods, all_races, nations, turn,
                                             player_god=player_god, player_race=player_race,
                                             player_nations=[n for n in nations if n.race_name == player_race.name])
                        if result:
                            law_dict, exact_name = result
                            if exact_name not in planet.active_laws:
                                planet.active_laws.append(exact_name)

            for chain in list(pending_chains):
                if chain["turn_to_fire"] <= turn:
                    pool = load_event_pool()
                    event = next((e for e in pool if e["id"] == chain["event_id"]), None)
                    if event:
                        prov = find_province(provinces, chain["province"][0], chain["province"][1])
                        if prov:
                            print(f"{YELLOW}A foreshadowed event occurs...{RESET}")
                            handle_event(event, prov, player_god, player_race, nations, turn, event_log, pending_chains)
                    pending_chains.remove(chain)

            available = get_available_events(provinces, player_race, nations, all_races, planet, player_god)
            if available:
                event, prov = random.choice(available)
                pending_event = (event, prov)
                print(f"{YELLOW}An event is available! Type 'event' to see it.{RESET}")
                event_log.append("Event available")
            else:
                pending_event = None

            victories = check_victory(player_god, player_race, all_races, provinces, nations, planet)
            for v in victories:
                print(v)
                event_log.append("VICTORY!")

            print(f"Advanced to week {turn}. Faith income: +{income} (total: {player_god.faith})")
            input("Press Enter to continue...")

        elif cmd == "race":
            for i, race in enumerate(all_races):
                label = "Your Race" if i == 0 else f"AI Race {i}"
                print(f"{label}: {race.name} ({race.biology}) Pop: {race.population}, Tech: {race.tech_level}")
                print(f"  Techs: {race.tech_branches} (Focus: {race.focus_branch})")
                print(f"  Bonuses: {race.tech_bonuses if race.tech_bonuses else 'None'}")

        elif cmd == "faith":
            cooldown = f" | Miracle cooldown: {player_god.miracle_cooldown} weeks" if player_god.miracle_cooldown > 0 else " | Miracle ready!"
            print(f"God: {player_god.name} of {player_god.domain}")
            print(f"Faith: {player_god.faith} | Believers: {player_god.believers}{cooldown}")
            print(f"Souls: {player_god.souls} | Afterlife rooms: {player_god.afterlife_rooms}")
            print(f"Doctrines: {', '.join(player_god.religion.doctrines) if player_god.religion.doctrines else 'None'}")
            if player_god.religion.holy_orders:
                print("Holy Orders:")
                for o, nation in player_god.religion.holy_orders.items():
                    print(f"  {o} hosted by {nation}")

        elif cmd == "afterlife":
            print(f"{BOLD}Afterlife of {player_god.name}{RESET}")
            print(f"Souls: {player_god.souls}")
            print("Rooms built:")
            if not player_god.afterlife_rooms:
                print("  None")
            else:
                for room, count in player_god.afterlife_rooms.items():
                    info = AFTERLIFE_ROOMS.get(room, {})
                    print(f"  {room} x{count} – {info.get('desc','')}")
            from gods.afterlife import get_divine_bonuses
            bonuses = get_divine_bonuses(player_god)
            print("Total bonuses:", bonuses)

        elif cmd == "council":
            print(f"{BOLD}World Council{RESET}")
            if not planet.active_laws:
                print("No active laws.")
            else:
                for law_name in planet.active_laws:
                    info = LAWS.get(law_name, {})
                    print(f"  {law_name} – {info.get('desc','')} (effect: {info.get('effect','')})")

        elif cmd == "pantheon":
            print(f"{BOLD}Pantheon Relations{RESET}")
            for god in all_gods:
                print(f"\n{god.name} (Domain: {god.domain})")
                if god.relations:
                    for other, rel in god.relations.items():
                        status = "War" if rel <= -50 else ("Pact" if rel >= 80 else f"{rel}")
                        print(f"  {other}: {status}")
                else:
                    print("  No relations yet.")

        elif cmd.startswith("build "):
            room_name = cmd[6:].strip()
            matched_room = None
            for key in AFTERLIFE_ROOMS:
                if key.lower() == room_name.lower():
                    matched_room = key
                    break
            if not matched_room:
                print("Unknown room. Available rooms:")
                for r, info in AFTERLIFE_ROOMS.items():
                    print(f"  {r} ({info['cost']} Faith) – {info['desc']}")
            else:
                cost = AFTERLIFE_ROOMS[matched_room]["cost"]
                if player_god.spend_faith(cost):
                    player_god.afterlife_rooms[matched_room] = player_god.afterlife_rooms.get(matched_room, 0) + 1
                    print(f"{GREEN}Constructed {matched_room}!{RESET}")
                else:
                    print(f"Not enough Faith. {matched_room} costs {cost} Faith.")

        elif cmd.startswith("bless "):
            try:
                coords = cmd.split()[1].split(",")
                x, y = int(coords[0]), int(coords[1])
                province = find_province(provinces, x, y)
                if province:
                    bless_province(player_god, province, turn)
                else:
                    print("Province not found.")
            except:
                print("Usage: bless <x>,<y>   example: bless 3,5")

        elif cmd.startswith("curse "):
            try:
                coords = cmd.split()[1].split(",")
                x, y = int(coords[0]), int(coords[1])
                province = find_province(provinces, x, y)
                if province:
                    curse_province(player_god, province, turn)
                else:
                    print("Province not found.")
            except:
                print("Usage: curse <x>,<y>   example: curse 10,2")

        elif cmd == "miracle":
            if player_god.can_use_miracle():
                msg, success = player_god.use_miracle(player_race, all_races, provinces, nations, turn)
                print(msg)
            else:
                if player_god.miracle_cooldown > 0:
                    print(f"Miracle on cooldown for {player_god.miracle_cooldown} more weeks.")
                else:
                    miracle = MIRACLES.get(player_god.domain)
                    if miracle and player_god.faith < miracle["cost"]:
                        print(f"Not enough Faith. {miracle['name']} costs {miracle['cost']} Faith.")
                    else:
                        print("Miracle not available.")

        elif cmd.startswith("pact "):
            target_name = cmd[5:].strip()
            target = next((g for g in all_gods if g.name.lower() == target_name.lower()), None)
            if not target:
                print("God not found. Available gods:")
                for g in all_gods:
                    print(f"  {g.name}")
            else:
                propose_pact(player_god, target, all_gods)

        elif cmd.startswith("declare "):
            target_name = cmd[8:].strip()
            target = next((g for g in all_gods if g.name.lower() == target_name.lower()), None)
            if not target:
                print("God not found. Available gods:")
                for g in all_gods:
                    print(f"  {g.name}")
            else:
                declare_war(player_god, target, all_gods)

        elif cmd.startswith("truce "):
            target_name = cmd[6:].strip()
            target = next((g for g in all_gods if g.name.lower() == target_name.lower()), None)
            if not target:
                print("God not found. Available gods:")
                for g in all_gods:
                    print(f"  {g.name}")
            else:
                offer_truce(player_god, target, all_gods)

        elif cmd.startswith("raid "):
            target_name = cmd[5:].strip()
            target = next((g for g in all_gods if g.name.lower() == target_name.lower()), None)
            if not target:
                print("God not found. Available gods:")
                for g in all_gods:
                    print(f"  {g.name}")
            else:
                target_index = all_gods.index(target)
                defender_race = all_races[target_index] if target_index < len(all_races) else None
                if defender_race is None:
                    print("Cannot find target god's race.")
                else:
                    msg, success = player_god.raid_afterlife(target, player_race, defender_race, nations)
                    print(msg)

        elif cmd.startswith("schism "):
            target_name = cmd[7:].strip()
            target = next((n for n in nations if n.name.lower() == target_name.lower()), None)
            if not target:
                print("Nation not found. Use 'nations' to see list.")
            else:
                cost = 40
                if not player_god.spend_faith(cost):
                    print(f"Not enough Faith. Inciting a schism costs {cost} Faith.")
                else:
                    new_nation = create_schism(target, provinces, nations, all_gods, all_races)
                    if new_nation:
                        print(f"You have incited a schism! {new_nation.name} rises against {target.name}.")
                    else:
                        print("Failed to incite schism (no suitable province).")

        elif cmd == "doctrine":
            print(f"{BOLD}Available Doctrines:{RESET}")
            for d, info in DOCTRINES.items():
                chosen = " (active)" if d in player_god.religion.doctrines else ""
                print(f"  {d}{chosen}: {info['desc']}")
            print("Choose a doctrine with 'doctrine <name>' (max 2).")

        elif cmd.startswith("doctrine "):
            name = cmd[9:].strip()
            match = None
            for key in DOCTRINES:
                if key.lower() == name.lower():
                    match = key
                    break
            if not match:
                print("Doctrine not found. Use 'doctrine' to see list.")
            elif player_god.religion.choose_doctrine(match):
                print(f"{GREEN}Adopted doctrine: {match}!{RESET}")
            else:
                print("Cannot adopt that doctrine (already have 2 or already adopted).")

        elif cmd == "order":
            print(f"{BOLD}Available Holy Orders:{RESET}")
            for o, info in HOLY_ORDERS.items():
                founded = " (founded)" if o in player_god.religion.founded_orders else ""
                print(f"  {o}{founded} (cost {info['cost']} Faith): {info['desc']}")
            print("Found an order with 'order <name>' (will be assigned to your largest nation).")

        elif cmd.startswith("order "):
            name = cmd[6:].strip()
            match = None
            for key in HOLY_ORDERS:
                if key.lower() == name.lower():
                    match = key
                    break
            if not match:
                print("Order not found. Use 'order' to see list.")
            else:
                cost = HOLY_ORDERS[match]["cost"]
                if player_god.spend_faith(cost):
                    candidates = [n for n in nations if n.race_name == player_race.name]
                    if candidates:
                        host = max(candidates, key=lambda n: n.military_power)
                        player_god.religion.found_holy_order(match, host.name)
                        print(f"{GREEN}Founded {match} in {host.name}!{RESET}")
                    else:
                        print("No nation of your race exists to host the order.")
                        player_god.faith += cost
                else:
                    print(f"Not enough Faith. {match} costs {cost} Faith.")

        elif cmd == "nations":
            if not nations:
                print("No nations exist yet.")
            else:
                for n in nations:
                    print(f"{n.name} ({n.personality}) - Race: {n.race_name}, Provs: {len(n.provinces)}, Mil: {n.military_power}, Stab: {n.stability}")

        elif cmd == "diplomacy":
            if len(nations) < 2:
                print("Not enough nations for diplomacy.")
                continue
            print("\nDiplomatic relations:")
            for n in nations:
                if n.relations:
                    rels = ", ".join([f"{k}: {v}" for k,v in n.relations.items()])
                    print(f"  {n.name}: {rels}")
                else:
                    print(f"  {n.name}: no relations")
            print("You can broker peace: 'peace <nation1> <nation2>' (cost 20 Faith)")

        elif cmd.startswith("peace "):
            parts = cmd.split()
            if len(parts) != 3:
                print("Usage: peace <nation1> <nation2>")
                continue
            n1_name, n2_name = parts[1], parts[2]
            n1 = next((n for n in nations if n.name == n1_name), None)
            n2 = next((n for n in nations if n.name == n2_name), None)
            if not n1 or not n2:
                print("One or both nations not found.")
                continue
            if player_god.spend_faith(20):
                Diplomacy.make_peace(n1, n2)
            else:
                print("Not enough faith (costs 20).")

        elif cmd == "event":
            if pending_event:
                handle_event(pending_event[0], pending_event[1], player_god, player_race, nations, turn, event_log, pending_chains)
                pending_event = None
            else:
                print("No pending event. Advance with 'next'.")

        elif cmd.startswith("propose "):
            law_name = cmd[8:].strip()
            if not law_name:
                print("Available laws:")
                for law, data in LAWS.items():
                    print(f"  {law} ({data['cost']} Faith) – {data['desc']}")
            else:
                result, exact_name = propose_law(player_god, law_name, all_gods)
                if result:
                    if exact_name not in planet.active_laws:
                        planet.active_laws.append(exact_name)

        elif cmd == "map":
            display_map(provinces, nations, player_race)

        elif cmd == "log":
            print("\n--- Event Log (last 20) ---")
            for entry in event_log[-20:]:
                print(entry)
            print("----------------------------")

        elif cmd == "victory":
            show_victory_progress(player_god, player_race, all_races, provinces, nations, planet)

        else:
            print(f"{RED}Unknown command. Type 'help' for options.{RESET}")

        if cmd != "next":
            input("\nPress Enter to continue...")

if __name__ == "__main__":
    main()