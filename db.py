from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import text, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, UniqueConstraint, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(190), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    alias: Mapped[str] = mapped_column(String(30))
    ratos: Mapped[int] = mapped_column(Integer, default=30)
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    is_tester: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    last_pay_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    lang: Mapped[str | None] = mapped_column(String(2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    mail_reminders: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    invite_code: Mapped[str | None] = mapped_column(String(12), unique=True, nullable=True)
    is_guest: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    was_guest: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    adopt_reminders: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    adopt_reminded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    guide_bought_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    guide_closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    invited_by: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    invite_rewarded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    chat_muted: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")


class AuthToken(Base):
    __tablename__ = "auth_tokens"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(8))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    expires_at: Mapped[datetime] = mapped_column(DateTime)


class Pet(Base):
    __tablename__ = "pets"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(30))
    species: Mapped[str] = mapped_column(String(10))
    sex: Mapped[str] = mapped_column(String(1), default="f", server_default="f")
    born_at: Mapped[datetime] = mapped_column(DateTime)
    state: Mapped[str] = mapped_column(String(10), default="ok")
    state_since: Mapped[datetime] = mapped_column(DateTime)
    illness: Mapped[str | None] = mapped_column(String(20), nullable=True)
    ladder_reset_at: Mapped[datetime] = mapped_column(DateTime)
    baseline_at: Mapped[datetime] = mapped_column(DateTime)
    chip_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    vaccine_stage: Mapped[str | None] = mapped_column(String(6), nullable=True)
    vaccine_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    licensed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    affection: Mapped[int] = mapped_column(Integer, default=60, server_default="60")
    affection_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    outbreak_seen: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    accessories: Mapped[str | None] = mapped_column(String(40), nullable=True)
    frozen: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    pause_until: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    pause_ended_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reminded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    groomed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    schooled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    diploma_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Achievement(Base):
    __tablename__ = "achievements"
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"), primary_key=True)
    key: Mapped[str] = mapped_column(String(16), primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime)
    __table_args__ = (Index("achievements_at", "at"),)


class PetQuest(Base):
    __tablename__ = "pet_quests"
    id: Mapped[int] = mapped_column(primary_key=True)
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"), index=True)
    place: Mapped[str] = mapped_column(String(8))
    item: Mapped[str] = mapped_column(String(12))
    qty: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(6), default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime)
    ready_at: Mapped[datetime] = mapped_column(DateTime)
    done_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class PetPoints(Base):
    __tablename__ = "pet_points"
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"), primary_key=True)
    floor: Mapped[str] = mapped_column(String(12), primary_key=True)
    points: Mapped[int] = mapped_column(Integer, default=0)


class PetDailyGoal(Base):
    __tablename__ = "pet_daily_goals"
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[datetime] = mapped_column(DateTime, primary_key=True)
    key: Mapped[str] = mapped_column(String(12), primary_key=True)


class PetDayPoints(Base):
    __tablename__ = "pet_day_points"
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[datetime] = mapped_column(DateTime, primary_key=True)
    floor: Mapped[str] = mapped_column(String(12), primary_key=True)
    points: Mapped[int] = mapped_column(Integer, default=0)


class PetFloor(Base):
    __tablename__ = "pet_floors"
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"), primary_key=True)
    floor: Mapped[str] = mapped_column(String(12), primary_key=True)
    level: Mapped[float] = mapped_column(Float, default=100)
    peak: Mapped[float] = mapped_column(Float, default=100)
    next_day: Mapped[datetime] = mapped_column(DateTime)


class Invitation(Base):
    __tablename__ = "invitations"
    id: Mapped[int] = mapped_column(primary_key=True)
    from_pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"), index=True)
    to_pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime)


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    from_pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"), index=True)
    to_pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(6), default="text")
    body: Mapped[str | None] = mapped_column(String(200), nullable=True)
    hidden: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    at: Mapped[datetime] = mapped_column(DateTime)
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    __table_args__ = (Index("messages_to", "to_pet_id", "at"), Index("messages_at", "at"))


class MessageReport(Base):
    __tablename__ = "message_reports"
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True)
    reporter_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime)


class ChatBlock(Base):
    __tablename__ = "chat_blocks"
    blocker_pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"), primary_key=True)
    blocked_pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"), primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime)


class Meeting(Base):
    __tablename__ = "meetings"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(8))
    from_pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"), index=True)
    to_pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(8), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime)
    done_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class PongGame(Base):
    __tablename__ = "pong_games"
    id: Mapped[int] = mapped_column(primary_key=True)
    from_pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"), index=True)
    to_pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(8), default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime)
    done_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    round: Mapped[int] = mapped_column(Integer, default=1)
    pts_a: Mapped[int] = mapped_column(Integer, default=0)
    pts_b: Mapped[int] = mapped_column(Integer, default=0)
    rounds_a: Mapped[int] = mapped_column(Integer, default=0)
    rounds_b: Mapped[int] = mapped_column(Integer, default=0)
    ball_x: Mapped[float] = mapped_column(Float(53), default=0.5)
    ball_y: Mapped[float] = mapped_column(Float(53), default=0.5)
    vx: Mapped[float] = mapped_column(Float(53), default=0.0)
    vy: Mapped[float] = mapped_column(Float(53), default=0.0)
    pad_a: Mapped[float] = mapped_column(Float(53), default=0.5)
    pad_b: Mapped[float] = mapped_column(Float(53), default=0.5)
    tick_t: Mapped[float] = mapped_column(Float(53), default=0.0)
    freeze_until: Mapped[float] = mapped_column(Float(53), default=0.0)
    last_a: Mapped[float] = mapped_column(Float(53), default=0.0)
    last_b: Mapped[float] = mapped_column(Float(53), default=0.0)
    winner: Mapped[str | None] = mapped_column(String(8), nullable=True)
    walkover: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    counted: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    gain_a: Mapped[int] = mapped_column(Integer, default=0)
    gain_b: Mapped[int] = mapped_column(Integer, default=0)
    ratos_a: Mapped[int] = mapped_column(Integer, default=0)
    ratos_b: Mapped[int] = mapped_column(Integer, default=0)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    text: Mapped[str] = mapped_column(String(200))
    at: Mapped[datetime] = mapped_column(DateTime)
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class PushSub(Base):
    __tablename__ = "push_subs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    endpoint_hash: Mapped[str] = mapped_column(String(64), unique=True)
    endpoint: Mapped[str] = mapped_column(String(1000))
    p256dh: Mapped[str] = mapped_column(String(120))
    auth: Mapped[str] = mapped_column(String(40))
    agent: Mapped[str] = mapped_column(String(120), default="")


class Outbreak(Base):
    __tablename__ = "outbreaks"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))
    starts_at: Mapped[datetime] = mapped_column(DateTime, index=True)


class Act(Base):
    __tablename__ = "acts"
    id: Mapped[int] = mapped_column(primary_key=True)
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"))
    need: Mapped[str] = mapped_column(String(10))
    at: Mapped[datetime] = mapped_column(DateTime)
    excess: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (Index("acts_pet_at", "pet_id", "at"),)


class Event(Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(primary_key=True)
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"))
    at: Mapped[datetime] = mapped_column(DateTime)
    kind: Mapped[str] = mapped_column(String(12))
    text: Mapped[str] = mapped_column(String(200))
    __table_args__ = (Index("events_pet_at", "pet_id", "at"),)


class UsageDay(Base):
    __tablename__ = "usage_day"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    day: Mapped[date] = mapped_column(Date)
    visible_s: Mapped[int] = mapped_column(Integer, default=0)
    sessions: Mapped[int] = mapped_column(Integer, default=1)
    first_at: Mapped[datetime] = mapped_column(DateTime)
    last_at: Mapped[datetime] = mapped_column(DateTime)
    longest_s: Mapped[int] = mapped_column(Integer, default=0)
    cur_visible_s: Mapped[int] = mapped_column(Integer, default=0)
    warned: Mapped[bool] = mapped_column(Boolean, default=False)
    __table_args__ = (UniqueConstraint("user_id", "day", name="usage_user_day"),)


class ActivityLog(Base):
    __tablename__ = "activity_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    at: Mapped[datetime] = mapped_column(DateTime, index=True)
    kind: Mapped[str] = mapped_column(String(60))
    tag: Mapped[str | None] = mapped_column(String(16), nullable=True)
    is_action: Mapped[bool] = mapped_column(Boolean, default=True)
    ratos_in: Mapped[int] = mapped_column(Integer, default=0)
    ratos_out: Mapped[int] = mapped_column(Integer, default=0)


class SchoolSkill(Base):
    __tablename__ = "school_skills"
    pet_id: Mapped[int] = mapped_column(ForeignKey("pets.id", ondelete="CASCADE"), primary_key=True)
    skill: Mapped[str] = mapped_column(String(10), primary_key=True)
    passes: Mapped[int] = mapped_column(Integer, default=0)
    learned_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class Pantry(Base):
    __tablename__ = "pantry"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    item: Mapped[str] = mapped_column(String(32), primary_key=True)
    qty: Mapped[int] = mapped_column(Integer, default=0)


class Kv(Base):
    __tablename__ = "kv"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[str] = mapped_column(String(200))


def make_engine(url: str):
    engine = create_engine(url, pool_pre_ping=True, pool_recycle=3600)
    with engine.begin() as conn:
        if conn.execute(text("SHOW TABLES LIKE 'pet_floors'")).first() and not conn.execute(text("SHOW COLUMNS FROM pet_floors LIKE 'peak'")).first():
            conn.execute(text("DROP TABLE pet_floors"))
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        moved: dict[int, int] = {}
        for pid, pts in conn.execute(text("SELECT pet_id, points FROM pet_points WHERE floor IN ('belonging', 'recognition')")).all():
            moved[pid] = moved.get(pid, 0) + pts
        for pid, pts in moved.items():
            conn.execute(text("INSERT INTO pet_points (pet_id, floor, points) VALUES (:p, 'mind', :n) ON DUPLICATE KEY UPDATE points = points + :n"), {"p": pid, "n": pts})
        conn.execute(text("DELETE FROM pet_points WHERE floor IN ('belonging', 'recognition', 'physio', 'safety')"))
        if not conn.execute(text("SELECT 1 FROM kv WHERE `key` = 'train_backfill'")).first():
            earned: dict[int, int] = {}
            for pid, n in conn.execute(text("SELECT pet_id, COUNT(*) FROM school_skills WHERE learned_at IS NOT NULL GROUP BY pet_id")).all():
                earned[pid] = 2 * n
            for (pid,) in conn.execute(text("SELECT id FROM pets WHERE diploma_at IS NOT NULL")).all():
                earned[pid] = earned.get(pid, 0) + 4
            for pid, pts in earned.items():
                conn.execute(text("INSERT INTO pet_points (pet_id, floor, points) VALUES (:p, 'train', :n) ON DUPLICATE KEY UPDATE points = points + :n"), {"p": pid, "n": pts})
            conn.execute(text("INSERT INTO kv (`key`, value) VALUES ('train_backfill', '1')"))
    with engine.begin() as conn:
        if not conn.execute(text("SHOW COLUMNS FROM users LIKE 'is_admin'")).first():
            conn.execute(text("ALTER TABLE users ADD COLUMN is_admin TINYINT(1) NOT NULL DEFAULT 0"))
            conn.execute(text("ALTER TABLE users ADD COLUMN last_pay_at DATETIME NULL"))
        if not conn.execute(text("SHOW COLUMNS FROM pets LIKE 'sex'")).first():
            conn.execute(text("ALTER TABLE pets ADD COLUMN sex VARCHAR(1) NOT NULL DEFAULT 'f'"))
        if not conn.execute(text("SHOW COLUMNS FROM pets LIKE 'chip_at'")).first():
            for col in ("chip_at DATETIME NULL", "vaccine_stage VARCHAR(6) NULL", "vaccine_at DATETIME NULL", "licensed_at DATETIME NULL", "outbreak_seen INT NOT NULL DEFAULT 0"):
                conn.execute(text("ALTER TABLE pets ADD COLUMN " + col))
        if not conn.execute(text("SHOW COLUMNS FROM pets LIKE 'accessories'")).first():
            conn.execute(text("ALTER TABLE pets ADD COLUMN accessories VARCHAR(40) NULL"))
        if not conn.execute(text("SHOW COLUMNS FROM users LIKE 'is_tester'")).first():
            conn.execute(text("ALTER TABLE users ADD COLUMN is_tester TINYINT(1) NOT NULL DEFAULT 0"))
        if not conn.execute(text("SHOW COLUMNS FROM users LIKE 'lang'")).first():
            conn.execute(text("ALTER TABLE users ADD COLUMN lang VARCHAR(2) NULL"))
        if not conn.execute(text("SHOW COLUMNS FROM users LIKE 'last_seen_at'")).first():
            conn.execute(text("ALTER TABLE users ADD COLUMN last_seen_at DATETIME NULL"))
        if not conn.execute(text("SHOW COLUMNS FROM users LIKE 'email_verified_at'")).first():
            conn.execute(text("ALTER TABLE users ADD COLUMN email_verified_at DATETIME NULL"))
            conn.execute(text("UPDATE users SET email_verified_at = created_at"))
        if not conn.execute(text("SHOW COLUMNS FROM users LIKE 'is_system'")).first():
            conn.execute(text("ALTER TABLE users ADD COLUMN is_system TINYINT(1) NOT NULL DEFAULT 0"))
        if not conn.execute(text("SHOW COLUMNS FROM pets LIKE 'frozen'")).first():
            conn.execute(text("ALTER TABLE pets ADD COLUMN frozen TINYINT(1) NOT NULL DEFAULT 0"))
            conn.execute(text("UPDATE pets SET frozen = 1 WHERE user_id IN (SELECT id FROM users WHERE email = 'protectora@system.invalid')"))
        if not conn.execute(text("SHOW COLUMNS FROM pets LIKE 'pause_until'")).first():
            conn.execute(text("ALTER TABLE pets ADD COLUMN pause_until DATETIME NULL, ADD COLUMN pause_ended_at DATETIME NULL"))
        if not conn.execute(text("SHOW COLUMNS FROM pets LIKE 'schooled_at'")).first():
            conn.execute(text("ALTER TABLE pets ADD COLUMN schooled_at DATETIME NULL, ADD COLUMN diploma_at DATETIME NULL"))
        if not conn.execute(text("SHOW COLUMNS FROM pets LIKE 'groomed_at'")).first():
            conn.execute(text("ALTER TABLE pets ADD COLUMN groomed_at DATETIME NULL"))
        if not conn.execute(text("SHOW COLUMNS FROM pets LIKE 'reminded_at'")).first():
            conn.execute(text("ALTER TABLE pets ADD COLUMN reminded_at DATETIME NULL"))
        if not conn.execute(text("SHOW COLUMNS FROM users LIKE 'mail_reminders'")).first():
            conn.execute(text("ALTER TABLE users ADD COLUMN mail_reminders TINYINT(1) NOT NULL DEFAULT 1"))
        if not conn.execute(text("SHOW COLUMNS FROM users LIKE 'invite_code'")).first():
            conn.execute(text("ALTER TABLE users ADD COLUMN invite_code VARCHAR(12) NULL, ADD COLUMN invited_by INT NULL, ADD COLUMN invite_rewarded_at DATETIME NULL"))
            conn.execute(text("CREATE UNIQUE INDEX ix_users_invite_code ON users (invite_code)"))
            conn.execute(text("CREATE INDEX ix_users_invited_by ON users (invited_by)"))
        if not conn.execute(text("SHOW COLUMNS FROM users LIKE 'is_guest'")).first():
            conn.execute(text("ALTER TABLE users ADD COLUMN is_guest TINYINT(1) NOT NULL DEFAULT 0"))
        if not conn.execute(text("SHOW COLUMNS FROM users LIKE 'adopt_reminders'")).first():
            conn.execute(text("ALTER TABLE users ADD COLUMN adopt_reminders INT NOT NULL DEFAULT 0, ADD COLUMN adopt_reminded_at DATETIME NULL"))
            conn.execute(text("UPDATE users SET adopt_reminders = 2"))
        if not conn.execute(text("SHOW COLUMNS FROM users LIKE 'guide_closed_at'")).first():
            conn.execute(text("ALTER TABLE users ADD COLUMN guide_bought_at DATETIME NULL, ADD COLUMN guide_closed_at DATETIME NULL"))
            conn.execute(text("UPDATE users SET guide_closed_at = created_at"))
        if not conn.execute(text("SHOW COLUMNS FROM pets LIKE 'affection'")).first():
            conn.execute(text("ALTER TABLE pets ADD COLUMN affection INT NOT NULL DEFAULT 60"))
            conn.execute(text("ALTER TABLE pets ADD COLUMN affection_at DATETIME NULL"))
        if not conn.execute(text("SHOW COLUMNS FROM users LIKE 'was_guest'")).first():
            conn.execute(text("ALTER TABLE users ADD COLUMN was_guest TINYINT(1) NOT NULL DEFAULT 0"))
        if not conn.execute(text("SHOW COLUMNS FROM users LIKE 'chat_muted'")).first():
            conn.execute(text("ALTER TABLE users ADD COLUMN chat_muted TINYINT(1) NOT NULL DEFAULT 0"))
        if not conn.execute(text("SHOW INDEX FROM activity_log WHERE Key_name = 'ix_activity_log_at'")).first():
            conn.execute(text("CREATE INDEX ix_activity_log_at ON activity_log (at)"))
    return engine


def make_session_factory(engine):
    return sessionmaker(engine, expire_on_commit=False)
