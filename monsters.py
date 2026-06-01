# monsters.py
# Add new monsters here. Each entry is a template dict.
# HP = Endurance * 2, MP = Willpower * 2 (same rules as players).

from __future__ import annotations

def _make(
    name: str,
    emoji: str,
    description: str,
    strength: int,
    agility: int,
    endurance: int,
    intelligence: int,
    willpower: int,
    attack_verb: str = "slams into",
    exp: int = 10,
    loot_table: list = None,
) -> dict:
    if loot_table is None:
        loot_table = []
    return {
        "name": name,
        "emoji": emoji,
        "description": description,
        "Strength": strength,
        "Agility": agility,
        "Endurance": endurance,
        "Intelligence": intelligence,
        "Willpower": willpower,
        "HP": endurance * 2,
        "MP": willpower * 2,
        "attack_verb": attack_verb,
        "exp": exp,
        "loot_table": loot_table,
    }


MONSTER_REGISTRY: dict[str, dict] = {
    "slime": _make(
        name="Slime",
        emoji="🟢",
        description="A wobbly, gelatinous blob that oozes toward anything that moves.",
        strength=5,
        agility=10,
        endurance=7,
        intelligence=10,
        willpower=2,
        attack_verb="engulfs",
        exp=20,
        loot_table=[("slime_ring", 0.15)],  # 15% drop chance
    ),
}


def find_monster(query: str) -> dict | None:
    """Return a *copy* of a monster template by name (case-insensitive), or None."""
    key = query.strip().lower()
    template = MONSTER_REGISTRY.get(key)
    return dict(template) if template else None


def list_monsters() -> list[str]:
    return [v["name"] for v in MONSTER_REGISTRY.values()]
