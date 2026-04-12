import discord
from discord.ext import commands, tasks
import os
import json
from datetime import datetime, timedelta, timezone

# ── Config ──────────────────────────────────────────
TOKEN = os.environ['DISCORD_TOKEN']
CHECKIN_CHANNEL = os.environ.get('CHANNEL_NAME', 'daily-practice-and-challenge')
REMINDER_HOUR = 1   # 1am UTC = 9pm ET

DATA_FILE = 'checkins.json'

# ── Setup ────────────────────────────────────────────
intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix='!', intents=intents)

# ── Data helpers ──────────────────────────────────────
def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, 'r') as f:
            return json.load(f)
    return {}

def save_data(data):
    with open(DATA_FILE, 'w') as f:
        json.dump(data, f, indent=2)

# ── Welcome DM ───────────────────────────────────────
@bot.event
async def on_member_join(member):
    try:
        await member.send(
            f"Hey {member.display_name}! 🌱 Welcome to Oaken!\n"
            f"You just joined the 7-Day Speaking Challenge community.\n\n"
            f"Here's how to start:\n"
            f"1️⃣ Open the app → https://challenge.oakenspeak.com/\n"
            f"2️⃣ Pick your forest companion (Fern 🦊 Bramble 🐰 Willow 🦉 Maple 🦌 Hazel 🦔)\n"
            f"3️⃣ Speak for 30-60 sec on today's prompt, save the recording\n"
            f"4️⃣ Drop your Achievement card, completion message, and recording in 💬daily-practice-and-challenge\n\n"
            f"Complete all 7 → earn a gift card 🎁"
        )
        print(f"✅ Welcome DM sent to {member.display_name}")
    except discord.Forbidden:
        print(f"⚠️ Could not DM {member.display_name} (DMs disabled)")

# ── Track check-ins when someone posts in #daily-challenge ──
@bot.event
async def on_message(message):
    if message.author.bot:
        return

    if isinstance(message.channel, discord.TextChannel) and message.channel.name == CHECKIN_CHANNEL:
        data = load_data()
        uid = str(message.author.id)
        now = datetime.now(timezone.utc).isoformat()

        if uid not in data:
            data[uid] = {'name': message.author.display_name, 'checkins': [], 'reminded': False}

        data[uid]['checkins'].append(now)
        data[uid]['last_checkin'] = now
        data[uid]['reminded'] = False  # reset reminder flag
        data[uid]['name'] = message.author.display_name
        save_data(data)
        print(f"📌 Logged check-in for {message.author.display_name}")

    await bot.process_commands(message)

# ── Daily reminder: runs every hour, checks at REMINDER_HOUR UTC ──
@tasks.loop(hours=1)
async def daily_reminder():
    now = datetime.now(timezone.utc)
    if now.hour != REMINDER_HOUR:
        return

    data = load_data()
    reminded_count = 0

    for uid, info in data.items():
        if info.get('reminded'):
            continue  # already sent reminder this cycle

        last = info.get('last_checkin')
        if not last:
            continue

        last_dt = datetime.fromisoformat(last)
        hours_since = (now - last_dt).total_seconds() / 3600

        # Remind if 25-48 hours since last check-in (missed one day)
        if 25 <= hours_since <= 48:
            try:
                user = await bot.fetch_user(int(uid))
                day_count = len(info.get('checkins', []))
                await user.send(
                    f"Hey {info['name']}! 🌿\n\n"
                    f"Your forest companion misses you — you're on Day {day_count} of the Oaken challenge!\n\n"
                    f"Just 30 seconds today. That's all.\n"
                    f"👉 https://challenge.oakenspeak.com/\n\n"
                    f"Post your card in 💬daily-practice-and-challenge when you're done 🌱"
                )
                data[uid]['reminded'] = True
                reminded_count += 1
                print(f"💌 Reminder sent to {info['name']}")
            except Exception as e:
                print(f"⚠️ Could not remind {info['name']}: {e}")

    save_data(data)
    print(f"✅ Daily reminder check done — sent {reminded_count} DMs")

@daily_reminder.before_loop
async def before_reminder():
    await bot.wait_until_ready()

# ── Admin commands ─────────────────────────────────────
@bot.command(name='stats')
@commands.has_permissions(administrator=True)
async def stats(ctx):
    """Shows check-in stats for all users"""
    data = load_data()
    if not data:
        await ctx.send("No check-ins yet!")
        return

    lines = ["**📊 Check-in Stats**\n"]
    for uid, info in data.items():
        count = len(info.get('checkins', []))
        last = info.get('last_checkin', 'Never')[:10]
        lines.append(f"• {info['name']}: {count}/7 days | Last: {last}")

    await ctx.send('\n'.join(lines))

@bot.command(name='nudge')
@commands.has_permissions(administrator=True)
async def nudge(ctx, member: discord.Member):
    """Manually DM a reminder to a specific user: !nudge @username"""
    try:
        data = load_data()
        uid = str(member.id)
        day_count = len(data.get(uid, {}).get('checkins', []))
        await member.send(
            f"Hey {member.display_name}! 🌱\n\n"
            f"Roxanne from Oaken here — just checking in!\n"
            f"You're on Day {day_count} of the challenge. Your companion is waiting 🦊\n\n"
            f"👉 https://challenge.oakenspeak.com/\n\n"
            f"How's it going? Drop your card in 💬daily-practice-and-challenge!"
        )
        await ctx.send(f"✅ Nudge sent to {member.display_name}!")
    except Exception as e:
        await ctx.send(f"❌ Could not DM {member.display_name}: {e}")

@bot.command(name='test_reminder')
@commands.has_permissions(administrator=True)
async def test_reminder(ctx, member: discord.Member):
    """Send a test reminder DM to a specific user: !test_reminder @username"""
    try:
        data = load_data()
        uid = str(member.id)
        day_count = len(data.get(uid, {}).get('checkins', []))
        await member.send(
            f"Hey {member.display_name}! 🌿\n\n"
            f"Your forest companion misses you — you're on Day {day_count} of the Oaken challenge!\n\n"
            f"Just 30 seconds today. That's all.\n"
            f"👉 https://challenge.oakenspeak.com/\n\n"
            f"Post your card in 💬daily-practice-and-challenge when you're done 🌱"
        )
        await ctx.send(f"✅ Test reminder sent to {member.display_name}!")
    except Exception as e:
        await ctx.send(f"❌ Could not DM {member.display_name}: {e}")

@bot.event
async def on_ready():
    daily_reminder.start()
    print(f"🌳 Oaken Forest Keeper is online as {bot.user}")

bot.run(TOKEN)
