"""Server-wide leaderboard, saved in a small database file so it survives restarts."""
import sqlite3


class Scores:
    def __init__(self, path="leaderboard.db"):
        self.db = sqlite3.connect(path)
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS scores ("
            "guild INTEGER, user INTEGER, correct INTEGER, votes INTEGER, games INTEGER,"
            "PRIMARY KEY (guild, user))"
        )
        self.db.commit()

    def add_game(self, guild, results):
        """results: {user_id: (correct_votes, total_votes)}"""
        with self.db:
            for user, (correct, votes) in results.items():
                self.db.execute(
                    "INSERT INTO scores VALUES (?, ?, ?, ?, 1) ON CONFLICT(guild, user) DO UPDATE SET "
                    "correct = correct + excluded.correct, votes = votes + excluded.votes, games = games + 1",
                    (guild, user, correct, votes),
                )

    def top(self, guild, limit=10):
        """[(user_id, points, total_votes, games)], best first."""
        return self.db.execute(
            "SELECT user, correct, votes, games FROM scores WHERE guild = ? "
            "ORDER BY correct DESC, CAST(correct AS REAL) / votes DESC LIMIT ?",
            (guild, limit),
        ).fetchall()
