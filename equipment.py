# equipment.py
# Item registry and equipment management commands.

from __future__ import annotations
import discord
from discord.ext import commands
from character import load_characters, save_characters, build_character_embed, migrate

# ------------------------------------------------------------------ #
#  Item registry                                                       #
# ------------------------------------------------------------------ #
# Slots: weapon, offhand, head, chest, legs, feet, accessory
# Bonuses: any subset of Strength / Agility / Endurance /
#          Intelligence / Willpower / hp_bonus / mp_bonus /
#          damage_bonus / armor_bonus
#
# damage_bonus  → flat bonus added to player's outgoing damage
# armor_bonus   → flat damage reduction against incoming hits

ITEM_REGISTRY: dict[str, dict] = {
    # ── Weapons ──────────────────────────────────────────────────── #
    "rusty_sword": {
        "name": "Rusty Sword",
        "emoji": "🗡️",
        "slot": "weapon",
        "description": "A corroded blade, but it still has an edge.",
        "bonuses": {"Strength": 1, "damage_bonus": 1},
    },
    "short_bow": {
        "name": "Short Bow",
        "emoji": "🏹",
        "slot": "weapon",
        "description": "A simple wooden bow, good for keeping enemies at range.",
        "bonuses": {"Agility": 1, "damage_bonus": 2},
    },
    "apprentice_staff": {
        "name": "Apprentice Staff",
        "emoji": "🪄",
        "slot": "weapon",
        "description": "A gnarled stick that hums faintly with arcane energy.",
        "bonuses": {"Intelligence": 2, "damage_bonus": 2},
    },
    # ── Offhand ───────────────────────────────────────────────────── #
    "wooden_shield": {
        "name": "Wooden Shield",
        "emoji": "🛡️",
        "slot": "offhand",
        "description": "Rough-hewn but sturdy enough to take a hit.",
        "bonuses": {"Endurance": 1, "armor_bonus": 2},
    },
    "focus_orb": {
        "name": "Focus Orb",
        "emoji": "🔮",
        "slot": "offhand",
        "description": "A crystal sphere that sharpens magical concentration.",
        "bonuses": {"Willpower": 1, "mp_bonus": 4},
    },
    # ── Head ──────────────────────────────────────────────────────── #
    "leather_cap": {
        "name": "Leather Cap",
        "emoji": "🪖",
        "slot": "head",
        "description": "A simple cap of tanned hide.",
        "bonuses": {"Endurance": 1, "armor_bonus": 1},
    },
    "mage_hood": {
        "name": "Mage Hood",
        "emoji": "🎩",
        "slot": "head",
        "description": "A deep hood that helps focus the mind.",
        "bonuses": {"Intelligence": 1, "Willpower": 1},
    },
    # ── Chest ─────────────────────────────────────────────────────── #
    "cloth_shirt": {
        "name": "Cloth Shirt",
        "emoji": "👕",
        "slot": "chest",
        "description": "Offers little protection, but better than nothing.",
        "bonuses": {"Endurance": 1},
    },
    "leather_vest": {
        "name": "Leather Vest",
        "emoji": "🥼",
        "slot": "chest",
        "description": "Supple hide armour that balances protection and mobility.",
        "bonuses": {"Endurance": 2, "armor_bonus": 3},
    },
    # ── Legs ──────────────────────────────────────────────────────── #
    "cloth_pants": {
        "name": "Cloth Pants",
        "emoji": "👖",
        "slot": "legs",
        "description": "Loose-fitting and comfortable.",
        "bonuses": {"Agility": 1},
    },
    "leather_leggings": {
        "name": "Leather Leggings",
        "emoji": "🩲",
        "slot": "legs",
        "description": "Hardened leather guards for the lower body.",
        "bonuses": {"Endurance": 1, "armor_bonus": 2},
    },
    # ── Feet ──────────────────────────────────────────────────────── #
    "worn_boots": {
        "name": "Worn Boots",
        "emoji": "👢",
        "slot": "feet",
        "description": "Scuffed but still wearable.",
        "bonuses": {"Agility": 1},
    },
    # ── Accessories ───────────────────────────────────────────────── #
    "health_amulet": {
        "name": "Health Amulet",
        "emoji": "📿",
        "slot": "accessory",
        "description": "A carved stone pendant said to bolster vitality.",
        "bonuses": {"hp_bonus": 6},
    },
    "slime_ring": {
        "name": "Slime Ring",
        "emoji": "💍",
        "slot": "accessory",
        "description": "A ring made from hardened slime core. Strangely warm.",
        "bonuses": {"Endurance": 1, "Willpower": 1},
    },
}

SLOTS = ["weapon", "offhand", "head", "chest", "legs", "feet", "accessory"]

SLOT_EMOJI = {
    "weapon":    "🗡️",
    "offhand":   "🛡️",
    "head":      "🪖",
    "chest":     "👕",
    "legs":      "👖",
    "feet":      "👢",
    "accessory": "📿",
}

# Default starting inventory (item ids)
STARTING_INVENTORY = ["rusty_sword", "cloth_shirt", "cloth_pants", "worn_boots"]


# ------------------------------------------------------------------ #
#  Helpers                                                             #
# ------------------------------------------------------------------ #

def default_equipment() -> dict:
    """Empty equipment slots."""
    return {slot: None for slot in SLOTS}

def default_inventory() -> list[str]:
    return list(STARTING_INVENTORY)

def get_item(item_id: str) -> dict | None:
    return ITEM_REGISTRY.get(item_id)

def find_item_by_name(name: str) -> tuple[str, dict] | tuple[None, None]:
    """Case-insensitive search by item name. Returns (item_id, item) or (None, None)."""
    target = name.strip().lower()
    for iid, item in ITEM_REGISTRY.items():
        if item["name"].lower() == target or iid == target:
            return iid, item
    return None, None

def total_bonuses(player: dict) -> dict:
    """Sum all stat/bonus values from equipped items."""
    equipment = player.get("equipment", {})
    totals: dict[str, int] = {}
    for slot in SLOTS:
        item_id = equipment.get(slot)
        if item_id:
            item = get_item(item_id)
            if item:
                for k, v in item["bonuses"].items():
                    totals[k] = totals.get(k, 0) + v
    return totals

def effective_stat(player: dict, stat: str) -> int:
    """Base stat + equipment bonuses."""
    return player.get(stat, 0) + total_bonuses(player).get(stat, 0)

def effective_armor(player: dict) -> int:
    return total_bonuses(player).get("armor_bonus", 0)

def effective_damage_bonus(player: dict) -> int:
    return total_bonuses(player).get("damage_bonus", 0)

def _item_line(item_id: str) -> str:
    item = get_item(item_id)
    if not item:
        return f"`{item_id}` *(unknown)*"
    bonus_parts = []
    for k, v in item["bonuses"].items():
        label = k.replace("_bonus", "").replace("_", " ").title()
        bonus_parts.append(f"+{v} {label}")
    bonuses = ", ".join(bonus_parts) if bonus_parts else "no bonuses"
    return f"{item['emoji']} **{item['name']}** — {bonuses}"


# ------------------------------------------------------------------ #
#  Inventory embed                                                     #
# ------------------------------------------------------------------ #

def inventory_embed(member: discord.Member, player: dict) -> discord.Embed:
    player  = migrate(player)
    equipment = player.get("equipment", default_equipment())
    inventory = player.get("inventory", [])

    embed = discord.Embed(title="🎒 Equipment & Inventory", colour=discord.Color.dark_green())
    embed.set_author(name=member.display_name, icon_url=member.display_avatar.url)

    # Equipped slots
    slot_lines = []
    for slot in SLOTS:
        item_id = equipment.get(slot)
        emoji   = SLOT_EMOJI[slot]
        if item_id:
            item = get_item(item_id)
            slot_lines.append(f"{emoji} **{slot.title()}:** {item['emoji']} {item['name']}")
        else:
            slot_lines.append(f"{emoji} **{slot.title()}:** *empty*")
    embed.add_field(name="── Equipped ──", value="\n".join(slot_lines), inline=False)

    # Bag
    if inventory:
        bag_lines = [_item_line(iid) for iid in inventory]
        embed.add_field(name=f"── Bag ({len(inventory)} item(s)) ──", value="\n".join(bag_lines), inline=False)
    else:
        embed.add_field(name="── Bag ──", value="*Empty*", inline=False)

    embed.set_footer(text="$equip <item name>  •  $unequip <slot>  •  $iteminfo <item name>")
    return embed


# ------------------------------------------------------------------ #
#  Cog                                                                 #
# ------------------------------------------------------------------ #

class EquipmentCog(commands.Cog, name="Equipment"):

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    def _key(self, ctx: commands.Context) -> str:
        return f"{ctx.guild.id}:{ctx.author.id}"

    def _get_player(self, ctx):
        return load_characters().get(self._key(ctx))

    def _save_player(self, ctx, player):
        db = load_characters()
        db[self._key(ctx)] = player
        save_characters(db)

    # ── $inventory ──────────────────────────────────────────────────── #
    @commands.command(name="inventory", aliases=["inv", "i"])
    async def inventory(self, ctx: commands.Context):
        """Show your equipped gear and bag contents."""
        player = self._get_player(ctx)
        if player is None:
            await ctx.send(f"{ctx.author.mention} You don't have a character yet. Use `$create_character` first!")
            return
        player = migrate(player)
        await ctx.send(embed=inventory_embed(ctx.author, player))

    # ── $equip ──────────────────────────────────────────────────────── #
    @commands.command(name="equip")
    async def equip(self, ctx: commands.Context, *, item_name: str = ""):
        """Equip an item from your bag. Usage: $equip rusty sword"""
        if not item_name:
            await ctx.send(f"{ctx.author.mention} Usage: `$equip <item name>`")
            return

        player = self._get_player(ctx)
        if player is None:
            await ctx.send(f"{ctx.author.mention} You don't have a character yet.")
            return
        player = migrate(player)

        inventory  = player.setdefault("inventory",  default_inventory())
        equipment  = player.setdefault("equipment",  default_equipment())

        # Find item in bag
        item_id, item = find_item_by_name(item_name)
        if item_id is None or item_id not in inventory:
            await ctx.send(
                f"{ctx.author.mention} **{item_name}** isn't in your bag. "
                "Use `$inventory` to see what you're carrying."
            )
            return

        slot = item["slot"]

        # If something is already in that slot, swap it to the bag
        currently_equipped = equipment.get(slot)
        if currently_equipped:
            inventory.append(currently_equipped)
            old_item = get_item(currently_equipped)
            old_name = old_item["name"] if old_item else currently_equipped
        else:
            old_name = None

        # Equip new item
        inventory.remove(item_id)
        equipment[slot] = item_id
        player["inventory"]  = inventory
        player["equipment"]  = equipment
        self._save_player(ctx, player)

        if old_name:
            msg = (f"{ctx.author.mention} Equipped {item['emoji']} **{item['name']}** "
                   f"(unequipped **{old_name}** → bag).")
        else:
            msg = f"{ctx.author.mention} Equipped {item['emoji']} **{item['name']}**!"
        await ctx.send(msg, embed=inventory_embed(ctx.author, player))

    # ── $unequip ────────────────────────────────────────────────────── #
    @commands.command(name="unequip")
    async def unequip(self, ctx: commands.Context, *, slot_name: str = ""):
        """Unequip the item in a slot back to your bag. Usage: $unequip weapon"""
        slot_name = slot_name.strip().lower()
        if slot_name not in SLOTS:
            slots = ", ".join(f"`{s}`" for s in SLOTS)
            await ctx.send(f"{ctx.author.mention} Valid slots: {slots}")
            return

        player = self._get_player(ctx)
        if player is None:
            await ctx.send(f"{ctx.author.mention} You don't have a character yet.")
            return
        player = migrate(player)

        equipment = player.setdefault("equipment", default_equipment())
        inventory = player.setdefault("inventory", default_inventory())

        item_id = equipment.get(slot_name)
        if not item_id:
            await ctx.send(f"{ctx.author.mention} Nothing equipped in **{slot_name}**.")
            return

        item = get_item(item_id)
        item_name = item["name"] if item else item_id

        equipment[slot_name] = None
        inventory.append(item_id)
        player["equipment"] = equipment
        player["inventory"] = inventory
        self._save_player(ctx, player)

        await ctx.send(
            f"{ctx.author.mention} Unequipped **{item_name}** → bag.",
            embed=inventory_embed(ctx.author, player),
        )

    # ── $drop ───────────────────────────────────────────────────────── #
    @commands.command(name="drop")
    async def drop(self, ctx: commands.Context, *, item_name: str = ""):
        """Permanently remove an item from your bag. Usage: $drop cloth shirt"""
        if not item_name:
            await ctx.send(f"{ctx.author.mention} Usage: `$drop <item name>`")
            return

        player = self._get_player(ctx)
        if player is None:
            await ctx.send(f"{ctx.author.mention} You don't have a character yet.")
            return
        player = migrate(player)

        inventory = player.setdefault("inventory", default_inventory())
        item_id, item = find_item_by_name(item_name)

        if item_id is None or item_id not in inventory:
            await ctx.send(
                f"{ctx.author.mention} **{item_name}** isn't in your bag."
            )
            return

        inventory.remove(item_id)
        player["inventory"] = inventory
        self._save_player(ctx, player)

        item_display = f"{item['emoji']} **{item['name']}**" if item else f"**{item_name}**"
        await ctx.send(f"{ctx.author.mention} Dropped {item_display}. It's gone forever.")

    # ── $iteminfo ───────────────────────────────────────────────────── #
    @commands.command(name="iteminfo", aliases=["ii"])
    async def iteminfo(self, ctx: commands.Context, *, item_name: str = ""):
        """Show details about any item. Usage: $iteminfo rusty sword"""
        if not item_name:
            await ctx.send(f"{ctx.author.mention} Usage: `$iteminfo <item name>`")
            return

        item_id, item = find_item_by_name(item_name)
        if item is None:
            await ctx.send(f"{ctx.author.mention} Unknown item **{item_name}**.")
            return

        bonus_lines = "\n".join(
            f"  +{v} {k.replace('_bonus','').replace('_',' ').title()}"
            for k, v in item["bonuses"].items()
        ) or "  No bonuses"

        embed = discord.Embed(
            title=f"{item['emoji']} {item['name']}",
            description=item["description"],
            colour=discord.Color.blurple(),
        )
        embed.add_field(name="Slot",    value=item["slot"].title(), inline=True)
        embed.add_field(name="Bonuses", value=bonus_lines,          inline=True)
        await ctx.send(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(EquipmentCog(bot))
