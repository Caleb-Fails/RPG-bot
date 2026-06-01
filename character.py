# character.py
import discord
from discord.ext import commands
import random
import json
import os

CHARACTERS_FILE = "characters.json"

# Import lazily to avoid circular imports — equipment.py also imports from here.
# We only need these at call time, not at module load.
def _equip_defaults():
    from equipment import default_equipment, default_inventory, STARTING_INVENTORY
    return default_equipment(), default_inventory()
STAT_NAMES = ["Strength", "Agility", "Endurance", "Intelligence", "Willpower"]

# ------------------------------------------------------------------ #
#  Persistence                                                         #
# ------------------------------------------------------------------ #

def load_characters() -> dict:
    if os.path.exists(CHARACTERS_FILE):
        with open(CHARACTERS_FILE, "r") as f:
            return json.load(f)
    return {}

def save_characters(data: dict):
    with open(CHARACTERS_FILE, "w") as f:
        json.dump(data, f, indent=2)

# ------------------------------------------------------------------ #
#  Leveling math                                                       #
# ------------------------------------------------------------------ #

def exp_to_next(level: int) -> int:
    """EXP needed to advance from `level` to `level + 1` (the given formula)."""
    return 10 * level ** 2 + 90

def exp_floor(level: int) -> int:
    """Cumulative EXP when a character first reaches `level`. Level 1 = 0."""
    return sum(exp_to_next(l) for l in range(1, level))

def stat_points_for_level(level: int) -> int:
    """How many stat-up points should a character have at `level`."""
    return level // 5

# ------------------------------------------------------------------ #
#  Stat rolling                                                        #
# ------------------------------------------------------------------ #

def roll_stat() -> int:
    """4d6 drop lowest. Range 3-18, average ~12.2."""
    rolls = [random.randint(1, 6) for _ in range(4)]
    return sum(sorted(rolls)[1:])

def generate_stats() -> dict:
    stats = {name: roll_stat() for name in STAT_NAMES}
    stats["HP"]         = stats["Endurance"] * 2
    stats["MP"]         = stats["Willpower"] * 2
    stats["Level"]      = 1
    stats["EXP"]        = 0
    stats["StatPoints"] = 0
    equipment, inventory = _equip_defaults()
    stats["equipment"]  = equipment
    stats["inventory"]  = inventory
    return stats

def migrate(player: dict) -> dict:
    """Add missing fields introduced in later versions."""
    player.setdefault("Level",      1)
    player.setdefault("EXP",        0)
    player.setdefault("StatPoints", 0)
    equipment, inventory = _equip_defaults()
    player.setdefault("equipment",  equipment)
    player.setdefault("inventory",  inventory)
    return player

# ------------------------------------------------------------------ #
#  EXP & level-up logic (called by combat.py)                         #
# ------------------------------------------------------------------ #

def award_exp(player: dict, amount: int) -> list[str]:
    """
    Grant `amount` EXP, handle level-ups (including chains), and return
    a list of announcement strings to post in Discord.
    """
    player = migrate(player)
    player["EXP"] += amount
    messages = [f"✨ Gained **{amount} EXP**!"]

    while player["EXP"] >= exp_floor(player["Level"] + 1):
        player["Level"] += 1
        lvl = player["Level"]

        # HP/MP scale with level (flat +2 each level as a baseline)
        player["HP"] += 2
        player["MP"] += 2

        # Award a stat point every 5 levels
        if lvl % 5 == 0:
            player["StatPoints"] += 1
            messages.append(
                f"🎉 **LEVEL UP!** You are now **Level {lvl}**!\n"
                f"🌟 You earned a **Stat Point**! Use `$levelup <stat>` to spend it.\n"
                f"   Stats: {', '.join(STAT_NAMES)}"
            )
        else:
            messages.append(f"🎉 **LEVEL UP!** You are now **Level {lvl}**!")

        # EXP bar progress line
        needed = exp_to_next(lvl)
        current_in_level = player["EXP"] - exp_floor(lvl)
        messages.append(
            f"   Next level in **{needed - current_in_level} EXP** "
            f"({current_in_level}/{needed})"
        )

    return messages

# ------------------------------------------------------------------ #
#  Embed builder                                                       #
# ------------------------------------------------------------------ #

def _exp_bar(player: dict, length: int = 10) -> str:
    lvl = player.get("Level", 1)
    current_exp = player.get("EXP", 0)
    exp_start    = exp_floor(lvl)
    exp_end      = exp_floor(lvl + 1)
    progress     = current_exp - exp_start
    needed       = exp_end - exp_start
    filled       = max(0, round(progress / needed * length)) if needed else length
    return "█" * filled + "░" * (length - filled)

def build_character_embed(member: discord.Member, stats: dict, is_new: bool) -> discord.Embed:
    stats   = migrate(stats)
    title   = f"⚔️ {'Character Created!' if is_new else 'Character Sheet'}"
    colour  = discord.Color.gold() if is_new else discord.Color.blurple()

    embed = discord.Embed(title=title, colour=colour)
    embed.set_author(name=member.display_name, icon_url=member.display_avatar.url)

    # Level & EXP
    lvl          = stats["Level"]
    current_exp  = stats["EXP"]
    exp_start    = exp_floor(lvl)
    exp_end      = exp_floor(lvl + 1)
    bar          = _exp_bar(stats)
    sp_text      = f"  •  🌟 **{stats['StatPoints']} stat point(s) available!**" if stats["StatPoints"] else ""
    embed.add_field(
        name="── Level ──",
        value=(
            f"**Level {lvl}**{sp_text}\n"
            f"EXP `{bar}` {current_exp - exp_start}/{exp_end - exp_start}"
        ),
        inline=False,
    )

    # Core stats
    stat_lines = (
        f"💪 **Strength**     {stats['Strength']:>3}\n"
        f"🏃 **Agility**      {stats['Agility']:>3}\n"
        f"🛡️ **Endurance**    {stats['Endurance']:>3}\n"
        f"🧠 **Intelligence** {stats['Intelligence']:>3}\n"
        f"🔮 **Willpower**    {stats['Willpower']:>3}"
    )
    embed.add_field(name="── Stats ──", value=stat_lines, inline=False)

    # Vitals
    embed.add_field(
        name="── Vitals ──",
        value=f"❤️ **HP** {stats['HP']}   💧 **MP** {stats['MP']}",
        inline=False,
    )

    # Equipment bonus summary
    try:
        from equipment import total_bonuses, SLOT_EMOJI, get_item, SLOTS
        bonuses = total_bonuses(stats)
        equip   = stats.get("equipment", {})
        slot_lines = []
        for slot in SLOTS:
            iid = equip.get(slot)
            if iid:
                item = get_item(iid)
                slot_lines.append(f"{SLOT_EMOJI[slot]} {item['emoji']} {item['name']}" if item else f"{SLOT_EMOJI[slot]} {iid}")
        if slot_lines:
            bonus_parts = [f"+{v} {k.replace('_bonus','').replace('_',' ').title()}"
                           for k, v in bonuses.items()]
            bonus_text = "  ".join(bonus_parts) if bonus_parts else "None"
            embed.add_field(
                name="── Equipped ──",
                value="\n".join(slot_lines) + f"\n*Totals: {bonus_text}*",
                inline=False,
            )
    except ImportError:
        pass

    if is_new:
        embed.set_footer(text="Your adventure begins now. Use $sheet to view your stats anytime.")
    else:
        footer = "Use $reroll to start over.  •  $inventory to manage gear."
        if stats["StatPoints"]:
            footer = f"You have {stats['StatPoints']} stat point(s)! Use $levelup <stat> to spend them."
        embed.set_footer(text=footer)

    return embed

# ------------------------------------------------------------------ #
#  Cog                                                                 #
# ------------------------------------------------------------------ #

class CharacterCog(commands.Cog, name="Characters"):
    """Commands for creating and viewing RPG characters."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        # Note: we always read from disk to stay in sync with combat.py saves

    def _key(self, ctx: commands.Context) -> str:
        return f"{ctx.guild.id}:{ctx.author.id}"

    # ── $create_character ───────────────────────────────────────────── #
    @commands.command(name="create_character", aliases=["cc"])
    async def create_character(self, ctx: commands.Context):
        """Roll a new character."""
        key = self._key(ctx)
        db = load_characters()
        if key in db:
            await ctx.send(
                f"{ctx.author.mention} You already have a character! "
                "Use `$sheet` to view it or `$reroll` to start fresh."
            )
            return
        stats = generate_stats()
        db[key] = stats
        save_characters(db)
        await ctx.send(embed=build_character_embed(ctx.author, stats, is_new=True))

    # ── $sheet ──────────────────────────────────────────────────────── #
    @commands.command(name="sheet")
    async def sheet(self, ctx: commands.Context):
        """Display your character sheet."""
        key = self._key(ctx)
        db = load_characters()
        if key not in db:
            await ctx.send(
                f"{ctx.author.mention} You don't have a character yet. "
                "Use `$create_character` to roll one!"
            )
            return
        await ctx.send(embed=build_character_embed(ctx.author, db[key], is_new=False))

    # ── $reroll ─────────────────────────────────────────────────────── #
    @commands.command(name="reroll")
    async def reroll(self, ctx: commands.Context):
        """Wipe your character and roll a new one."""
        key = self._key(ctx)
        db = load_characters()
        stats = generate_stats()
        db[key] = stats
        save_characters(db)
        embed = build_character_embed(ctx.author, stats, is_new=True)
        embed.title = "🎲 Character Re-rolled!"
        await ctx.send(embed=embed)

    # ── $delete_character ───────────────────────────────────────────── #
    @commands.command(name="delete_character", aliases=["dc"])
    async def delete_character(self, ctx: commands.Context):
        """Permanently delete your character."""
        key = self._key(ctx)
        db = load_characters()
        if key not in db:
            await ctx.send(f"{ctx.author.mention} You don't have a character to delete.")
            return
        del db[key]
        save_characters(db)
        await ctx.send(
            f"{ctx.author.mention} Your character has been deleted. "
            "Use `$create_character` to start again."
        )

    # ── $levelup ────────────────────────────────────────────────────── #
    @commands.command(name="levelup", aliases=["lu"])
    async def levelup(self, ctx: commands.Context, *, stat: str = ""):
        """
        Spend a stat point to raise one stat by 1.
        Usage: $levelup strength
        Available stats: Strength, Agility, Endurance, Intelligence, Willpower
        """
        key = self._key(ctx)
        db = load_characters()
        if key not in db:
            await ctx.send(f"{ctx.author.mention} You don't have a character yet.")
            return

        player = migrate(db[key])

        if player["StatPoints"] < 1:
            lvl = player["Level"]
            next_milestone = ((lvl // 5) + 1) * 5
            needed = exp_floor(next_milestone) - player["EXP"]
            await ctx.send(
                f"{ctx.author.mention} You have no stat points to spend. "
                f"Reach **Level {next_milestone}** to earn one (~{needed} EXP away)."
            )
            return

        # Validate stat name
        stat_clean = stat.strip().title()
        if stat_clean not in STAT_NAMES:
            names = ", ".join(f"`{s}`" for s in STAT_NAMES)
            await ctx.send(
                f"{ctx.author.mention} Unknown stat **{stat}**. "
                f"Choose from: {names}"
            )
            return

        # Apply the increase
        player[stat_clean] += 1
        player["StatPoints"] -= 1

        # If Endurance or Willpower raised, update max HP/MP too
        if stat_clean == "Endurance":
            player["HP"] += 2
        elif stat_clean == "Willpower":
            player["MP"] += 2

        db[key] = player
        save_characters(db)

        remaining = player["StatPoints"]
        sp_note = f" ({remaining} point(s) remaining)" if remaining else ""
        await ctx.send(
            f"{ctx.author.mention} 📈 **{stat_clean}** increased to "
            f"**{player[stat_clean]}**!{sp_note}",
            embed=build_character_embed(ctx.author, player, is_new=False),
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(CharacterCog(bot))
