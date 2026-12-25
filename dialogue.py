from __future__ import annotations

import random
from dataclasses import dataclass, field

from economy import apply_faction_shift
from models import Character, Party, RuneType, Stat

# ---------------------------------------------------------------------------
# Dialogue Tree Dataclasses
# ---------------------------------------------------------------------------

@dataclass
class DialogueOption:
    option_id: str
    label: str
    next_node_id: str | None = None          # None = ends conversation
    tone: str = "neutral"                       # "diplomatic", "blunt", "deceptive", "bribe"
    required_stat: tuple[Stat, int] | None = None
    required_faction_level: int = 1
    faction_exp_delta: int = 0                  # Positive = /+, Negative = /-
    fail_node_id: str | None = None          # Used if stat check fails
    silver_cost: int = 0                        # Optional bribe cost


@dataclass
class DialogueNode:
    node_id: str
    speaker_text: str
    options: list[DialogueOption] = field(default_factory=list)
    is_terminal: bool = False


@dataclass
class DialogueSession:
    npc_name: str
    npc_role: str
    faction_id: str
    location: str
    current_node_id: str
    nodes: dict[str, DialogueNode]
    log: list[str] = field(default_factory=list)

    @property
    def current_node(self) -> DialogueNode:
        return self.nodes[self.current_node_id]

    def available_options(self, party: Party) -> list[DialogueOption]:
        """Return only options the party currently meets the faction level for."""
        standing = party.factions.get(self.faction_id)
        f_level = standing.level if standing else 1
        return [
            opt for opt in self.current_node.options
            if f_level >= opt.required_faction_level
        ]

    def choose_option(
        self,
        party: Party,
        speaker_char: Character,
        option_id: str,
    ) -> tuple[bool, str, DialogueNode | None]:
        """
        Execute a player choice, run any stat/Beauty-rune checks,
        apply /+ or /- faction shifts, and advance to the next node.
        """
        opt = next((o for o in self.available_options(party) if o.option_id == option_id), None)
        if not opt:
            return False, "Option is not available.", self.current_node

        # Bribe / silver check
        if opt.silver_cost > 0:
            if party.wallet.silver < opt.silver_cost:
                return False, f"Need {opt.silver_cost} Silver.", self.current_node
            party.wallet.silver -= opt.silver_cost

        # Stat check (Beauty rune grants +2 to Charisma dialogue checks)
        passed = True
        if opt.required_stat:
            stat, threshold = opt.required_stat
            effective = speaker_char.effective_stat(stat)
            if stat == Stat.CHARISMA and _has_beauty_rune(speaker_char):
                effective += 2
            passed = effective >= threshold

        # Apply faction shift on success (or slight penalty on failed deception)
        if passed and opt.faction_exp_delta != 0:
            apply_faction_shift(party.factions, self.faction_id, opt.faction_exp_delta)
        elif not passed and opt.tone == "deceptive":
            apply_faction_shift(party.factions, self.faction_id, -10)

        next_id = opt.next_node_id if passed else (opt.fail_node_id or opt.next_node_id)
        if next_id is None or next_id not in self.nodes:
            status = "Conversation ended." if passed else "Your attempt failed and the NPC turns away."
            self.log.append(f"{speaker_char.name}: {opt.label} -> {status}")
            return passed, status, None

        self.current_node_id = next_id
        node = self.nodes[next_id]
        self.log.append(f"{speaker_char.name}: {opt.label}")
        self.log.append(f"{self.npc_name}: {node.speaker_text}")
        return passed, node.speaker_text, node


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _has_beauty_rune(char: Character) -> bool:
    return any(
        item is not None and item.rune_type == RuneType.BEAUTY
        for item in char.equipment.values()
    )


def _standing_tier(level: int) -> str:
    if level <= 1:
        return "wary"
    if level <= 3:
        return "neutral"
    return "trusted"


# ---------------------------------------------------------------------------
# Randomized Dialogue Pools
# ---------------------------------------------------------------------------

GREETINGS_BY_TIER: dict[str, list[str]] = {
    "wary": [
        "Keep your hands where I can see them in {loc}.",
        "I don't know your kind. State your business quickly.",
        "Word travels fast, and none of it favors you here.",
    ],
    "neutral": [
        "Safe travels through {loc}. What brings you by?",
        "Another band of adventurers in {loc}? Speak up.",
        "Coin spends the same regardless of who carries it.",
    ],
    "trusted": [
        "Well met, friend of the {faction}! {loc} owes you a debt.",
        "Always a pleasure to see dependable allies in {loc}.",
        "Come closer—we don't keep secrets from those we trust.",
    ],
}

ROLE_QUESTIONS: dict[str, list[str]] = {
    "merchant": [
        "Are you looking to trade rare goods, or just browsing my shelves?",
        "Caravans keep vanishing near {loc}. Have you heard anything useful?",
    ],
    "guard": [
        "Did you notice any suspicious activity on the road into {loc}?",
        "Do you have papers proving you're authorized to carry those weapons?",
    ],
    "banker": [
        "Are you here to exchange coin, or looking to leverage a line of credit?",
        "Our ledgers are tight this season. Can your party guarantee repayment?",
    ],
    "thief": [
        "Quiet now—are you looking for a discreet job, or just passing through?",
        "Someone's been tipping off the guards in {loc}. Know who?",
    ],
    "commoner": [
        "Do you think the Crown will actually send help to {loc}?",
        "Strange lights were seen past the hills last night. Are you heading there?",
    ],
}


# ---------------------------------------------------------------------------
# Branching Dialogue Tree Generator
# ---------------------------------------------------------------------------

def generate_npc_dialogue(
    party: Party,
    npc_name: str,
    npc_role: str,
    faction_id: str,
    rng: random.Random | None = None,
) -> DialogueSession:
    """
    Build a randomized, logically consistent branching dialogue session
    respecting the party's current standing with `faction_id`.
    """
    r = rng or random
    standing = party.factions.get(faction_id)
    f_level = standing.level if standing else 1
    f_name = standing.name if standing else "locals"
    tier = _standing_tier(f_level)

    greeting = r.choice(GREETINGS_BY_TIER[tier]).format(
        loc=party.location,
        faction=f_name,
    )
    role_key = npc_role.lower() if npc_role.lower() in ROLE_QUESTIONS else "commoner"
    question = r.choice(ROLE_QUESTIONS[role_key]).format(loc=party.location)

    # Logical branching nodes
    nodes: dict[str, DialogueNode] = {
        "root": DialogueNode(
            node_id="root",
            speaker_text=f"{greeting} {question}",
            options=[
                DialogueOption(
                    option_id="opt_help",
                    label="Offer honest assistance aligned with their interests.",
                    next_node_id="node_helpful",
                    tone="diplomatic",
                    faction_exp_delta=15,
                ),
                DialogueOption(
                    option_id="opt_persuade",
                    label="Persuade them to share privileged local intel. [CHA 12]",
                    next_node_id="node_intel_success",
                    fail_node_id="node_intel_fail",
                    tone="diplomatic",
                    required_stat=(Stat.CHARISMA, 12),
                    faction_exp_delta=10,
                ),
                DialogueOption(
                    option_id="opt_bluff",
                    label="Bluff your way past the question. [CHA 14]",
                    next_node_id="node_bluff_success",
                    fail_node_id="node_bluff_fail",
                    tone="deceptive",
                    required_stat=(Stat.CHARISMA, 14),
                    faction_exp_delta=5,
                ),
                DialogueOption(
                    option_id="opt_bribe",
                    label="Slip them a quiet bribe (25 Silver).",
                    next_node_id="node_intel_success",
                    tone="bribe",
                    silver_cost=25,
                    faction_exp_delta=5,
                ),
                DialogueOption(
                    option_id="opt_leave",
                    label="Nod politely and take your leave.",
                    next_node_id=None,
                    tone="neutral",
                ),
            ],
        ),
        "node_helpful": DialogueNode(
            node_id="node_helpful",
            speaker_text=(
                f"Glad to hear it. The {f_name} remembers those who pull their weight "
                f"in {party.location}. Check the bounty board if you're ready for work."
            ),
            options=[
                DialogueOption(
                    option_id="opt_end_good",
                    label="We'll keep an eye out. Farewell.",
                    next_node_id=None,
                )
            ],
            is_terminal=True,
        ),
        "node_intel_success": DialogueNode(
            node_id="node_intel_success",
            speaker_text=(
                "Fair enough—keep this between us. There's a high-value cache and a "
                "rival scout moving near the outskirts tonight. Watch your flanks."
            ),
            options=[
                DialogueOption(
                    option_id="opt_end_intel",
                    label="Useful to know. Thank you.",
                    next_node_id=None,
                )
            ],
            is_terminal=True,
        ),
        "node_intel_fail": DialogueNode(
            node_id="node_intel_fail",
            speaker_text="Save your breath. I don't hand out rumors to strangers.",
            options=[
                DialogueOption(
                    option_id="opt_recover",
                    label="Fair enough. Let's talk business instead.",
                    next_node_id="node_helpful",
                ),
                DialogueOption(
                    option_id="opt_walk_away",
                    label="Leave it at that.",
                    next_node_id=None,
                ),
            ],
        ),
        "node_bluff_success": DialogueNode(
            node_id="node_bluff_success",
            speaker_text="...Alright, I'll take your word for it. Move along before someone else asks.",
            options=[
                DialogueOption(
                    option_id="opt_end_bluff",
                    label="Step away calmly.",
                    next_node_id=None,
                )
            ],
            is_terminal=True,
        ),
        "node_bluff_fail": DialogueNode(
            node_id="node_bluff_fail",
            speaker_text=(
                f"Do I look gullible? Don't lie to someone backed by the {f_name}. "
                "We're done here."
            ),
            options=[
                DialogueOption(
                    option_id="opt_end_bad",
                    label="Back off quietly.",
                    next_node_id=None,
                )
            ],
            is_terminal=True,
        ),
    }

    return DialogueSession(
        npc_name=npc_name,
        npc_role=npc_role,
        faction_id=faction_id,
        location=party.location,
        current_node_id="root",
        nodes=nodes,
        log=[f"{npc_name}: {nodes['root'].speaker_text}"],
    )
