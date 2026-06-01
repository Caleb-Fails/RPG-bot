import discord
from discord.ext import commands
import logging
from dotenv import load_dotenv
import os
import asyncio

load_dotenv()
token = os.getenv('DISCORD_TOKEN')

handler = logging.FileHandler(filename='discord.log', encoding='utf-8', mode='w')

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix='$', intents=intents)

# ------------------------------------------------------------------ #
#  Load cogs                                                           #
# ------------------------------------------------------------------ #
async def load_extensions():
    await bot.load_extension("character")   # character.py must be in the same folder
    await bot.load_extension("combat")      # combat.py must be in the same folder
    await bot.load_extension("equipment")    # equipment.py must be in the same folder

# ------------------------------------------------------------------ #
#  Events                                                              #
# ------------------------------------------------------------------ #
@bot.event
async def on_ready():
    await load_extensions()
    print(f"We are ready to go, {bot.user.name}")

@bot.event
async def on_member_join(member):
    await member.send(f"Welcome to the server {member.name}")

@bot.event
async def on_message(message):
    if message.author == bot.user:
        return

    if "shit" in message.content.lower():
        await message.delete()
        await message.channel.send(f"{message.author.mention} - dont use that word!")

    await bot.process_commands(message)

# ------------------------------------------------------------------ #
#  Built-in commands                                                   #
# ------------------------------------------------------------------ #
@bot.command()
async def hello(ctx):
    await ctx.send(f"Hello {ctx.author.mention}!")

@bot.command()
async def dm(ctx, *, msg):
    await ctx.author.send(f"You said {msg}")

@bot.command()
async def reply(ctx):
    await ctx.reply("This is a reply to your message!")

@bot.command()
async def poll(ctx, *, question):
    embed = discord.Embed(title="New Poll", description=question)
    poll_message = await ctx.send(embed=embed)
    await poll_message.add_reaction("👍")
    await poll_message.add_reaction("👎")



bot.run(token, log_handler=handler, log_level=logging.DEBUG)
