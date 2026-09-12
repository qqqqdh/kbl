-- 003_audit_triggers.sql
-- Comprehensive audit triggers capturing all box score metric mutations

CREATE TRIGGER IF NOT EXISTS trg_audit_player_box_update
AFTER UPDATE ON player_game_box_scores
FOR EACH ROW
WHEN (
    OLD.points != NEW.points OR
    OLD.minutes_played != NEW.minutes_played OR
    OLD.fgm != NEW.fgm OR OLD.fga != NEW.fga OR
    OLD.fg3m != NEW.fg3m OR OLD.fg3a != NEW.fg3a OR
    OLD.ftm != NEW.ftm OR OLD.fta != NEW.fta OR
    OLD.orb != NEW.orb OR OLD.drb != NEW.drb OR
    OLD.ast != NEW.ast OR OLD.stl != NEW.stl OR
    OLD.blk != NEW.blk OR OLD.tov != NEW.tov OR
    OLD.pf != NEW.pf
)
BEGIN
    INSERT OR REPLACE INTO box_score_record_versions (
        game_id, team_id, player_id, record_version, source_hash,
        raw_payload_path, supersedes_version, is_stale, quality_flags,
        payload_json, collected_at
    ) VALUES (
        OLD.game_id, OLD.team_id, OLD.player_id, NEW.record_version, NEW.source_hash,
        NEW.raw_payload_path, OLD.record_version, 0, 'OFFICIAL_AUDIT_UPDATE',
        json_object(
            'old', json_object('pts', OLD.points, 'min', OLD.minutes_played, 'fgm', OLD.fgm, 'fga', OLD.fga, 'fg3m', OLD.fg3m, 'fg3a', OLD.fg3a, 'ftm', OLD.ftm, 'fta', OLD.fta, 'reb', OLD.trb, 'ast', OLD.ast, 'stl', OLD.stl, 'blk', OLD.blk, 'tov', OLD.tov, 'pf', OLD.pf),
            'new', json_object('pts', NEW.points, 'min', NEW.minutes_played, 'fgm', NEW.fgm, 'fga', NEW.fga, 'fg3m', NEW.fg3m, 'fg3a', NEW.fg3a, 'ftm', NEW.ftm, 'fta', NEW.fta, 'reb', NEW.trb, 'ast', NEW.ast, 'stl', NEW.stl, 'blk', NEW.blk, 'tov', NEW.tov, 'pf', NEW.pf)
        ),
        CURRENT_TIMESTAMP
    );
END;
