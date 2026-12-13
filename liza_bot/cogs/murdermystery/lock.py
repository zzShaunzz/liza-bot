"""Keeps members from chatting in the game channel, except during the discussion breaks.

While a game runs, the channel's "send messages" permissions are switched off for @everyone and for any
role or member that was explicitly allowed to talk there. The bot gets its own permission so it can keep
posting. The original permissions are saved (and written to a small file) so they can always be put back,
even after a crash or a restart.

The bot needs the **Manage Permissions** (manage roles) permission in the game channel. Moderators with
Administrator can't be locked out by Discord, so they can still talk.
"""
import json
import logging
import os

import discord

log = logging.getLogger("murdermystery")

PERMS = ("send_messages", "send_messages_in_threads", "create_public_threads", "create_private_threads")
NOTICE = "🔒 **Chat is locked while the game runs.**"     # posted when the lock starts; also how a crash is spotted
REASON = "Murder mystery game"


def state_file():
    return os.path.join(os.getenv("DATA_DIR", "."), "murdermystery_lock.json")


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
            await self.release()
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
        """End of the game: members can talk freely again, and the saved state is cleared."""
        if self.state == "locked":
            await self.release()
        if self.state != "idle" or self.saved:
            try:
                os.remove(state_file())
            except OSError:
                pass
        self.state = "idle"
        self.saved = {}


async def recover(channel, force=False):
    """Undo a lock a crashed or restarted bot left behind. Returns True if anything was changed.

    Uses the saved file when there is one. Otherwise, only when force is set, it clears the talking
    restrictions the lock adds to @everyone.
    """
    guild = channel.guild
    try:
        with open(state_file(), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = None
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
        return True
    if force:
        overwrite = channel.overwrites_for(guild.default_role)
        for perm in PERMS:
            setattr(overwrite, perm, None)
        await _set(channel, guild.default_role, overwrite)
        return True
    return False
