"""Keeps members from chatting in the game channel, except during the discussion breaks.

While a game runs, the channel's "send messages" permissions are switched off for @everyone and for any
role or member that was explicitly allowed to talk there. The bot gets its own permission so it can keep
posting. The original settings are saved in a small file and also in a "restore code" on the lock message, so they
can be put back after a crash, or after a redeploy that wipes the file.

The bot needs the **Manage Permissions** (manage roles) permission in the game channel. Moderators with
Administrator can't be locked out by Discord, so they can still talk.
"""
import json
import logging
import os
import re

import discord

log = logging.getLogger("murdermystery")

PERMS = ("send_messages", "send_messages_in_threads", "create_public_threads", "create_private_threads")
NOTICE = "🔒 **Chat is locked while the game runs.**"     # posted when the lock starts; also how a crash is spotted
REASON = "Murder mystery game"


def state_file():
    return os.path.join(os.getenv("DATA_DIR", "."), "murdermystery_lock.json")


CODE = re.compile(r"restore code: `([^`]+)`")
_MARK = {True: "y", False: "n", None: "-"}
_VALUE = {mark: value for value, mark in _MARK.items()}


def encode(saved, guild):
    """Short text form of the talking permissions, e.g. e=nnnn,r123=y---,m=----"""
    parts = []
    for target, bits in saved.items():
        if target == guild.me:
            key = "m"
        elif target == guild.default_role:
            key = "e"
        else:
            key = f"{'r' if isinstance(target, discord.Role) else 'u'}{target.id}"
        overwrite = _overwrite(bits)
        parts.append(key + "=" + "".join(_MARK[getattr(overwrite, perm)] for perm in PERMS))
    return ",".join(parts)


async def restore_code(channel, code):
    """Put back the talking permissions described by a restore code. Other permissions are left alone."""
    guild = channel.guild
    entries = [part.split("=", 1) for part in code.split(",") if "=" in part]
    entries.sort(key=lambda entry: entry[0] == "m")          # the bot's own comes last
    for key, marks in entries:
        if key == "m":
            target = guild.me
        elif key == "e":
            target = guild.default_role
        else:
            target = (guild.get_role if key[0] == "r" else guild.get_member)(int(key[1:]))
        if target is None:
            continue
        overwrite = channel.overwrites_for(target)
        for perm, mark in zip(PERMS, marks):
            setattr(overwrite, perm, _VALUE[mark])
        await _set(channel, target, overwrite)


def _overwrite(bits):
    allow, deny = bits
    return discord.PermissionOverwrite.from_pair(discord.Permissions(allow), discord.Permissions(deny))


async def _set(channel, target, overwrite):
    """Apply an overwrite, removing the entry entirely when nothing is left in it."""
    await channel.set_permissions(target, overwrite=None if overwrite.is_empty() else overwrite, reason=REASON)


class ChatLock:
    def __init__(self, channel):
        self.channel = channel
        self.saved = {}          # target -> (allow bits, deny bits) as they were before the game
        self.state = "idle"      # idle, locked (members can't talk) or open (discussion break)
        self.failed = False      # True once locking turned out to be impossible
        self.message = None      # the lock notice, which carries the restore code

    def collect(self):
        """Remember the current permissions of everyone the lock will touch."""
        guild = self.channel.guild
        me = guild.me
        wanted = [guild.default_role]
        for target, overwrite in self.channel.overwrites.items():
            if target == me or target == guild.default_role or isinstance(target, discord.Object):
                continue
            if any(getattr(overwrite, perm) is True for perm in PERMS):    # an explicit "allowed to talk"
                wanted.append(target)
        self.saved = {}
        for target in wanted + [me]:
            allow, deny = self.channel.overwrites_for(target).pair()
            self.saved[target] = (allow.value, deny.value)

    def write_state(self):
        data = {
            "channel": self.channel.id,
            "saved": {
                str(target.id): {"kind": "role" if isinstance(target, discord.Role) else "member",
                                 "allow": bits[0], "deny": bits[1]}
                for target, bits in self.saved.items()
            },
        }
        try:
            with open(state_file(), "w", encoding="utf-8") as f:
                json.dump(data, f)
        except OSError:
            log.warning("Could not save the chat lock state")

    async def engage(self):
        """Stop members chatting. Returns False when that isn't possible (the game just carries on)."""
        if self.failed:
            return False
        if self.state == "locked":
            return True
        me = self.channel.guild.me
        try:
            if self.state == "idle":
                if not self.channel.permissions_for(me).manage_roles:
                    raise PermissionError("missing Manage Permissions")
                self.collect()
                self.write_state()
                # Posted before anything changes, so even a crash halfway through can be undone.
                self.message = await self.channel.send(
                    f"{NOTICE} You can talk during the short discussion before each vote.\n"
                    f"-# restore code: `{encode(self.saved, self.channel.guild)}`")
            mine = _overwrite(self.saved[me])
            mine.send_messages = True                      # the bot first, so it can always keep talking
            await _set(self.channel, me, mine)
            for target, bits in self.saved.items():
                if target == me:
                    continue
                overwrite = _overwrite(bits)
                for perm in PERMS:
                    setattr(overwrite, perm, False)
                await _set(self.channel, target, overwrite)
            self.state = "locked"
            return True
        except (discord.HTTPException, PermissionError) as e:
            log.warning("Could not lock the game channel: %s", e)
            self.failed = True
            await self.finish()
            return False

    async def release(self):
        """Put the original permissions back, so members can talk again."""
        if not self.saved:
            return False
        me = self.channel.guild.me
        ok = True
        for target, bits in self.saved.items():
            if target == me:
                continue
            try:
                await _set(self.channel, target, _overwrite(bits))
            except discord.HTTPException as e:
                ok = False
                log.warning("Could not restore permissions for %s: %s", target, e)
        try:
            await _set(self.channel, me, _overwrite(self.saved[me]))
        except (discord.HTTPException, KeyError) as e:
            ok = False
            log.warning("Could not restore the bot's own permissions: %s", e)
        if ok and self.state == "locked":
            self.state = "open"
        return ok

    async def finish(self):
        """End of the game: members can talk freely again, and the saved state is cleared.

        Safe to call however far locking or unlocking got. If restoring fails, the file and the
        lock message are kept so it can be tried again.
        """
        if self.saved and not await self.release():
            return False
        if self.message is not None:
            try:
                await self.message.delete()
            except discord.HTTPException:
                pass
        if self.saved:
            try:
                os.remove(state_file())
            except OSError:
                pass
        self.state, self.saved, self.message = "idle", {}, None
        return True


async def recover(channel, me):
    """Undo a lock left behind by a crash or restart. Returns True if anything was restored.

    Uses the saved file, or else the restore code on the newest lock message. It never guesses:
    with neither, the channel's permissions are left exactly as they are.
    """
    guild = channel.guild
    try:
        with open(state_file(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = None
    notices = []
    async for message in channel.history(limit=200):
        if message.author.id == me.id and message.content.startswith(NOTICE):
            notices.append(message)          # newest first
    if data and data.get("channel") == channel.id:
        for key, entry in data.get("saved", {}).items():
            target = guild.get_role(int(key)) if entry["kind"] == "role" else guild.get_member(int(key))
            if target is None:
                continue
            await _set(channel, target, _overwrite((entry["allow"], entry["deny"])))
        try:
            os.remove(state_file())
        except OSError:
            pass
    else:
        found = next((m for n in notices if (m := CODE.search(n.content))), None)
        if found is None:
            return False
        await restore_code(channel, found.group(1))
    for message in notices:
        try:
            await message.delete()
        except discord.HTTPException:
            pass
    return True
