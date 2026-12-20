from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from rpg_catalog import AuraSpec, AuraTrack, SpellKind, SpellSpec
from rpg_core import Character, ClassName, EquipSlot, resolve_weapon_attack


@dataclass
class ActiveEffect:
    source_id: str
    kind: SpellKind
    remaining_turns: int
    magnitude: int


@dataclass
class CombatantState:
    character: Character
    initiative_bonus: int = 0
    nearby_allies: int = 2
    stealth_active: bool = False
    defending_target_name: Optional[str] = None
    deferred_to_name: Optional[str] = None
    berserk_turns_left: int = 0
    berserk_stacks: int = 0
    exhausted_turns_left: int = 0
    fiery_wrath_turns_left: int = 0
    active_duration_or_dot: Optional[ActiveEffect] = None
    equipped_auras: Dict[AuraTrack, AuraSpec] = field(default_factory=dict)

    @property
    def speed_score(self) -> int:
        lvl_bonus = self.character.level if self.character.char_class == ClassName.NINJA else 0
        return self.character.effective_stat("dexterity") + lvl_bonus + self.initiative_bonus

    def accuracy_penalty_pct(self) -> float:
        return 0.05 * self.berserk_stacks if self.berserk_turns_left > 0 else 0.0


@dataclass
class EnemyCombatant:
    name: str
    archetype: str
    hp: int
    ac: int
    dex: int
    attack_bonus: int = 2
    damage_bonus: int = 3
    engaged_ally_name: Optional[str] = None
    dot_effect: Optional[ActiveEffect] = None


class CombatEngine:
    def __init__(self, rng: Optional[random.Random] = None):
        self.rng = rng or random.Random()

    def build_turn_order(self, party_states: List[CombatantState], enemies: List[EnemyCombatant]) -> List[str]:
        entries: List[Tuple[int, str]] = []
        for s in party_states:
            entries.append((s.speed_score + self.rng.randint(1, 20), f"party:{s.character.name}"))
        for e in enemies:
            entries.append((e.dex + self.rng.randint(1, 20), f"enemy:{e.name}"))
        entries.sort(key=lambda pair: pair[0], reverse=True)
        return [name for _, name in entries]

    def set_aura_outside_battle(self, state: CombatantState, aura: AuraSpec, in_battle: bool) -> Tuple[bool, str]:
        if in_battle:
            return False, "Auras cannot be changed during battle."
        c = state.character.char_class
        is_caster = c in (ClassName.MAGE, ClassName.HOLY_ORDER)
        if not is_caster:
            state.equipped_auras = {aura.track: aura}
            state.character.active_auras = {aura.track.value: aura.aura_id}
            return True, f"Set {aura.name} aura."
        state.equipped_auras[aura.track] = aura
        state.character.active_auras[aura.track.value] = aura.aura_id
        return True, f"Set {aura.track.value} aura to {aura.name}."

    def cast_spell(
        self,
        caster: CombatantState,
        spell: SpellSpec,
        target_enemy: Optional[EnemyCombatant] = None,
        target_ally: Optional[CombatantState] = None,
    ) -> Tuple[bool, str]:
        # Level 0 spells are always castable; higher levels check magic stat gate
        stat_val = caster.character.effective_stat(spell.scaling_stat)
        if spell.level > 0 and stat_val < 10 + spell.level:
            return False, f"Requires {spell.scaling_stat} >= {10 + spell.level}."

        if spell.kind == SpellKind.AURA:
            return False, "Use set_aura_outside_battle for auras."

        # Enforce single active duration/DoT spell per caster
        if spell.kind in (SpellKind.DURATION_BUFF, SpellKind.DOT):
            if caster.active_duration_or_dot is not None:
                return False, "Caster already has an active duration/DoT spell."
            eff = ActiveEffect(spell.spell_id, spell.kind, spell.duration_turns, spell.base_value)
            caster.active_duration_or_dot = eff
            if spell.kind == SpellKind.DOT and target_enemy is not None:
                target_enemy.dot_effect = eff
            return True, f"Active {spell.name} for {spell.duration_turns} turns."

        roll = self.rng.randint(0, 19)
        if roll == 0:
            return False, f"{spell.name} misfired (rolled 0)."

        total = stat_val + spell.base_value + spell.level + roll
        if spell.kind == SpellKind.HEAL and target_ally is not None:
            healed = spell.base_value + (stat_val // 2) + (total // 10)
            target_ally.character.hp = min(target_ally.character.max_hp, target_ally.character.hp + healed)
            return True, f"{spell.name} healed {target_ally.character.name} for {healed}."

        if target_enemy is not None:
            dmg = spell.base_value + (stat_val // 2) + (2 * spell.base_value if roll == 19 else 0)
            target_enemy.hp = max(0, target_enemy.hp - dmg)
            return True, f"{spell.name} hit {target_enemy.name} for {dmg}."

        return False, "No valid target for spell."

    def activate_berserk(self, state: CombatantState, duration: int = 3) -> Tuple[bool, str]:
        if state.character.char_class != ClassName.BERSERKER:
            return False, "Only Berserkers can enter Berserk."
        if state.exhausted_turns_left > 0:
            return False, "Cannot enter Berserk while exhausted."
        state.berserk_turns_left = max(state.berserk_turns_left, duration)
        state.berserk_stacks += 1
        return True, f"Berserk active ({state.berserk_turns_left} turns, -{int(state.accuracy_penalty_pct()*100)}% acc)."

    def defer_turn_tactics(self, soldier: CombatantState, ally: CombatantState) -> str:
        soldier.deferred_to_name = ally.character.name
        return f"{soldier.character.name} defers turn to {ally.character.name}."

    def resolve_party_weapon_attack(
        self,
        attacker: CombatantState,
        enemy: EnemyCombatant,
    ) -> Tuple[bool, int, str]:
        # Berserk accuracy penalty check
        if attacker.accuracy_penalty_pct() > 0 and self.rng.random() < attacker.accuracy_penalty_pct():
            return False, 0, f"{attacker.character.name} missed due to Berserk accuracy loss."

        weapon = attacker.character.equipment.get(EquipSlot.WEAPON.value)
        bonus_dmg = weapon.damage_bonus if weapon else 0
        bonus_atk = weapon.attack_bonus if weapon else 0

        # Archer Targeted Shot extra attacks: attack_bonus // 5
        extra_hits = (bonus_atk // 5) if attacker.character.char_class == ClassName.ARCHER else 0
        attacks = 1 + max(0, extra_hits)

        total_dmg = 0
        any_hit = False
        for _ in range(attacks):
            hit, dmg, is_crit = resolve_weapon_attack(
                attacker.character,
                target_ac=enemy.ac,
                target_dex=enemy.dex,
                weapon_bonus_dmg=bonus_dmg,
                weapon_atk_mod=bonus_atk,
                rng=self.rng,
            )
            if not hit:
                continue
            any_hit = True
            # Ninja Hidden Attack: 2x damage on light weapon hits against enemies fighting allies
            if (
                attacker.character.char_class == ClassName.NINJA
                and weapon is not None
                and weapon.is_light
                and enemy.engaged_ally_name
                and enemy.engaged_ally_name != attacker.character.name
            ):
                dmg *= 2
            if attacker.berserk_turns_left > 0:
                dmg = int(dmg * 1.25)
            if attacker.fiery_wrath_turns_left > 0:
                dmg += 4 + (attacker.character.level // 3)
            total_dmg += dmg

        attacker.stealth_active = False
        enemy.hp = max(0, enemy.hp - total_dmg)
        if enemy.hp == 0 and attacker.character.char_class == ClassName.BERSERKER and attacker.berserk_turns_left > 0:
            attacker.berserk_turns_left += 1
            attacker.berserk_stacks += 1

        tag = " (CRIT)" if any_hit and total_dmg > 0 else ""
        return any_hit, total_dmg, f"{attacker.character.name} dealt {total_dmg} to {enemy.name}{tag}."

    def resolve_enemy_turn(self, enemy: EnemyCombatant, party_states: List[CombatantState]) -> List[str]:
        logs: List[str] = []
        # Trigger DoT at start of enemy turn
        if enemy.dot_effect and enemy.dot_effect.remaining_turns > 0:
            enemy.hp = max(0, enemy.hp - enemy.dot_effect.magnitude)
            enemy.dot_effect.remaining_turns -= 1
            logs.append(f"{enemy.name} took {enemy.dot_effect.magnitude} DoT damage.")
            if enemy.dot_effect.remaining_turns == 0:
                enemy.dot_effect = None
        if enemy.hp <= 0 or not party_states:
            return logs

        target = next((s for s in party_states if s.character.name == enemy.engaged_ally_name), party_states[0])
        # Soldier Defend redirect
        defender = next((s for s in party_states if s.defending_target_name == target.character.name), None)
        if defender is not None:
            target = defender

        # Ninja 10% flat miss chance on weapon attacks
        if target.character.char_class == ClassName.NINJA and self.rng.random() < 0.10:
            logs.append(f"Enemy attack missed {target.character.name} (Ninja stealth evasion).")
            return logs

        roll = self.rng.randint(0, 19)
        defense_roll = target.character.armor_class() + target.character.effective_stat("dexterity") + self.rng.randint(1, 6)
        atk_total = enemy.attack_bonus + roll
        if roll == 0 or (roll != 19 and atk_total < defense_roll):
            logs.append(f"{enemy.name} missed {target.character.name}.")
            return logs

        dmg = enemy.damage_bonus + self.rng.randint(1, 6)
        if roll == 19:
            dmg *= 2
        if target.berserk_turns_left > 0:
            dmg = max(1, int(dmg * 0.75))
        if target.character.char_class == ClassName.SOLDIER and target.nearby_allies > 0:
            dmg = max(1, dmg - min(3, target.nearby_allies))

        target.character.hp = max(0, target.character.hp - dmg)
        logs.append(f"{enemy.name} hit {target.character.name} for {dmg}.")
        return logs

    def tick_end_of_round(self, party_states: List[CombatantState]) -> None:
        for s in party_states:
            s.defending_target_name = None
            s.deferred_to_name = None
            if s.fiery_wrath_turns_left > 0:
                s.fiery_wrath_turns_left -= 1
            if s.berserk_turns_left > 0:
                s.berserk_turns_left -= 1
                if s.berserk_turns_left == 0:
                    s.berserk_stacks = 0
                    s.exhausted_turns_left = 2
            elif s.exhausted_turns_left > 0:
                s.exhausted_turns_left -= 1
            if s.active_duration_or_dot is not None:
                s.active_duration_or_dot.remaining_turns -= 1
                if s.active_duration_or_dot.remaining_turns <= 0:
                    s.active_duration_or_dot = None

