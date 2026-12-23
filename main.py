# region Setup
import discord
from discord.ext import commands, tasks
from discord import app_commands
import aiohttp
import motor.motor_asyncio
from keep_alive import keep_alive
import os
from datetime import datetime
import random
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("BOT_TOKEN")
MONGO_URI = os.getenv("MONGO_URI")
TORN_API_KEY = os.getenv("API_KEY")
# endregion

# region Globals
WAR_QUOTES = [
    '"The supreme art of war is to subdue the enemy without fighting." ~ Sun Tzu',
    '"In war, there is no substitute for victory." ~ Douglas MacArthur',
    '"To be prepared for war is one of the most effective means of preserving peace." ~ George Washington',
    '"Only the dead have seen the end of war." ~ Plato',
    '"All warfare is based on deception." ~ Sun Tzu',
    '"War is what happens when language fails." ~ Margaret Atwood',
    '"Mankind must put an end to war before war puts an end to mankind." ~ John F. Kennedy',
    '"I know not with what weapons World War III will be fought, but World War IV will be fought with sticks and stones." ~ Albert Einstein',
    '"Let him who desires peace prepare for war." ~ Vegetius',
    '"War does not determine who is right - only who is left." ~ Bertrand Russell',
    '"There is no flag large enough to cover the shame of killing innocent people." ~ Howard Zinn',
    '"A soldier will fight long and hard for a bit of colored ribbon." ~ Napoleon Bonaparte',
    '"In peace, sons bury their fathers. In war, fathers bury their sons." ~ Herodotus',
    '"The true soldier fights not because he hates what is in front of him, but because he loves what is behind him." ~ G.K. Chesterton',
    '"It is well that war is so terrible, otherwise we should grow too fond of it." ~ Robert E. Lee',
    '"Older men declare war. But it is the youth that must fight and die." ~ Herbert Hoover',
    '"If we don\'t end war, war will end us." ~ H.G. Wells',
    '"War is peace. Freedom is slavery. Ignorance is strength." ~ George Orwell',
    '"The object of war is not to die for your country but to make the other bastard die for his." ~ George S. Patton',
    '"Peace cannot be kept by force; it can only be achieved by understanding." ~ Albert Einstein',
    '"Wars may be fought with weapons, but they are won by men." ~ George S. Patton'
]

id_mapping = {
    '3390827': 470649318580158477, #Frydag
    '4160283': 945029469775757412, #Kal
    '4154808': 1300383789348032522, #Halfway
    '1016908': 680241134756429890, #Threetimes
    '2182598': 160199241959079938, #Dmin
    '2639261': 402969384542273536, #Spiggy
    '3885932': 1444327086830391346, #Dave
    '2968955': 1074956435127013426, #Kruder
    '2427000': 651936602007797762, #Dauner
    '4225452': 1516551338215866570, #Kit
    '1426475': 531071651132211224 #Msi
}
# endregion

# region Active War
class WarBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=discord.Intents.default())
        self.db_client = motor.motor_asyncio.AsyncIOMotorClient(MONGO_URI)
        self.db = self.db_client["TornWarTracker"]
        
        self.war_col = self.db["War"]
        self.profiles_col = self.db["War_Profiles"]
        self.archives_col = self.db["Historical_Wars"]
        self.archived_profiles_col = self.db["Historical_Profiles"]
        self.hosp_bool_col = self.db["Hosp_Bool"]
        self.active_war_id = None
        
        self.enemy_profiles_col = self.db["Enemy_Profile"]
        self.archived_enemy_stats_col = self.db["Historical_Enemy_Stats"]
        self.factions_col = self.db["Factions"]
        self.hosp_notified = {}

        self.active_war_id = None

    async def setup_hook(self):
        await self.tree.sync()
        self.war_manager_loop.start()

    @tasks.loop(seconds=60)
    async def war_manager_loop(self):
        async with aiohttp.ClientSession() as session:
            active_war_doc = await self.war_col.find_one({"status": "active"})
            last_timestamp = active_war_doc.get("last_attack_timestamp", 0) if active_war_doc else 0
            
            url = f"https://api.torn.com/faction/?selections=basic,rankedwars,attacks&key={TORN_API_KEY}"
            if last_timestamp > 0:
                url = f"https://api.torn.com/faction/?selections=basic,rankedwars,attacks&from={last_timestamp}&key={TORN_API_KEY}"

            async with session.get(url) as response:
                if response.status == 200:
                    data = await response.json()
                    
                    ranked_wars = data.get("rankedwars", {})
                    
                    war_id = None
                    war_data = None
                    for w_id, w_info in ranked_wars.items():
                        if w_info.get("war", {}).get("end") == 0:
                            war_id = w_id
                            war_data = w_info
                            break
                    
                    if war_data:
                        factions = war_data.get("factions", {})
                        
                        my_faction_id = str(data.get("ID"))
                        enemy_faction_id = [fid for fid in factions.keys() if fid != my_faction_id][0]
                        enemy_name = factions[enemy_faction_id].get("name", "Unknown").replace(" ", "_")
                        
                        home_member_count = len(data.get("members", {}))
                        
                        start_timestamp = war_data.get("war", {}).get("start", 0)
                        start_date = datetime.fromtimestamp(start_timestamp).strftime('%Y_%m_%d')
                        war_stamp = f"{enemy_name}_{start_date}"

                        enemy_leader = "Unknown"
                        enemy_co = "Unknown"
                        enemy_members = {}
                        enemy_url = f"https://api.torn.com/faction/{enemy_faction_id}?selections=basic&key={TORN_API_KEY}"
                        
                        async with session.get(enemy_url) as enemy_response:
                            if enemy_response.status == 200:
                                enemy_data = await enemy_response.json()
                                enemy_leader = str(enemy_data.get("leader", "Unknown"))
                                enemy_co = str(enemy_data.get("co-leader", "Unknown"))
                                enemy_members = enemy_data.get("members", {})
                                
                        enemy_member_count = len(enemy_members)
                        
                        if not active_war_doc:
                            if self.active_war_id != war_id:
                                self.active_war_id = war_id
                                channel = self.get_channel(1552388895872917554)
                                if channel:
                                    await channel.send(
                                        f"⚔️ **WAR IS UPON US!** ⚔️\n"
                                        f"Sharpen thy blades! The siege between **{data.get('name', 'Home Faction')}** and **{enemy_name.replace('_', ' ')}** commences <t:{start_timestamp}:R>!\n\n"
                                        f"**The Muster Roll:**\n"
                                        f"🛡️ **{data.get('name', 'Home Faction')}**: {home_member_count} warriors\n"
                                        f"🩸 **{enemy_name.replace('_', ' ')}**: {enemy_member_count} warriors"
                                    )

                            enemy_leader = "Unknown"
                            enemy_co = "Unknown"
                            enemy_members = {}
                            enemy_url = f"https://api.torn.com/faction/{enemy_faction_id}?selections=basic&key={TORN_API_KEY}"
                            async with session.get(enemy_url) as enemy_response:
                                if enemy_response.status == 200:
                                    enemy_data = await enemy_response.json()
                                    enemy_leader = str(enemy_data.get("leader", "Unknown"))
                                    enemy_co = str(enemy_data.get("co-leader", "Unknown"))
                                    enemy_members = enemy_data.get("members", {})

                            war_memo = {
                                "_id": war_stamp,
                                "status": "active",
                                "enemy_name": enemy_name,
                                "enemy_id": enemy_faction_id,
                                "start_time": start_timestamp,
                                "end_time": None,
                                "home_member_count": home_member_count,
                                "enemy_member_count": enemy_member_count,
                                "rank_and_division": "Unknown",
                                "home_score": 0,
                                "enemy_score": 0,
                                "winner": None,
                                "total_attacks": 0,
                                "mvp": None,
                                "caches_earned": [],
                                "last_attack_timestamp": start_timestamp
                            }
                            await self.war_col.insert_one(war_memo)
                            active_war_doc = war_memo
                            last_timestamp = start_timestamp

                            home_faction_doc = {
                                "_id": f"{war_stamp}_2",
                                "war_stamp": war_stamp,
                                "status": "home",
                                "name": data.get("name", "Unknown"),
                                "count": home_member_count,
                                "leader": str(data.get("leader", "Unknown")), 
                                "co": str(data.get("co-leader", "Unknown"))
                            }
                            
                            for i, (mem_id, mem_info) in enumerate(data.get("members", {}).items(), 1):
                                home_faction_doc[f"member{i}"] = f"{mem_info.get('name')} - {mem_info.get('level')}"

                            enemy_faction_doc = {
                                "_id": f"{war_stamp}_1",
                                "war_stamp": war_stamp,
                                "status": "enemy",
                                "name": enemy_name,
                                "count": enemy_member_count,
                                "leader": enemy_leader,
                                "co": enemy_co
                            }
                            
                            for i, (mem_id, mem_info) in enumerate(enemy_members.items(), 1):
                                enemy_faction_doc[f"member{i}"] = f"{mem_info.get('name')} - {mem_info.get('level')}"

                            await self.factions_col.insert_many([home_faction_doc, enemy_faction_doc])
                            
                            members = data.get("members", {})
                            home_profiles = []
                            for member_id, member_info in members.items():
                                profile = {
                                    "_id": f"{war_stamp}_{member_id}",
                                    "war_stamp": war_stamp,
                                    "player_id": member_id,
                                    "name": member_info.get("name"),
                                    "level": member_info.get("level"),
                                    "attacks_won": 0,
                                    "attacks_lost": 0,
                                    "defends_won": 0,
                                    "defends_lost": 0,
                                    "rp_gained_inside": 0.0,
                                    "rp_lost": 0.0,
                                    "inside_hits": 0,
                                    "outside_hits": 0,
                                    "rp_gained_outside": 0.0
                                }
                                home_profiles.append(profile)
                                
                            if home_profiles:
                                await self.profiles_col.insert_many(home_profiles)

                            enemy_profiles = []
                            for member_id, member_info in enemy_members.items():
                                enemy_profile = {
                                    "_id": f"{war_stamp}_{member_id}",
                                    "war_stamp": war_stamp,
                                    "player_id": member_id,
                                    "name": member_info.get("name"),
                                    "level": member_info.get("level"),
                                    "attack": 0,
                                    "defend": 0,
                                    "rp": 0.0
                                }
                                enemy_profiles.append(enemy_profile)
                                
                            if enemy_profiles:
                                await self.enemy_profiles_col.insert_many(enemy_profiles)
                        
                        else:
                            home_score = factions.get(my_faction_id, {}).get("score", 0)
                            enemy_score = factions.get(enemy_faction_id, {}).get("score", 0)
                            await self.war_col.update_one(
                                {"_id": active_war_doc["_id"]},
                                {"$set": {"home_score": home_score, "enemy_score": enemy_score}}
                            )
                        
                        attacks_data = data.get("attacks", {})
                        if not hasattr(self, "processed_attacks"):
                            self.processed_attacks = set()

                        max_ts = last_timestamp

                        for attack_id, attack_info in attacks_data.items():
                            if attack_id in self.processed_attacks:
                                continue
                                
                            self.processed_attacks.add(attack_id)
                            
                            current_ts = attack_info.get("timestamp_ended", 0)
                            if current_ts > max_ts:
                                max_ts = current_ts

                            attacker_id = str(attack_info.get("attacker_id"))
                            defender_id = str(attack_info.get("defender_id"))
                            attacker_faction = str(attack_info.get("attacker_faction"))
                            defender_faction = str(attack_info.get("defender_faction"))
                            result = attack_info.get("result")
                            respect = attack_info.get("respect_gain", 0.0)

                            is_home_attacker = attacker_faction == my_faction_id
                            is_enemy_attacker = attacker_faction == enemy_faction_id
                            is_home_defender = defender_faction == my_faction_id
                            is_enemy_defender = defender_faction == enemy_faction_id

                            win_results = ["Hospitalized", "Mugged", "Leave", "Assist", "Looted", "Arrested", "Special"]

                            if is_home_attacker:
                                if is_enemy_defender:
                                    if result in win_results:
                                        await self.profiles_col.update_one(
                                            {"_id": f"{war_stamp}_{attacker_id}"},
                                            {"$inc": {"attacks_won": 1, "rp_gained_inside": respect, "inside_hits": 1}}
                                        )
                                        await self.enemy_profiles_col.update_one(
                                            {"_id": f"{war_stamp}_{defender_id}"},
                                            {"$inc": {"defends_lost": 1, "rp_lost": respect}}
                                        )
                                    elif result in ["Lost", "Stalemate", "Escape"]:
                                        await self.profiles_col.update_one(
                                            {"_id": f"{war_stamp}_{attacker_id}"},
                                            {"$inc": {"attacks_lost": 1, "inside_hits": 1}}
                                        )
                                        await self.enemy_profiles_col.update_one(
                                            {"_id": f"{war_stamp}_{defender_id}"},
                                            {"$inc": {"defends_won": 1}}
                                        )
                                else:
                                    if result in win_results:
                                        await self.profiles_col.update_one(
                                            {"_id": f"{war_stamp}_{attacker_id}"},
                                            {"$inc": {"attacks_won": 1, "rp_gained_outside": respect, "outside_hits": 1}}
                                        )
                                    elif result in ["Lost", "Stalemate", "Escape"]:
                                        await self.profiles_col.update_one(
                                            {"_id": f"{war_stamp}_{attacker_id}"},
                                            {"$inc": {"attacks_lost": 1, "outside_hits": 1}}
                                        )

                            elif is_enemy_attacker:
                                if is_home_defender:
                                    if result in win_results:
                                        await self.enemy_profiles_col.update_one(
                                            {"_id": f"{war_stamp}_{attacker_id}"},
                                            {"$inc": {"attacks_won": 1, "rp_gained_inside": respect, "inside_hits": 1}}
                                        )
                                        await self.profiles_col.update_one(
                                            {"_id": f"{war_stamp}_{defender_id}"},
                                            {"$inc": {"defends_lost": 1, "rp_lost": respect}}
                                        )
                                    elif result in ["Lost", "Stalemate", "Escape"]:
                                        await self.enemy_profiles_col.update_one(
                                            {"_id": f"{war_stamp}_{attacker_id}"},
                                            {"$inc": {"attacks_lost": 1, "inside_hits": 1}}
                                        )
                                        await self.profiles_col.update_one(
                                            {"_id": f"{war_stamp}_{defender_id}"},
                                            {"$inc": {"defends_won": 1}}
                                        )
                                else:
                                    if result in win_results:
                                        await self.enemy_profiles_col.update_one(
                                            {"_id": f"{war_stamp}_{attacker_id}"},
                                            {"$inc": {"attacks_won": 1, "rp_gained_outside": respect, "outside_hits": 1}}
                                        )
                                    elif result in ["Lost", "Stalemate", "Escape"]:
                                        await self.enemy_profiles_col.update_one(
                                            {"_id": f"{war_stamp}_{attacker_id}"},
                                            {"$inc": {"attacks_lost": 1, "outside_hits": 1}}
                                        )

                        if active_war_doc and max_ts > last_timestamp:
                            await self.war_col.update_one(
                                {"_id": active_war_doc["_id"]},
                                {"$set": {"last_attack_timestamp": max_ts + 1}}
                            )

                        hosp_doc = await self.hosp_bool_col.find_one({})
                        if hosp_doc and hosp_doc.get("Bool") is True:
                            await self.check_hospital_timers(data.get("members", {}), 1552388895872917554, id_mapping)

                    elif not war_data and active_war_doc:
                        war_stamp = active_war_doc["_id"]
                        
                        await self.war_col.update_one(
                            {"_id": war_stamp}, 
                            {"$set": {
                                "status": "archived", 
                                "end_time": datetime.now().timestamp()
                            }}
                        )
                        
                        finished_war = await self.war_col.find_one({"_id": war_stamp})
                        await self.archives_col.insert_one(finished_war)
                        await self.war_col.delete_one({"_id": war_stamp})
                        
                        profiles_cursor = self.profiles_col.find({"war_stamp": war_stamp})
                        async for profile in profiles_cursor:
                            await self.archived_profiles_col.insert_one(profile)
                        await self.profiles_col.delete_many({"war_stamp": war_stamp})

                        enemy_profiles_db = await self.enemy_profiles_col.find({}).to_list(length=None)
                        if enemy_profiles_db:
                            total_enemy_hits = sum(ep.get("attacks_won", 0) + ep.get("attacks_lost", 0) for ep in enemy_profiles_db)
                            most_enemy_hits_p = max(enemy_profiles_db, key=lambda ep: ep.get("attacks_won", 0) + ep.get("attacks_lost", 0), default={})
                            most_enemy_rp_p = max(enemy_profiles_db, key=lambda ep: ep.get("rp_gained_inside", 0) + ep.get("rp_gained_outside", 0), default={})
                            
                            enemy_stat_doc = {
                                "_id": war_stamp,
                                "war_stamp": war_stamp,
                                "total_hits": total_enemy_hits,
                                "most_hits": most_enemy_hits_p.get("name", "N/A"),
                                "most_rp": most_enemy_rp_p.get("name", "N/A")
                            }
                            await self.archived_enemy_stats_col.insert_one(enemy_stat_doc)
                            await self.enemy_profiles_col.delete_many({})

    async def check_hospital_timers(self, members_data, channel_id, id_mapping):
        import time
        current_time = time.time()
        
        for member_id, member_info in members_data.items():
            status = member_info.get("status", {})
            state = status.get("state", "")
            
            if state == "Hospital":
                until = status.get("until", 0)
                time_left = until - current_time
                
                if member_id not in self.hosp_notified:
                    self.hosp_notified[member_id] = {"10m": False, "5m": False}
                    
                discord_id = id_mapping.get(int(member_id)) or id_mapping.get(str(member_id))
                
                if 0 < time_left <= 600 and not self.hosp_notified[member_id]["10m"]:
                    self.hosp_notified[member_id]["10m"] = True
                    if discord_id:
                        user = self.get_user(discord_id)
                        if not user:
                            try:
                                user = await self.fetch_user(discord_id)
                            except:
                                pass
                        if user:
                            try:
                                await user.send("Hold fast, warrior! Thy wounds are nearly bound. Thou hast but 10 minutes until thy return to the battlefield.")
                            except:
                                pass
                                
                if 0 < time_left <= 300 and not self.hosp_notified[member_id]["5m"]:
                    self.hosp_notified[member_id]["5m"] = True
                    channel = self.get_channel(channel_id)
                    if channel and discord_id:
                        await channel.send(f"🚨 Hear ye! <@{discord_id}> is about to bleed! Stand ready!")
                        
            else:
                if member_id in self.hosp_notified:
                    del self.hosp_notified[member_id]

bot = WarBot()
# endregion

# region Present Conflict UI
class CurrentGenericBackView(discord.ui.View):
    def __init__(self, war_stamp):
        super().__init__(timeout=180)
        self.war_stamp = war_stamp

    @discord.ui.button(label="Turn Back", style=discord.ButtonStyle.secondary)
    async def back_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content=f"**Scroll of Details:** {self.war_stamp}", view=CurrentWarDetailsMenuView(self.war_stamp))

class CurrentFactionChoiceView(discord.ui.View):
    def __init__(self, war_stamp):
        super().__init__(timeout=180)
        self.war_stamp = war_stamp

    @discord.ui.button(label="Home Faction", style=discord.ButtonStyle.primary)
    async def home_fac_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        doc = await bot.factions_col.find_one({"war_stamp": self.war_stamp, "status": "home"})
        if doc:
            content = f"**Home Faction**\nTitle: {doc.get('name')}\nBrethren: {doc.get('count')}\nLeader: {doc.get('leader')}\nCo-Leader: {doc.get('co')}\n\n**Roster:**\n"
            roster = []
            for i in range(1, doc.get('count', 0) + 1):
                mem_key = f"member{i}"
                if mem_key in doc:
                    roster.append(doc[mem_key])
            
            roster_text = ", ".join(roster)
            if len(roster_text) > 1700:
                roster_text = roster_text[:1700] + " ... [Truncated]"
            content += roster_text
        else:
            content = "Alas, such records cannot be found."
        await interaction.response.edit_message(content=content, view=CurrentGenericBackView(self.war_stamp))

    @discord.ui.button(label="Enemy Faction", style=discord.ButtonStyle.danger)
    async def enemy_fac_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        doc = await bot.factions_col.find_one({"war_stamp": self.war_stamp, "status": "enemy"})
        if doc:
            content = f"**Enemy Faction**\nTitle: {doc.get('name')}\nBrethren: {doc.get('count')}\nLeader: {doc.get('leader')}\nCo-Leader: {doc.get('co')}\n\n**Roster:**\n"
            roster = []
            for i in range(1, doc.get('count', 0) + 1):
                mem_key = f"member{i}"
                if mem_key in doc:
                    roster.append(doc[mem_key])
            
            roster_text = ", ".join(roster)
            if len(roster_text) > 1700:
                roster_text = roster_text[:1700] + " ... [Truncated]"
            content += roster_text
        else:
            content = "Alas, such records cannot be found."
        await interaction.response.edit_message(content=content, view=CurrentGenericBackView(self.war_stamp))
        
    @discord.ui.button(label="Turn Back", style=discord.ButtonStyle.secondary)
    async def back_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content=f"**Scroll of Details:** {self.war_stamp}", view=CurrentWarDetailsMenuView(self.war_stamp))

class CurrentMemberSelect(discord.ui.Select):
    def __init__(self, profiles, war_stamp):
        self.war_stamp = war_stamp
        self.profiles_map = {p["player_id"]: p for p in profiles}
        options = [
            discord.SelectOption(label=p["name"], value=p["player_id"])
            for p in profiles[:25]
        ]
        super().__init__(placeholder="Choose a warrior...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        player_id = self.values[0]
        p = self.profiles_map[player_id]
        stats_text = (
            f"**Name:** {p.get('name')}\n"
            f"**Level:** {p.get('level')}\n"
            f"**Victories in Attack:** {p.get('attacks_won')}\n"
            f"**Victories in Defense:** {p.get('defends_won')}\n"
            f"**Honor Gained (Inside):** {p.get('rp_gained_inside')}\n"
            f"**Outside Strikes:** {p.get('outside_hits')}"
        )
        await interaction.response.edit_message(content=stats_text, view=CurrentGenericBackView(self.war_stamp))

class CurrentMemberSelectView(discord.ui.View):
    def __init__(self, profiles, war_stamp):
        super().__init__(timeout=180)
        self.war_stamp = war_stamp
        self.add_item(CurrentMemberSelect(profiles, war_stamp))

    @discord.ui.button(label="Turn Back", style=discord.ButtonStyle.secondary, row=1)
    async def back_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content=f"**Scroll of Details:** {self.war_stamp}", view=CurrentWarDetailsMenuView(self.war_stamp))

class CurrentWarDetailsMenuView(discord.ui.View):
    def __init__(self, war_stamp):
        super().__init__(timeout=180)
        self.war_stamp = war_stamp

    @discord.ui.button(label="Brethren", style=discord.ButtonStyle.primary)
    async def members_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        profiles = await bot.profiles_col.find({"war_stamp": self.war_stamp}).to_list(length=100)
        if not profiles:
            await interaction.response.send_message("Alas, no brethren found within.", ephemeral=True)
            return
        await interaction.response.edit_message(content="Pray, select a warrior:", view=CurrentMemberSelectView(profiles, self.war_stamp))

    @discord.ui.button(label="Tallies", style=discord.ButtonStyle.primary)
    async def stats_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        profiles = await bot.profiles_col.find({"war_stamp": self.war_stamp}).to_list(length=100)
        war_doc = await bot.war_col.find_one({"_id": self.war_stamp})
        
        if not profiles:
            await interaction.response.send_message("Alas, no records exist here.", ephemeral=True)
            return
            
        total_hits = sum(p.get("inside_hits", 0) + p.get("outside_hits", 0) for p in profiles)
        most_hits_p = max(profiles, key=lambda p: p.get("inside_hits", 0) + p.get("outside_hits", 0), default={})
        most_rp_p = max(profiles, key=lambda p: p.get("rp_gained_inside", 0) + p.get("rp_gained_outside", 0), default={})
        most_outside_p = max(profiles, key=lambda p: p.get("outside_hits", 0), default={})
        
        home_score = war_doc.get("home_score", 0) if war_doc else 0
        enemy_score = war_doc.get("enemy_score", 0) if war_doc else 0

        content = (
            f"**Live Tallies for {self.war_stamp}**\n"
            f"Score: {home_score} / {enemy_score}\n"
            f"Total Strikes Landed: {total_hits}\n"
            f"Most Strikes: {most_hits_p.get('name', 'N/A')}\n"
            f"Most Honor Won: {most_rp_p.get('name', 'N/A')}\n"
            f"Most Outside Strikes: {most_outside_p.get('name', 'N/A')}"
        )
        await interaction.response.edit_message(content=content, view=CurrentGenericBackView(self.war_stamp))

    @discord.ui.button(label="Foe's Tallies", style=discord.ButtonStyle.primary)
    async def enemy_stats_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        enemy_profiles = await bot.enemy_profiles_col.find({"war_stamp": self.war_stamp}).to_list(length=100)
        if not enemy_profiles:
            await interaction.response.send_message("No tallies for the foe hath been found for this conflict.", ephemeral=True)
            return
            
        total_enemy_hits = sum(ep.get("attacks_won", 0) + ep.get("attacks_lost", 0) for ep in enemy_profiles)
        most_enemy_hits_p = max(enemy_profiles, key=lambda ep: ep.get("attacks_won", 0) + ep.get("attacks_lost", 0), default={})
        most_enemy_rp_p = max(enemy_profiles, key=lambda ep: ep.get("rp_gained_inside", 0) + ep.get("rp_gained_outside", 0), default={})
        
        content = (
            f"**Live Foe's Tallies**\n"
            f"Total Strikes: {total_enemy_hits}\n"
            f"Most Strikes: {most_enemy_hits_p.get('name', 'N/A')}\n"
            f"Most Honor: {most_enemy_rp_p.get('name', 'N/A')}"
        )
        await interaction.response.edit_message(content=content, view=CurrentGenericBackView(self.war_stamp))

    @discord.ui.button(label="Faction Scrolls", style=discord.ButtonStyle.primary)
    async def factions_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="Choose thy faction's scroll to inspect:", view=CurrentFactionChoiceView(self.war_stamp))

    @discord.ui.button(label="Return", style=discord.ButtonStyle.danger)
    async def home_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="**The Grand Ledger**", view=MainDashboardView())
# endregion

# region Archives UI
class GenericBackView(discord.ui.View):
    def __init__(self, war_stamp):
        super().__init__(timeout=180)
        self.war_stamp = war_stamp

    @discord.ui.button(label="Turn Back", style=discord.ButtonStyle.secondary)
    async def back_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content=f"**Scroll of Details:** {self.war_stamp}", view=ArchiveDetailsMenuView(self.war_stamp))

class FactionChoiceView(discord.ui.View):
    def __init__(self, war_stamp):
        super().__init__(timeout=180)
        self.war_stamp = war_stamp

    @discord.ui.button(label="Home Faction", style=discord.ButtonStyle.primary)
    async def home_fac_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        doc = await bot.factions_col.find_one({"war_stamp": self.war_stamp, "status": "home"})
        if doc:
            content = f"**Home Faction**\nTitle: {doc.get('name')}\nBrethren: {doc.get('count')}\nLeader: {doc.get('leader')}\nCo-Leader: {doc.get('co')}\n\n**Roster:**\n"
            roster = []
            for i in range(1, doc.get('count', 0) + 1):
                mem_key = f"member{i}"
                if mem_key in doc:
                    roster.append(doc[mem_key])
            
            roster_text = ", ".join(roster)
            if len(roster_text) > 1700:
                roster_text = roster_text[:1700] + " ... [Truncated]"
            content += roster_text
        else:
            content = "Alas, such records cannot be found."
        await interaction.response.edit_message(content=content, view=GenericBackView(self.war_stamp))

    @discord.ui.button(label="Enemy Faction", style=discord.ButtonStyle.danger)
    async def enemy_fac_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        doc = await bot.factions_col.find_one({"war_stamp": self.war_stamp, "status": "enemy"})
        if doc:
            content = f"**Enemy Faction**\nTitle: {doc.get('name')}\nBrethren: {doc.get('count')}\nLeader: {doc.get('leader')}\nCo-Leader: {doc.get('co')}\n\n**Roster:**\n"
            roster = []
            for i in range(1, doc.get('count', 0) + 1):
                mem_key = f"member{i}"
                if mem_key in doc:
                    roster.append(doc[mem_key])
            
            roster_text = ", ".join(roster)
            if len(roster_text) > 1700:
                roster_text = roster_text[:1700] + " ... [Truncated]"
            content += roster_text
        else:
            content = "Alas, such records cannot be found."
        await interaction.response.edit_message(content=content, view=GenericBackView(self.war_stamp))
        
    @discord.ui.button(label="Turn Back", style=discord.ButtonStyle.secondary)
    async def back_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content=f"**Scroll of Details:** {self.war_stamp}", view=ArchiveDetailsMenuView(self.war_stamp))

class ArchiveMemberSelect(discord.ui.Select):
    def __init__(self, profiles, war_stamp):
        self.war_stamp = war_stamp
        self.profiles_map = {p["player_id"]: p for p in profiles}
        options = [
            discord.SelectOption(label=p["name"], value=p["player_id"])
            for p in profiles[:25]
        ]
        super().__init__(placeholder="Choose a warrior...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        player_id = self.values[0]
        p = self.profiles_map[player_id]
        stats_text = (
            f"**Name:** {p.get('name')}\n"
            f"**Level:** {p.get('level')}\n"
            f"**Victories in Attack:** {p.get('attacks_won')}\n"
            f"**Victories in Defense:** {p.get('defends_won')}\n"
            f"**Honor Gained (Inside):** {p.get('rp_gained_inside')}\n"
            f"**Outside Strikes:** {p.get('outside_hits')}"
        )
        await interaction.response.edit_message(content=stats_text, view=GenericBackView(self.war_stamp))

class ArchiveMemberSelectView(discord.ui.View):
    def __init__(self, profiles, war_stamp):
        super().__init__(timeout=180)
        self.war_stamp = war_stamp
        self.add_item(ArchiveMemberSelect(profiles, war_stamp))

    @discord.ui.button(label="Turn Back", style=discord.ButtonStyle.secondary, row=1)
    async def back_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content=f"**Scroll of Details:** {self.war_stamp}", view=ArchiveDetailsMenuView(self.war_stamp))

class ArchiveDetailsMenuView(discord.ui.View):
    def __init__(self, war_stamp):
        super().__init__(timeout=180)
        self.war_stamp = war_stamp

    @discord.ui.button(label="Brethren", style=discord.ButtonStyle.primary)
    async def members_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        profiles = await bot.archived_profiles_col.find({"war_stamp": self.war_stamp}).to_list(length=100)
        if not profiles:
            await interaction.response.send_message("Alas, no brethren found within.", ephemeral=True)
            return
        await interaction.response.edit_message(content="Pray, select a warrior:", view=ArchiveMemberSelectView(profiles, self.war_stamp))

    @discord.ui.button(label="Tallies", style=discord.ButtonStyle.primary)
    async def stats_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        profiles = await bot.archived_profiles_col.find({"war_stamp": self.war_stamp}).to_list(length=100)
        war_doc = await bot.archives_col.find_one({"_id": self.war_stamp})
        
        if not profiles:
            await interaction.response.send_message("Alas, no records exist here.", ephemeral=True)
            return
            
        total_hits = sum(p.get("inside_hits", 0) + p.get("outside_hits", 0) for p in profiles)
        most_hits_p = max(profiles, key=lambda p: p.get("inside_hits", 0) + p.get("outside_hits", 0), default={})
        most_rp_p = max(profiles, key=lambda p: p.get("rp_gained_inside", 0) + p.get("rp_gained_outside", 0), default={})
        most_outside_p = max(profiles, key=lambda p: p.get("outside_hits", 0), default={})
        
        ending_score = war_doc.get("ending_score", "Unknown") if war_doc else "Unknown"

        content = (
            f"**Tallies for {self.war_stamp}**\n"
            f"Final Score: {ending_score}\n"
            f"Total Strikes Landed: {total_hits}\n"
            f"Most Strikes: {most_hits_p.get('name', 'N/A')}\n"
            f"Most Honor Won: {most_rp_p.get('name', 'N/A')}\n"
            f"Most Outside Strikes: {most_outside_p.get('name', 'N/A')}"
        )
        await interaction.response.edit_message(content=content, view=GenericBackView(self.war_stamp))

    @discord.ui.button(label="Foe's Tallies", style=discord.ButtonStyle.primary)
    async def enemy_stats_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        enemy_stat = await bot.archived_enemy_stats_col.find_one({"war_stamp": self.war_stamp})
        if not enemy_stat:
            await interaction.response.send_message("No tallies for the foe hath been found for this conflict.", ephemeral=True)
            return
        content = (
            f"**Foe's Tallies**\n"
            f"Total Strikes: {enemy_stat.get('total_hits')}\n"
            f"Most Strikes: {enemy_stat.get('most_hits')}\n"
            f"Most Honor: {enemy_stat.get('most_rp')}"
        )
        await interaction.response.edit_message(content=content, view=GenericBackView(self.war_stamp))

    @discord.ui.button(label="Faction Scrolls", style=discord.ButtonStyle.primary)
    async def factions_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="Choose thy faction's scroll to inspect:", view=FactionChoiceView(self.war_stamp))

    @discord.ui.button(label="Return", style=discord.ButtonStyle.danger)
    async def home_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="**The Grand Ledger**", view=MainDashboardView())

class WarReportView(discord.ui.View):
    def __init__(self, war_stamp, war_doc):
        super().__init__(timeout=180)
        self.war_stamp = war_stamp
        self.war_doc = war_doc

    @discord.ui.button(label="Peruse Details", style=discord.ButtonStyle.primary)
    async def details_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content=f"**Scroll of Details:** {self.war_stamp}", view=ArchiveDetailsMenuView(self.war_stamp))
        
    @discord.ui.button(label="Return", style=discord.ButtonStyle.danger)
    async def home_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="**The Grand Ledger**", view=MainDashboardView())

class ArchiveSelect(discord.ui.Select):
    def __init__(self, archives):
        options = [
            discord.SelectOption(label=str(doc["_id"]), description="Ancient War Scroll", emoji="📜")
            for doc in archives
        ]
        super().__init__(placeholder="Choose a conflict to peruse...", min_values=1, max_values=1, options=options)

    async def callback(self, interaction: discord.Interaction):
        selected_val = self.values[0]
        war_doc = await bot.archives_col.find_one({"_id": selected_val})
        
        report_text = f"**Chronicle of War: {selected_val}**\nFoe: {war_doc.get('enemy_name')}\nVictor: {war_doc.get('victor', 'N/A')}\nChampion (MVP): {war_doc.get('mvp', 'N/A')}"
        
        await interaction.response.edit_message(content=report_text, view=WarReportView(selected_val, war_doc))

class ArchiveSelectView(discord.ui.View):
    def __init__(self, archives):
        super().__init__(timeout=180)
        self.add_item(ArchiveSelect(archives))
        
    @discord.ui.button(label="Return", style=discord.ButtonStyle.danger, row=1)
    async def home_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="**The Grand Ledger**", view=MainDashboardView())
# endregion

# region Secret Santa
async def run_secret_santa():
    """Fetch current faction members, draw a single random gifting circle and DM each giver privately.
    Pairings are never stored or logged anywhere, so only each giver ever learns their own recipient."""
    url = f"https://api.torn.com/faction/?selections=basic&key={TORN_API_KEY}"
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as response:
            if response.status != 200:
                return None, "The Torn API did not answer our summons. Try again anon."
            data = await response.json()

    if "error" in data:
        return None, f"The Torn API refused us: {data['error'].get('error', 'Unknown error')}"

    members = data.get("members", {})
    participants = []
    unlinked = []
    for member_id, member_info in members.items():
        name = member_info.get("name", f"[{member_id}]")
        discord_id = id_mapping.get(str(member_id))
        if discord_id:
            participants.append({"torn_id": str(member_id), "name": name, "discord_id": discord_id})
        else:
            unlinked.append(name)

    if len(participants) < 2:
        return None, "At least two faction members with linked Discord accounts are required for a Secret Santa."

    # Shuffle and have each person gift the next in line: one big circle, nobody draws themselves.
    random.SystemRandom().shuffle(participants)
    failed = []
    for i, giver in enumerate(participants):
        receiver = participants[(i + 1) % len(participants)]
        user = bot.get_user(giver["discord_id"])
        try:
            if not user:
                user = await bot.fetch_user(giver["discord_id"])
            await user.send(
                "🎅 **Ho ho ho! The Secret Santa lots hath been drawn!** 🎁\n\n"
                f"Thou art charged with bestowing a gift upon **{receiver['name']}** "
                f"([{receiver['torn_id']}](https://www.torn.com/profiles.php?XID={receiver['torn_id']})).\n\n"
                "Keep thy charge secret, lest the magic be undone! 🤫"
            )
        except Exception:
            failed.append(giver["name"])

    summary = f"🎄 **Secret Santa drawn!** {len(participants) - len(failed)} of {len(participants)} participants hath received their charge by private message."
    if failed:
        summary += f"\n⚠️ Could not deliver to: {', '.join(failed)} (their DMs may be closed). Their recipients will go without a Santa unless the draw is redone."
    if unlinked:
        summary += f"\nℹ️ Excluded (no linked Discord account): {', '.join(unlinked)}"
    return True, summary

class SecretSantaConfirmView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=180)

    @discord.ui.button(label="Draw the Lots", style=discord.ButtonStyle.success, emoji="🎁")
    async def confirm_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="🎅 Drawing lots and dispatching ravens... Please wait.", view=None)
        _, message = await run_secret_santa()
        await interaction.edit_original_response(content=message, view=MainDashboardView())

    @discord.ui.button(label="Return", style=discord.ButtonStyle.danger)
    async def home_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="**The Grand Ledger**", view=MainDashboardView())
# endregion

# region Main UI & Commands
class MainDashboardView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None) 

    @discord.ui.button(label="Present Conflict", style=discord.ButtonStyle.primary, custom_id="btn_current", emoji="⚔️")
    async def current_war_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        active_war = await bot.war_col.find_one({"status": "active"})
        if not active_war:
            await interaction.response.send_message("Alas, no active ranked conflict is presently etched within the database.", ephemeral=True)
            return
            
        await interaction.response.edit_message(content=f"Unveiling the present conflict interface for: **{str(active_war['_id'])}**", view=CurrentWarDetailsMenuView(str(active_war['_id'])))

    @discord.ui.button(label="Archives of War", style=discord.ButtonStyle.secondary, custom_id="btn_archives", emoji="📚")
    async def archives_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        archives = await bot.archives_col.find().sort("end_time", -1).limit(25).to_list(length=25)
        if not archives:
            await interaction.response.send_message("The grand archives lie barren. No historical conflicts hath been recorded.", ephemeral=True)
            return
            
        view = ArchiveSelectView(archives)
        await interaction.response.edit_message(content="Pray, choose a historical parchment from the dropdown below:", view=view)

    @discord.ui.button(label="Secret Santa", style=discord.ButtonStyle.success, custom_id="btn_secret_santa", emoji="🎅")
    async def secret_santa_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(
            content=(
                "🎅 **Secret Santa**\n"
                "This shall assign every faction member with a linked Discord account a random person to gift, "
                "and send each their charge by private message. Nobody (not even thee) shall see the pairings.\n\n"
                "⚠️ Drawing again later shall create entirely new pairings. Proceed?"
            ),
            view=SecretSantaConfirmView()
        )

@bot.tree.command(name="call", description="Summon the grand ledger of war")
async def call_command(interaction: discord.Interaction):
    await interaction.response.send_message(
        "**The Grand Ledger**\nHail and well met! How might I serve thy query this day?", 
        view=MainDashboardView(),
        ephemeral=True
    )

@bot.tree.command(name="help", description="Seek wisdom on the archivist's purpose and decrees")
async def help_command(interaction: discord.Interaction):
    quote = random.choice(WAR_QUOTES)
    
    response = (
        f"*{quote}*\n\n"
        "**Faction War Archivist**\n"
        "I am an automated ledger crafted to silently track, record, and preserve our faction's ranked conflicts. "
        "I gaze upon the Torn API and safely chronicle every strike, parry, and shift in respect within the grand database.\n\n"
        "**Available Decrees:**\n"
        "**`/call`** - Wakens me to unfold the interactive ledger for live conflicts or to draw forth ancient scrolls.\n"
        "**`/help`** - Unfurls this informative parchment."
    )
    
    await interaction.response.send_message(response)

keep_alive()
bot.run(TOKEN)
# endregion