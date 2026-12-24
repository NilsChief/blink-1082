-- Blink-1082 database for MariaDB 10.11 or newer.
--
-- 1. Change the password in the CREATE USER line below.
-- 2. Run as a MariaDB administrator:
--      mariadb -h YOUR_DB_HOST -u root -p < database/001_create_database.sql
--
-- Safe to run again: it never drops tables or data.
-- All DATETIME values are stored in UTC.

CREATE DATABASE IF NOT EXISTS blink1082
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

-- '%' lets the app connect from any address. To be stricter, replace it (in both
-- lines) with the address of the server that runs the container.
CREATE USER IF NOT EXISTS 'blink1082'@'%' IDENTIFIED BY 'change-me';
GRANT SELECT, INSERT, UPDATE, DELETE ON blink1082.* TO 'blink1082'@'%';

USE blink1082;

CREATE TABLE IF NOT EXISTS schema_version (
  version     INT UNSIGNED NOT NULL PRIMARY KEY,
  applied_at  DATETIME     NOT NULL DEFAULT UTC_TIMESTAMP()
) ENGINE=InnoDB;

-- Signs and how to reach them.
CREATE TABLE IF NOT EXISTS signs (
  id               INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  name             VARCHAR(100) NOT NULL,
  model            VARCHAR(50)  NOT NULL DEFAULT '213C',
  connection_type  ENUM('network','serial','simulator') NOT NULL DEFAULT 'network',
  host             VARCHAR(255) NULL COMMENT 'IP address or host name, for network signs',
  port             SMALLINT UNSIGNED NULL DEFAULT 10001,
  serial_device    VARCHAR(255) NULL COMMENT 'For example /dev/ttyUSB0',
  baud_rate        INT UNSIGNED NOT NULL DEFAULT 9600,
  type_code        CHAR(1) CHARACTER SET ascii COLLATE ascii_bin NOT NULL DEFAULT 'Z' COMMENT 'Z = all signs, ^ = BetaBrite',
  sign_address     CHAR(2) CHARACTER SET ascii COLLATE ascii_bin NOT NULL DEFAULT '00',
  width            SMALLINT UNSIGNED NOT NULL DEFAULT 80,
  height           SMALLINT UNSIGNED NOT NULL DEFAULT 7,
  enabled          BOOLEAN  NOT NULL DEFAULT TRUE,
  memory_managed   BOOLEAN  NOT NULL DEFAULT FALSE COMMENT 'TRUE once you confirm that the app may erase the sign memory',
  last_seen_at     DATETIME NULL,
  created_at       DATETIME NOT NULL DEFAULT UTC_TIMESTAMP(),
  updated_at       DATETIME NOT NULL DEFAULT UTC_TIMESTAMP(),
  UNIQUE KEY uq_signs_name (name),
  CONSTRAINT ck_signs_target CHECK (
    (connection_type = 'network' AND host IS NOT NULL AND port IS NOT NULL)
    OR (connection_type = 'serial' AND serial_device IS NOT NULL)
    OR connection_type = 'simulator'
  )
) ENGINE=InnoDB;

-- Pixel pictures. One character per pixel, row by row: 0 = off, 1-8 = sign colors.
CREATE TABLE IF NOT EXISTS images (
  id          INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  name        VARCHAR(100) NOT NULL,
  width       TINYINT UNSIGNED NOT NULL,
  height      TINYINT UNSIGNED NOT NULL,
  pixels      VARCHAR(7905) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  created_at  DATETIME NOT NULL DEFAULT UTC_TIMESTAMP(),
  updated_at  DATETIME NOT NULL DEFAULT UTC_TIMESTAMP(),
  UNIQUE KEY uq_images_name (name),
  CONSTRAINT ck_images_size CHECK (width >= 1 AND height BETWEEN 1 AND 31),
  CONSTRAINT ck_images_pixels CHECK (
    CHAR_LENGTH(pixels) = width * height AND pixels REGEXP '^[0-8]+$'
  )
) ENGINE=InnoDB;

-- Messages. content is a list of parts: text, color, font, symbol, picture, live value.
CREATE TABLE IF NOT EXISTS messages (
  id            INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  name          VARCHAR(100) NOT NULL,
  content       JSON         NOT NULL,
  display_mode  VARCHAR(30)  NOT NULL DEFAULT 'rotate',
  speed         TINYINT UNSIGNED NOT NULL DEFAULT 4,
  created_at    DATETIME NOT NULL DEFAULT UTC_TIMESTAMP(),
  updated_at    DATETIME NOT NULL DEFAULT UTC_TIMESTAMP(),
  UNIQUE KEY uq_messages_name (name),
  CONSTRAINT ck_messages_speed CHECK (speed BETWEEN 1 AND 5)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS playlists (
  id          INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  sign_id     INT UNSIGNED NOT NULL,
  name        VARCHAR(100) NOT NULL,
  is_active   BOOLEAN  NOT NULL DEFAULT FALSE,
  created_at  DATETIME NOT NULL DEFAULT UTC_TIMESTAMP(),
  UNIQUE KEY uq_playlists_sign_name (sign_id, name),
  CONSTRAINT fk_playlists_sign FOREIGN KEY (sign_id) REFERENCES signs (id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Plug-in modules. module_key is the folder name under backend/modules.
CREATE TABLE IF NOT EXISTS modules (
  id                INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  module_key        VARCHAR(64)  NOT NULL,
  name              VARCHAR(100) NOT NULL COMMENT 'The same module can be set up more than once',
  enabled           BOOLEAN      NOT NULL DEFAULT FALSE,
  settings          JSON         NOT NULL DEFAULT '{}',
  interval_seconds  INT UNSIGNED NOT NULL DEFAULT 900,
  last_run_at       DATETIME NULL,
  last_status       ENUM('never','ok','error') NOT NULL DEFAULT 'never',
  last_value        JSON NULL,
  last_error        TEXT NULL,
  created_at        DATETIME NOT NULL DEFAULT UTC_TIMESTAMP(),
  updated_at        DATETIME NOT NULL DEFAULT UTC_TIMESTAMP(),
  UNIQUE KEY uq_modules_name (name),
  CONSTRAINT ck_modules_interval CHECK (interval_seconds >= 10)
) ENGINE=InnoDB;

-- Each playlist entry shows either a message or a module.
CREATE TABLE IF NOT EXISTS playlist_items (
  id           INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  playlist_id  INT UNSIGNED NOT NULL,
  position     INT UNSIGNED NOT NULL,
  message_id   INT UNSIGNED NULL,
  module_id    INT UNSIGNED NULL,
  UNIQUE KEY uq_playlist_items_position (playlist_id, position),
  CONSTRAINT fk_playlist_items_playlist FOREIGN KEY (playlist_id) REFERENCES playlists (id) ON DELETE CASCADE,
  CONSTRAINT fk_playlist_items_message FOREIGN KEY (message_id) REFERENCES messages (id) ON DELETE CASCADE,
  CONSTRAINT fk_playlist_items_module FOREIGN KEY (module_id) REFERENCES modules (id) ON DELETE CASCADE,
  CONSTRAINT ck_playlist_items_one CHECK ((message_id IS NULL) <> (module_id IS NULL))
) ENGINE=InnoDB;

-- What the app has stored in each memory file of a sign. Labels are case-sensitive.
CREATE TABLE IF NOT EXISTS sign_slots (
  sign_id       INT UNSIGNED NOT NULL,
  label         CHAR(1) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  file_type     ENUM('text','string','picture') NOT NULL,
  size_bytes    SMALLINT UNSIGNED NOT NULL,
  content_hash  CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NULL COMMENT 'Used to skip sending unchanged content',
  written_at    DATETIME NULL,
  PRIMARY KEY (sign_id, label),
  CONSTRAINT fk_sign_slots_sign FOREIGN KEY (sign_id) REFERENCES signs (id) ON DELETE CASCADE,
  CONSTRAINT ck_sign_slots_string CHECK (file_type <> 'string' OR (size_bytes <= 125 AND label NOT IN ('0', '?')))
) ENGINE=InnoDB;

-- Time-based rules. Times are in the app's time zone.
CREATE TABLE IF NOT EXISTS schedules (
  id           INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  sign_id      INT UNSIGNED NOT NULL,
  name         VARCHAR(100) NOT NULL,
  action       ENUM('activate_playlist','quiet_hours','clock_sync') NOT NULL,
  playlist_id  INT UNSIGNED NULL,
  days         SET('mon','tue','wed','thu','fri','sat','sun') NOT NULL DEFAULT 'mon,tue,wed,thu,fri,sat,sun',
  start_time   TIME NOT NULL,
  end_time     TIME NULL COMMENT 'May be earlier than start_time, to run past midnight',
  enabled      BOOLEAN NOT NULL DEFAULT TRUE,
  CONSTRAINT fk_schedules_sign FOREIGN KEY (sign_id) REFERENCES signs (id) ON DELETE CASCADE,
  CONSTRAINT fk_schedules_playlist FOREIGN KEY (playlist_id) REFERENCES playlists (id) ON DELETE CASCADE,
  CONSTRAINT ck_schedules_playlist CHECK (action <> 'activate_playlist' OR playlist_id IS NOT NULL),
  CONSTRAINT ck_schedules_quiet CHECK (action <> 'quiet_hours' OR end_time IS NOT NULL)
) ENGINE=InnoDB;

-- Priority messages that interrupt the normal playlist. sign_id NULL = all signs.
CREATE TABLE IF NOT EXISTS alerts (
  id            INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  sign_id       INT UNSIGNED NULL,
  source        VARCHAR(100) NOT NULL COMMENT 'For example web, home-assistant, or a module name',
  text          VARCHAR(125) NOT NULL,
  color         VARCHAR(20)  NOT NULL DEFAULT 'red',
  display_mode  VARCHAR(30)  NOT NULL DEFAULT 'rotate',
  beep          BOOLEAN      NOT NULL DEFAULT FALSE,
  created_at    DATETIME NOT NULL DEFAULT UTC_TIMESTAMP(),
  expires_at    DATETIME NOT NULL,
  cleared_at    DATETIME NULL,
  KEY ix_alerts_active (cleared_at, expires_at),
  CONSTRAINT fk_alerts_sign FOREIGN KEY (sign_id) REFERENCES signs (id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Every send to a sign, and every admin change.
CREATE TABLE IF NOT EXISTS update_log (
  id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  created_at   DATETIME(3)  NOT NULL DEFAULT UTC_TIMESTAMP(3),
  sign_id      INT UNSIGNED NULL,
  sign_name    VARCHAR(100) NULL COMMENT 'Kept so the log still reads well after a sign is deleted',
  source       VARCHAR(100) NOT NULL,
  action       VARCHAR(50)  NOT NULL,
  content      TEXT NULL,
  result       ENUM('confirmed','sent_unconfirmed','failed','info') NOT NULL,
  error        TEXT NULL,
  duration_ms  INT UNSIGNED NULL,
  KEY ix_update_log_created (created_at),
  KEY ix_update_log_sign (sign_id, created_at),
  CONSTRAINT fk_update_log_sign FOREIGN KEY (sign_id) REFERENCES signs (id) ON DELETE SET NULL
) ENGINE=InnoDB;

-- Outside services such as Home Assistant, a mailbox or a stock data key.
CREATE TABLE IF NOT EXISTS connections (
  id          INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  kind        VARCHAR(50)  NOT NULL,
  name        VARCHAR(100) NOT NULL,
  settings    JSON NOT NULL DEFAULT '{}',
  secrets     JSON NOT NULL DEFAULT '{}' COMMENT 'Never returned to the web page',
  updated_at  DATETIME NOT NULL DEFAULT UTC_TIMESTAMP(),
  UNIQUE KEY uq_connections_name (name)
) ENGINE=InnoDB;

-- App settings: name, theme, colors, log retention and so on.
CREATE TABLE IF NOT EXISTS app_settings (
  setting_key    VARCHAR(100) NOT NULL PRIMARY KEY,
  setting_value  JSON     NOT NULL,
  updated_at     DATETIME NOT NULL DEFAULT UTC_TIMESTAMP()
) ENGINE=InnoDB;

-- Not used yet. Ready for when you want to require keys.
CREATE TABLE IF NOT EXISTS api_keys (
  id            INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  name          VARCHAR(100) NOT NULL,
  key_hash      CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL COMMENT 'SHA-256; the key itself is never stored',
  created_at    DATETIME NOT NULL DEFAULT UTC_TIMESTAMP(),
  last_used_at  DATETIME NULL,
  revoked_at    DATETIME NULL,
  UNIQUE KEY uq_api_keys_hash (key_hash)
) ENGINE=InnoDB;

-- Starting values. IGNORE keeps any changes you have made if this file is run again.
INSERT IGNORE INTO app_settings (setting_key, setting_value) VALUES
  ('app_name', '"Blink-1082"'),
  ('theme', '"dark"'),
  ('accent_color', '"#ef4444"'),
  ('background_color', '"#111827"'),
  ('log_retention_days', '90');

INSERT IGNORE INTO schema_version (version) VALUES (1);
