# Krikbuzz Live — Database Schema

Tables defined in `backend/app/models/entities.py`:

- **`users`**: `id`, `email` (unique, indexed), `name`, `password_hash` (bcrypt), `role` (`fan` | `admin`), `created_at`
- **`matches`**: `id` (`demo`), `title`, `format`, `venue`, `team_a`, `team_b`, `max_overs`, `status`, `current_innings`, `last_seq`, `result_text`, timestamps
- **`innings`**: `id`, `match_id` (FK), `innings_number`, `batting_team`, `bowling_team`, `runs`, `wickets`, `legal_balls`, `extras`, `target`, `status` — `UNIQUE(match_id, innings_number)`
- **`balls`**: `id`, `match_id` (FK), `seq`, `innings`, `over_number`, `ball_number`, `total_runs`, `bat_runs`, `extra_runs`, `extra_type`, `is_legal`, `is_wicket`, `wicket_type`, `dismissed_player`, `striker`, `non_striker`, `bowler`, `event_code`, `commentary`, `created_at` — `UNIQUE(match_id, seq)`, index on `(match_id, innings, over_number)`
- **`ai_commentary`**: `id`, `ball_id` (FK, unique), `match_id`, `seq`, `text`, `provider`, `status`, `created_at`
- **`innings_summaries`**: `id`, `innings_id` (FK, unique), `match_id`, `innings_number`, `highlights_json`, `best_batting`, `best_bowling`, `turning_points`, `provider`, `created_at`
- **`predictions`**: `id`, `match_id`, `user_id`, `innings`, `over_number`, `bucket` (`0-5` | `6-10` | `11+`), `status` (`submitted` | `locked` | `scored`) — `UNIQUE(match_id, user_id, innings, over_number)`
- **`prediction_scores`**: `id`, `prediction_id` (FK, unique), `match_id`, `user_id`, `actual_runs`, `actual_bucket`, `points` (10|3|0), `is_exact`, `scored_at`
- **`chat_messages`**: `id`, `match_id`, `user_id`, `user_name`, `user_role`, `text`, `moderation_status`, `created_at`
- **`audit_logs`**: `id`, `user_id`, `action`, `match_id`, `details`, `created_at`
