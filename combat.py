# combat.py
import discord
from discord.ext import commands
import random

from monsters import find_monster, list_monsters
from character import load_characters, save_characters, build_character_embed, award_exp, migrate
from equipment import effective_stat, effective_armor, effective_damage_bonus, get_item

# ------------------------------------------------------------------ #
#  Combat helpers                                                      #
# ------------------------------------------------------------------ #

def _roll(sides: int = 6) -> int:
    return random.randint(1, sides)

def calc_damage(attacker_stat: int, defender_stat: int) -> tuple[int, bool]:
    """
    base  = max(1, attacker_stat - defender_stat // 2)
    bonus = 1d6  (natural 6 = crit, doubles the die)
    """
    die  = _roll(6)
    crit = die == 6
    base = max(1, attacker_stat - defender_stat // 2)
    return base + die + (die if crit else 0), crit

def monster_attack(monster: dict, player: dict) -> tuple[int, bool]:
    return calc_damage(monster["Strength"], player["Endurance"])

# ------------------------------------------------------------------ #
#  Embed helpers                                                       #
# ------------------------------------------------------------------ #

def _hp_bar(current: int, maximum: int, length: int = 10) -> str:
    filled = max(0, round(current / max(maximum, 1) * length))
    return "█" * filled + "░" * (length - filled)

def battle_embed(
    member: discord.Member,
    player: dict,
    monster: dict,
    player_max_hp: int,
    player_max_mp: int,
    monster_max_hp: int,
    log_lines: list[str],
    colour: discord.Color = discord.Color.red(),
) -> discord.Embed:
    embed = discord.Embed(
        title=f"⚔️ Battle: {member.display_name} vs {monster['emoji']} {monster['name']}",
        colour=colour,
    )
    embed.add_field(
        name=f"🧑 {member.display_name}",
        value=(
            f"❤️ HP `{_hp_bar(player['HP'], player_max_hp)}` {player['HP']}/{player_max_hp}\n"
            f"💧 MP `{_hp_bar(player['MP'], player_max_mp)}` {player['MP']}/{player_max_mp}"
        ),
        inline=True,
    )
    embed.add_field(
        name=f"{monster['emoji']} {monster['name']}",
        value=f"❤️ HP `{_hp_bar(monster['HP'], monster_max_hp)}` {monster['HP']}/{monster_max_hp}",
        inline=True,
    )
    if log_lines:
        embed.add_field(name="── Combat Log ──", value="\n".join(log_lines[-6:]), inline=False)
    embed.set_footer(text="$attack melee | $attack ranged | $attack magic   •   $flee")
    return embed

def victory_embed(member: discord.Member, monster: dict, exp_msgs: list[str]) -> discord.Embed:
    embed = discord.Embed(
        title="🏆 Victory!",
        description=(
            f"{member.mention} defeated the {monster['emoji']} **{monster['name']}**!\n\n"
            + "\n".join(exp_msgs)
        ),
        colour=discord.Color.gold(),
    )
    embed.set_footer(text="Use $search to find another monster. Use $sheet to check your progress.")
    return embed

def defeat_embed(member: discord.Member, monster: dict) -> discord.Embed:
    return discord.Embed(
        title="💀 Defeated!",
        description=(
            f"{member.mention} was defeated by the {monster['emoji']} **{monster['name']}**...\n"
            "Your HP has been restored. Use `$sheet` to check your stats."
        ),
        colour=discord.Color.dark_gray(),
    )

# ------------------------------------------------------------------ #
#  Loot rolling                                                        #
# ------------------------------------------------------------------ #

import random as _random

def _roll_loot(player: dict, monster: dict) -> list[str]:
    """Check monster loot_table, add dropped items to player bag, return messages."""
    loot_table = monster.get("loot_table", [])
    if not loot_table:
        return []
    messages = []
    inventory = player.setdefault("inventory", [])
    for item_id, chance in loot_table:
        if _random.random() < chance:
            item = get_item(item_id)
            if item:
                inventory.append(item_id)
                messages.append(f"💰 **{item['emoji']} {item['name']}** dropped!")
    return messages

# ------------------------------------------------------------------ #
#  Active fight tracker                                                #
# ------------------------------------------------------------------ #
_active_fights: dict[str, dict] = {}


class CombatCog(commands.Cog, name="Combat"):

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    def _key(self, ctx: commands.Context) -> str:
        return f"{ctx.guild.id}:{ctx.author.id}"

    def _get_player(self, ctx: commands.Context) -> dict | None:
        return load_characters().get(self._key(ctx))

    def _save_player(self, ctx: commands.Context, player: dict):
        db = load_characters()
        db[self._key(ctx)] = player
        save_characters(db)

    # ── $search ─────────────────────────────────────────────────────── #
    @commands.command(name="search")
    async def search(self, ctx: commands.Context, *, monster_name: str = ""):
        """Search for a monster to fight. Omit name to list available monsters."""
        key = self._key(ctx)

        if key in _active_fights:
            await ctx.send(
                f"{ctx.author.mention} You're already in a fight! "
                "Finish it first with `$attack` or `$flee`."
            )
            return

        player = self._get_player(ctx)
        if player is None:
            await ctx.send(
                f"{ctx.author.mention} You don't have a character yet. "
                "Use `$create_character` first!"
            )
            return

        if not monster_name:
            names = ", ".join(f"`{n}`" for n in list_monsters())
            await ctx.send(f"{ctx.author.mention} Available monsters: {names}\nUsage: `$search <name>`")
            return

        monster = find_monster(monster_name)
        if monster is None:
            names = ", ".join(f"`{n}`" for n in list_monsters())
            await ctx.send(
                f"{ctx.author.mention} No monster named **{monster_name}** found.\n"
                f"Available: {names}"
            )
            return

        player = migrate(player)
        _active_fights[key] = {
            "monster":        monster,
            "monster_max_hp": monster["HP"],
            "player_max_hp":  player["HP"],
            "player_max_mp":  player["MP"],
            "log": [f"A wild {monster['emoji']} **{monster['name']}** appeared!"],
        }

        fight = _active_fights[key]
        embed = battle_embed(
            ctx.author, player, monster,
            fight["player_max_hp"], fight["player_max_mp"], fight["monster_max_hp"],
            fight["log"],
        )
        embed.description = f"*{monster['description']}*"
        await ctx.send(embed=embed)

    # ── $attack ─────────────────────────────────────────────────────── #
    @commands.command(name="attack")
    async def attack(self, ctx: commands.Context, style: str = ""):
        """Attack the current monster. Styles: melee, ranged, magic"""
        key   = self._key(ctx)
        style = style.lower().strip()

        if style not in ("melee", "ranged", "magic"):
            await ctx.send(
                f"{ctx.author.mention} Choose an attack style: `melee`, `ranged`, or `magic`."
            )
            return

        if key not in _active_fights:
            await ctx.send(
                f"{ctx.author.mention} You're not in a fight. Use `$search <monster>` to find one."
            )
            return

        player = self._get_player(ctx)
        if player is None:
            await ctx.send(f"{ctx.author.mention} Character not found.")
            return

        player = migrate(player)
        fight   = _active_fights[key]
        monster = fight["monster"]
        log     = fight["log"]

        # ── Player attacks ── #
        dmg_bonus = effective_damage_bonus(player)
        if style == "melee":
            dmg, crit = calc_damage(effective_stat(player, "Strength"), monster["Endurance"])
            stat_used, verb = "Strength", "strikes"
        elif style == "ranged":
            dmg, crit = calc_damage(effective_stat(player, "Agility"), monster["Agility"])
            stat_used, verb = "Agility", "shoots"
        else:  # magic
            mp_cost = 5
            if player["MP"] < mp_cost:
                await ctx.send(
                    f"{ctx.author.mention} Not enough MP! "
                    f"You have {player['MP']} but need {mp_cost}."
                )
                return
            player["MP"] -= mp_cost
            dmg, crit = calc_damage(effective_stat(player, "Intelligence"), monster["Willpower"])
            stat_used, verb = "Intelligence", "casts a spell at"

        dmg += dmg_bonus
        monster["HP"] = max(0, monster["HP"] - dmg)
        gear_note = f" (+{dmg_bonus} gear)" if dmg_bonus else ""
        log.append(
            f"⚔️ You {verb} the {monster['name']} for **{dmg}** dmg ({stat_used}{gear_note})."
            + (" ✨ **Critical hit!**" if crit else "")
        )

        # ── Monster dead? ── #
        if monster["HP"] <= 0:
            del _active_fights[key]
            player["HP"] = fight["player_max_hp"]
            player["MP"] = fight["player_max_mp"]
            # Roll loot
            loot_msgs = _roll_loot(player, monster)
            # Award EXP and process level-ups
            exp_msgs = award_exp(player, monster["exp"])
            self._save_player(ctx, player)
            await ctx.send(embed=victory_embed(ctx.author, monster, exp_msgs + loot_msgs))
            return

        # ── Monster retaliates ── #
        m_dmg, m_crit = monster_attack(monster, player)
        armor = effective_armor(player)
        m_dmg_reduced = max(1, m_dmg - armor)
        player["HP"] = max(0, player["HP"] - m_dmg_reduced)
        armor_note = f" (-{armor} armor)" if armor else ""
        log.append(
            f"{monster['emoji']} {monster['name']} {monster['attack_verb']} you for **{m_dmg_reduced}** dmg{armor_note}."
            + (" ✨ **Critical hit!**" if m_crit else "")
        )

        # ── Player dead? ── #
        if player["HP"] <= 0:
            del _active_fights[key]
            player["HP"] = fight["player_max_hp"]
            player["MP"] = fight["player_max_mp"]
            self._save_player(ctx, player)
            await ctx.send(embed=defeat_embed(ctx.author, monster))
            return

        # ── Fight continues ── #
        self._save_player(ctx, player)
        embed = battle_embed(
            ctx.author, player, monster,
            fight["player_max_hp"], fight["player_max_mp"], fight["monster_max_hp"],
            log,
        )
        await ctx.send(embed=embed)

    # ── $flee ───────────────────────────────────────────────────────── #
    @commands.command(name="flee")
    async def flee(self, ctx: commands.Context):
        """Attempt to flee from the current battle."""
        key = self._key(ctx)
 
        if key not in _active_fights:
            await ctx.send(f"{ctx.author.mention} You're not in a fight.")
            return
 
        player  = migrate(self._get_player(ctx))
        fight   = _active_fights[key]
        monster = fight["monster"]
 
        flee_chance = 0.4 + (player["Agility"] - monster["Agility"]) * 0.02
        flee_chance = max(0.1, min(0.9, flee_chance))
 
        if random.random() < flee_chance:
            del _active_fights[key]
            player["HP"] = fight["player_max_hp"]
            player["MP"] = fight["player_max_mp"]
            self._save_player(ctx, player)
            await ctx.send(
                f"{ctx.author.mention} 💨 You successfully fled from the "
                f"{monster['emoji']} **{monster['name']}**! "
                f"❤️ HP restored to {player['HP']}/{fight['player_max_hp']}."
            )
        else:
            m_dmg, m_crit = monster_attack(monster, player)
            player["HP"] = max(0, player["HP"] - m_dmg)
            crit_text = " **Critical hit!**" if m_crit else ""
 
            if player["HP"] <= 0:
                del _active_fights[key]
                player["HP"] = fight["player_max_hp"]
                player["MP"] = fight["player_max_mp"]
                self._save_player(ctx, player)
                await ctx.send(embed=defeat_embed(ctx.author, monster))
                return
 
            self._save_player(ctx, player)
            await ctx.send(
                f"{ctx.author.mention} 😰 You failed to flee! "
                f"The {monster['emoji']} **{monster['name']}** {monster['attack_verb']} "
                f"you for **{m_dmg}** dmg.{crit_text} "
                f"❤️ HP: {player['HP']}/{fight['player_max_hp']}"
            )


async def setup(bot: commands.Bot):
    await bot.add_cog(CombatCog(bot))
