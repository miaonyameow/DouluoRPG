from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "game.db"

SCHEMA_DDL = """
-- 1. 多 Agent 模型路由配置
CREATE TABLE IF NOT EXISTS api_profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    role TEXT NOT NULL UNIQUE,
    enabled INTEGER NOT NULL DEFAULT 0,
    base_url TEXT NOT NULL DEFAULT '',
    api_key TEXT NOT NULL DEFAULT '',
    model_name TEXT NOT NULL DEFAULT '',
    extra_params_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS model_presets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    profiles_json TEXT NOT NULL
);

-- 2. 导入筛选后的 SillyTavern Preset
CREATE TABLE IF NOT EXISTS presets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    sampling_params_json TEXT NOT NULL DEFAULT '{}',
    prompts_json TEXT NOT NULL DEFAULT '[]',
    is_active INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 3. 存档主表
CREATE TABLE IF NOT EXISTS saves (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    era TEXT NOT NULL,
    current_date TEXT NOT NULL DEFAULT '斗罗历某年',
    current_location TEXT NOT NULL DEFAULT '',
    scene_summary TEXT NOT NULL DEFAULT '',
    director_intensity TEXT NOT NULL DEFAULT 'medium',
    fog_of_war INTEGER NOT NULL DEFAULT 1,
    active_preset_id INTEGER REFERENCES presets(id),
    current_turn INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 4. 主角表（长设定卡 + 双轨可插拔力量体系）
CREATE TABLE IF NOT EXISTS characters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    save_id INTEGER NOT NULL UNIQUE REFERENCES saves(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    long_lore TEXT NOT NULL DEFAULT '',
    status_tags_json TEXT NOT NULL DEFAULT '[]',
    enable_douluo INTEGER NOT NULL DEFAULT 1,
    douluo_state_json TEXT NOT NULL DEFAULT '{}',
    enable_custom INTEGER NOT NULL DEFAULT 0,
    custom_state_json TEXT NOT NULL DEFAULT '{}',
    inventory_json TEXT NOT NULL DEFAULT '[]'
);

-- 5. NPC 关系与现状表
CREATE TABLE IF NOT EXISTS npcs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    save_id INTEGER NOT NULL REFERENCES saves(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    identity TEXT NOT NULL DEFAULT '',
    power_desc TEXT NOT NULL DEFAULT '',
    affinity INTEGER NOT NULL DEFAULT 0,
    relationship TEXT NOT NULL DEFAULT '初识',
    life_status TEXT NOT NULL DEFAULT 'alive',
    known_by_player INTEGER NOT NULL DEFAULT 1,
    notes TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS pending_checks (
    save_id INTEGER NOT NULL REFERENCES saves(id) ON DELETE CASCADE,
    turn INTEGER NOT NULL, action TEXT NOT NULL, result TEXT NOT NULL,
    PRIMARY KEY (save_id, turn, action)
);

-- 6. 对话历史与回合快照（支持 SL 回溯与单回合重生成）
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    save_id INTEGER NOT NULL REFERENCES saves(id) ON DELETE CASCADE,
    turn_index INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    choices_json TEXT NOT NULL DEFAULT '[]',
    state_snapshot_json TEXT NOT NULL DEFAULT '{}',
    state_status TEXT NOT NULL DEFAULT 'done',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 7. 可编辑前情提要（长剧情压缩记忆）
CREATE TABLE IF NOT EXISTS memory_summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    save_id INTEGER NOT NULL REFERENCES saves(id) ON DELETE CASCADE,
    start_turn INTEGER NOT NULL,
    end_turn INTEGER NOT NULL,
    summary_text TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 8. 三层斗罗世界书
CREATE TABLE IF NOT EXISTS worldbook_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    save_id INTEGER REFERENCES saves(id) ON DELETE CASCADE,
    layer TEXT NOT NULL,
    era_scope TEXT NOT NULL DEFAULT 'all',
    era_visibility TEXT NOT NULL DEFAULT 'public',
    title TEXT NOT NULL,
    keywords_json TEXT NOT NULL DEFAULT '[]',
    content TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    priority INTEGER NOT NULL DEFAULT 100
);

-- 9. 原作关键节点账本（M5 启用）
CREATE TABLE IF NOT EXISTS world_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    save_id INTEGER NOT NULL REFERENCES saves(id) ON DELETE CASCADE,
    era TEXT NOT NULL,
    title TEXT NOT NULL,
    scheduled_time TEXT NOT NULL,
    key_actors_json TEXT NOT NULL DEFAULT '[]',
    prerequisites_json TEXT NOT NULL DEFAULT '[]',
    canon_outcome TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    actual_outcome TEXT NOT NULL DEFAULT ''
);

-- 10. 蝴蝶效应与世界真相账本（M5 启用）
CREATE TABLE IF NOT EXISTS butterfly_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    save_id INTEGER NOT NULL REFERENCES saves(id) ON DELETE CASCADE,
    trigger_turn INTEGER NOT NULL,
    cause TEXT NOT NULL,
    world_truth TEXT NOT NULL,
    rumor_text TEXT NOT NULL DEFAULT '',
    known_by_player INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 11. 剧情导演与活大纲（M5 启用）
CREATE TABLE IF NOT EXISTS director_outlines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    save_id INTEGER NOT NULL UNIQUE REFERENCES saves(id) ON DELETE CASCADE,
    player_goal TEXT NOT NULL DEFAULT '',
    current_arc_title TEXT NOT NULL DEFAULT '',
    arc_beats_json TEXT NOT NULL DEFAULT '[]',
    long_term_threads_json TEXT NOT NULL DEFAULT '[]',
    last_director_cue TEXT NOT NULL DEFAULT '',
    stagnation_counter INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

DEFAULT_ROLES = [
    ("default", 1),
    ("narrator", 0),
    ("state_clerk", 0),
    ("world_director", 0),
    ("danmaku", 0),
]

MIGRATION_TABLES_DDL = """
-- 12. 未来事件预告表（M5 世界推演产出，受战争迷雾遮罩控制）
CREATE TABLE IF NOT EXISTS upcoming_forecasts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    save_id INTEGER NOT NULL REFERENCES saves(id) ON DELETE CASCADE,
    expected_date TEXT NOT NULL,
    location TEXT NOT NULL,
    title TEXT NOT NULL,
    spoiler_detail TEXT NOT NULL,
    revealed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 13. 建卡角色预设表（保存玩家在 4 步建卡向导中的全套配置，支持跨存档一键载入复用）
CREATE TABLE IF NOT EXISTS story_anchors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id INTEGER REFERENCES saves(id) ON DELETE SET NULL,
    source_name TEXT NOT NULL,
    turn INTEGER NOT NULL,
    title TEXT NOT NULL,
    note TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    archive BLOB NOT NULL
);

CREATE TABLE IF NOT EXISTS story_branches (
    save_id INTEGER PRIMARY KEY REFERENCES saves(id) ON DELETE CASCADE,
    anchor_id INTEGER REFERENCES story_anchors(id) ON DELETE SET NULL,
    cover TEXT NOT NULL,
    note TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_story_anchors_source ON story_anchors(source_id);
CREATE INDEX IF NOT EXISTS ix_story_branches_anchor ON story_branches(anchor_id);

CREATE TABLE IF NOT EXISTS settlement_jobs (
    save_id INTEGER PRIMARY KEY REFERENCES saves(id) ON DELETE CASCADE,
    message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    expected INTEGER NOT NULL,
    stages TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS character_presets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    era TEXT NOT NULL DEFAULT 'douluo_1',
    summary TEXT NOT NULL DEFAULT '',
    payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

# (table_name, column_name, column_definition)
COLUMN_MIGRATIONS: list[tuple[str, str, str]] = [
    ("api_profiles", "connection_json", "TEXT NOT NULL DEFAULT '{}'"),
    # saves
    ("saves", "revision", "INTEGER NOT NULL DEFAULT 0"),
    ("saves", "time_of_day", "TEXT NOT NULL DEFAULT '正午'"),
    ("saves", "season", "TEXT NOT NULL DEFAULT '春季'"),
    ("saves", "weather", "TEXT NOT NULL DEFAULT '晴朗'"),
    ("saves", "quests_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("saves", "nearby_locations_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("saves", "faction_dynamics_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("saves", "enable_danmaku", "INTEGER NOT NULL DEFAULT 1"),
    ("saves", "narrative_pov", "TEXT NOT NULL DEFAULT 'second'"),
    ("saves", "writing_style", "TEXT NOT NULL DEFAULT 'douluo_canon'"),
    ("saves", "writing_style_custom", "TEXT NOT NULL DEFAULT ''"),
    ("saves", "opening_pitch", "TEXT NOT NULL DEFAULT ''"),
    ("saves", "rumors_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("saves", "enabled_mods_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("saves", "target_word_count", "TEXT NOT NULL DEFAULT 'standard'"),
    ("saves", "custom_word_min", "INTEGER NOT NULL DEFAULT 1200"),
    ("saves", "custom_word_max", "INTEGER NOT NULL DEFAULT 2000"),
    ("saves", "cot_depth", "TEXT NOT NULL DEFAULT 'deep'"),
    ("saves", "pending_critique_directive", "TEXT NOT NULL DEFAULT ''"),
    ("saves", "divine_watch_enabled", "INTEGER NOT NULL DEFAULT 1"),
    ("saves", "divine_watch_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("saves", "pregame_backstory", "TEXT NOT NULL DEFAULT ''"),
    # characters
    ("characters", "gold_coins", "INTEGER NOT NULL DEFAULT 0"),
    (
        "characters",
        "categorized_inventory_json",
        """TEXT NOT NULL DEFAULT '{"soul_tools":[],"equipment":[],"consumables":[],"tokens":[]}'""",
    ),
    ("characters", "profile_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("characters", "special_talents_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("characters", "avatar_config_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("characters", "soul_bones_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("characters", "mod_states_json", "TEXT NOT NULL DEFAULT '{}'"),
    # Local simulation state. Old saves start without inferred knowledge.
    ("saves", "living_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("saves", "news_queue_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("npcs", "mind_json", "TEXT NOT NULL DEFAULT '{}'"),
    # npcs
    ("npcs", "personality_anchor", "TEXT NOT NULL DEFAULT ''"),
    ("npcs", "affinity_monologue", "TEXT NOT NULL DEFAULT ''"),
    ("npcs", "relations_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("npcs", "appearance_state", "TEXT NOT NULL DEFAULT ''"),
    ("npcs", "is_favorite", "INTEGER NOT NULL DEFAULT 0"),
    ("npcs", "favorite_locked", "INTEGER NOT NULL DEFAULT 0"),
    ("npcs", "current_location", "TEXT NOT NULL DEFAULT ''"),
    ("npcs", "current_activity", "TEXT NOT NULL DEFAULT ''"),
    ("npcs", "activity_updated_at", "TEXT NOT NULL DEFAULT ''"),
    # messages
    ("messages", "opening_snapshot_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("messages", "danmaku_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("messages", "favorite_text", "TEXT NOT NULL DEFAULT ''"),
    ("messages", "check_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("messages", "plans_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("messages", "journal_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("messages", "cot_log", "TEXT NOT NULL DEFAULT ''"),
    # memory_summaries
    ("memory_summaries", "event_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("memory_summaries", "source_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("memory_summaries", "memory_type", "TEXT NOT NULL DEFAULT 'LTM'"),
    ("memory_summaries", "event_date", "TEXT NOT NULL DEFAULT ''"),
    ("memory_summaries", "location", "TEXT NOT NULL DEFAULT ''"),
    # world_events (V0.0.2 granular year/month & major/minor tiers)
    ("world_events", "event_key", "TEXT NOT NULL DEFAULT ''"),
    ("world_events", "event_tier", "TEXT NOT NULL DEFAULT 'major'"),
    ("world_events", "event_year", "INTEGER"),
    ("world_events", "event_month", "INTEGER"),
    ("world_events", "parent_event_key", "TEXT NOT NULL DEFAULT ''"),
    ("world_events", "location", "TEXT NOT NULL DEFAULT ''"),
    ("world_events", "chapter_start_seq", "INTEGER"),
    ("world_events", "chapter_end_seq", "INTEGER"),
]


def _run_migrations(conn: sqlite3.Connection) -> None:
    """Idempotent non-destructive migrations compatible with M1 data/game.db."""
    conn.executescript(MIGRATION_TABLES_DDL)

    existing_cols_cache: dict[str, set[str]] = {}
    for table, col_name, col_def in COLUMN_MIGRATIONS:
        if table not in existing_cols_cache:
            rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
            existing_cols_cache[table] = {row["name"] for row in rows}
        if col_name not in existing_cols_cache[table]:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}")
            existing_cols_cache[table].add(col_name)

    # Save-local optimistic concurrency. No change to existing game data or snapshots.
    # Presentation-only updates (danmaku, snapshot retention) must not cancel a turn.
    conn.execute("CREATE INDEX IF NOT EXISTS ix_messages_save_id ON messages(save_id, id)")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_messages_save_turn ON messages(save_id, turn_index, role)")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_memory_save_type ON memory_summaries(save_id, memory_type)")
    for table in ("characters", "npcs", "messages", "memory_summaries", "worldbook_entries",
                  "world_events", "butterfly_logs", "director_outlines", "upcoming_forecasts"):
        for action in ("INSERT", "UPDATE", "DELETE"):
            ref = "OLD" if action == "DELETE" else "NEW"
            fields = " OF content,state_status" if table == "messages" and action == "UPDATE" else ""
            conn.execute(f"""
                CREATE TRIGGER IF NOT EXISTS rev_{table}_{action} AFTER {action}{fields} ON {table}
                BEGIN UPDATE saves SET revision = revision + 1 WHERE id = {ref}.save_id; END
            """)
    conn.execute("""
        CREATE TRIGGER IF NOT EXISTS rev_living AFTER UPDATE OF living_json ON saves
        WHEN NEW.living_json != OLD.living_json
        BEGIN UPDATE saves SET revision = revision + 1 WHERE id = NEW.id; END
    """)
    conn.execute("""
        CREATE TRIGGER IF NOT EXISTS rev_news_queue AFTER UPDATE OF news_queue_json ON saves
        WHEN NEW.news_queue_json != OLD.news_queue_json
        BEGIN UPDATE saves SET revision = revision + 1 WHERE id = NEW.id; END
    """)
    conn.execute("""
        CREATE TRIGGER IF NOT EXISTS rev_game_state AFTER UPDATE OF
        current_turn, current_date, current_location, time_of_day, season, weather, scene_summary,
        quests_json, nearby_locations_json, faction_dynamics_json, enabled_mods_json, divine_watch_json,
        pending_critique_directive, opening_pitch ON saves
        BEGIN UPDATE saves SET revision = revision + 1 WHERE id = NEW.id; END
    """)


def get_connection(db_path: Path | None = None) -> sqlite3.Connection:
    target = db_path or DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    from app.mods.registry import legacy_mod_facts

    conn.create_function("internal_mod_fact", 1, lambda text: text in legacy_mod_facts())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


@contextmanager
def db_session(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | None = None) -> None:
    with db_session(db_path) as conn:
        conn.executescript(SCHEMA_DDL)
        _run_migrations(conn)
        conn.executemany(
            """
            INSERT OR IGNORE INTO api_profiles (role, enabled, base_url, api_key, model_name, extra_params_json)
            VALUES (?, ?, '', '', '', '{}')
            """,
            DEFAULT_ROLES,
        )
