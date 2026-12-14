"""Server-wide leaderboard, saved in a small database file.

If the file is lost (a redeploy without a volume), it is rebuilt from the game stats in the channel.
"""
import json
import sqlite3
import time


class Scores:
    def __init__(self, path="leaderboard.db"):
        self.db = sqlite3.connect(path)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS scores ("
            "guild INTEGER, user INTEGER, correct INTEGER, votes INTEGER, games INTEGER,"
            "PRIMARY KEY (guild, user))"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS logs ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, guild INTEGER, ended REAL, outcome TEXT, transcript TEXT)"
        )
        self.db.commit()

    def save_log(self, guild, outcome, transcript, when=None):
        text = json.dumps(transcript)
        with self.db:
            if not self.db.execute("SELECT 1 FROM logs WHERE guild = ? AND transcript = ?", (guild, text)).fetchone():
                self.db.execute("INSERT INTO logs (guild, ended, outcome, transcript) VALUES (?, ?, ?, ?)",
                                (guild, when or time.time(), outcome, text))

    def recent_logs(self, guild, limit=25):
        """[(number, ended, outcome)], newest first."""
        return self.db.execute(
            "SELECT id, ended, outcome FROM logs WHERE guild = ? ORDER BY ended DESC LIMIT ?", (guild, limit)
        ).fetchall()

    def log(self, guild, number):
        row = self.db.execute("SELECT transcript FROM logs WHERE guild = ? AND id = ?", (guild, number)).fetchone()
        return json.loads(row[0]) if row else []

    def add_game(self, guild, results):
        """results: {user_id: (correct_votes, total_votes)}"""
        with self.db:
            for user, (correct, votes) in results.items():
                self.db.execute(
                    "INSERT INTO scores VALUES (?, ?, ?, ?, 1) ON CONFLICT(guild, user) DO UPDATE SET "
                    "correct = correct + excluded.correct, votes = votes + excluded.votes, games = games + 1",
                    (guild, user, correct, votes),
                )

    def has_scores(self, guild):
        return self.db.execute("SELECT 1 FROM scores WHERE guild = ? LIMIT 1", (guild,)).fetchone() is not None

    def top(self, guild, limit=10):
        """[(user_id, points, total_votes, games)], best first."""
        return self.db.execute(
            "SELECT user, correct, votes, games FROM scores WHERE guild = ? "
            "ORDER BY correct DESC, CAST(correct AS REAL) / votes DESC LIMIT ?",
            (guild, limit),
        ).fetchall()
